"""Durable, fail-closed allowance for local acceptance runs; not a provider billing cap."""
from contextlib import closing
from decimal import Decimal, ROUND_CEILING
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from .budgets import BudgetExceeded, serialized

MICRO = Decimal(1_000_000)
PROJECT_LIMIT_USD = '2'
_ACTIVE_CALLS = set()  # (ledger path, reservation ID), runtime only; never clears persisted charges


def project_ledger_path():
    """One counter per Git repository, shared by its branches/worktrees, never per run."""
    import subprocess
    # Source checkout and installed-package invocation from a checkout both work.
    for base in (Path(__file__).resolve().parent, Path.cwd()):
        for root in (base, *base.parents):
            if (root/'.git').exists():
                try:
                    common = subprocess.check_output(
                        ['git','-C',str(root),'rev-parse','--path-format=absolute','--git-common-dir'],
                        stderr=subprocess.DEVNULL, text=True).strip()
                except (OSError,subprocess.CalledProcessError):
                    raise ValueError('Cannot locate the shared project allowance; no API call is allowed') from None
                return Path(common).resolve()/'drivepulse-budget'/'ledger.sqlite3'
    raise ValueError('Run paid project commands from the repository; no shared allowance was found')


def project_ledger():
    # Environment flags cannot disable the guard, select a fresh counter or raise its limit.
    return SpendingLedger(project_ledger_path(), PROJECT_LIMIT_USD)


class SpendingLedger:
    def __init__(self, path, dollars='2'):
        self.path = Path(path).resolve()
        amount = Decimal(str(dollars))
        if not amount.is_finite() or not Decimal('0') < amount <= Decimal('2'):
            raise ValueError('Acceptance allowance must be greater than zero and at most US$2')
        self.limit = int(amount * MICRO)
        if self.limit < 1:
            raise ValueError('Allowance must be at least one microdollar')
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as c, c:
            c.execute('CREATE TABLE IF NOT EXISTS allowance (singleton INTEGER PRIMARY KEY CHECK(singleton=1), limit_micro INTEGER NOT NULL)')
            c.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, reserved_micro INTEGER NOT NULL, charged_micro INTEGER, input_tokens INTEGER, output_tokens INTEGER)')
            # Additive local-ledger upgrade; a previous unfinished reservation stays blocked.
            if 'finished' not in {r[1] for r in c.execute('PRAGMA table_info(calls)')}:
                c.execute('ALTER TABLE calls ADD COLUMN finished INTEGER NOT NULL DEFAULT 0')
                c.execute('UPDATE calls SET finished=1 WHERE charged_micro IS NOT NULL')
            row = c.execute('SELECT limit_micro FROM allowance').fetchone()
            if row and row[0] != self.limit:
                raise ValueError('Existing allowance differs; keep the original ledger and limit')
            c.execute('INSERT OR IGNORE INTO allowance VALUES (1,?)', (self.limit,))

    def reserve(self, request):
        if request.get('model') != 'claude-haiku-5-5':
            raise BudgetExceeded('unpriced_model')
        if any(k not in {'model','max_tokens','system','tools','messages','output_config','thinking'} for k in request):
            raise BudgetExceeded('unpriced_request')
        if 'thinking' in request and request['thinking'] != {'type': 'disabled'}:
            raise BudgetExceeded('unpriced_request')
        # Text/JSON only. No images, hosted tools, caching or regional multipliers.
        # One input token per UTF-8 byte plus framing reserve, at the higher Haiku tier.
        # This intentionally over-reserves for ordinary requests. It is not a token counter.
        raw = json.dumps(request, ensure_ascii=False, default=serialized)
        payload = json.loads(raw)
        def bounded(value):
            if isinstance(value, dict):
                if value.get('type') in ('image','document') or 'cache_control' in value:
                    raise BudgetExceeded('unpriced_request')
                for v in value.values(): bounded(v)
            elif isinstance(value, list):
                for v in value: bounded(v)
        bounded(payload)
        output = request.get('max_tokens')
        if type(output) is not int or output <= 0:
            raise BudgetExceeded('unpriced_request')
        reserve = int((Decimal(len(raw.encode('utf-8')) + 16384) * Decimal('0.50') + Decimal(output) * Decimal('2.50')).to_integral_value(rounding=ROUND_CEILING))
        ident = uuid4().hex
        with closing(sqlite3.connect(self.path, timeout=10)) as c, c:
            c.execute('BEGIN IMMEDIATE')
            unfinished = c.execute('SELECT id FROM calls WHERE finished=0').fetchall()
            if unfinished:
                code = 'spend_call_active' if all((str(self.path), row[0]) in _ACTIVE_CALLS for row in unfinished) else 'spend_usage_unresolved'
                raise BudgetExceeded(code)
            used = c.execute('SELECT COALESCE(SUM(COALESCE(charged_micro,reserved_micro)),0) FROM calls').fetchone()[0]
            if used + reserve > self.limit:
                raise BudgetExceeded('spending_limit')
            c.execute('INSERT INTO calls(id,reserved_micro) VALUES (?,?)', (ident,reserve))
            _ACTIVE_CALLS.add((str(self.path), ident))
        return ident

    def settle(self, ident, usage):
        try:
            self._settle(ident, usage)
        finally:
            _ACTIVE_CALLS.discard((str(self.path), ident))

    def _settle(self, ident, usage):
        inp, out = getattr(usage,'input_tokens',None), getattr(usage,'output_tokens',None)
        if any(type(n) is not int or n < 0 for n in (inp,out)):
            raise BudgetExceeded('spend_usage_unresolved')
        # The wrapper never enables caching, but refuse unexpected nonzero cache usage.
        if any(getattr(usage,k,0) not in (None,0) for k in ('cache_creation_input_tokens','cache_read_input_tokens')):
            raise BudgetExceeded('spend_usage_unresolved')
        rate_in, rate_out = (Decimal('0.10'),Decimal('0.50')) if inp <= 100000 else (Decimal('0.50'),Decimal('2.50'))
        charge = int((inp*rate_in + out*rate_out).to_integral_value(rounding=ROUND_CEILING))
        with closing(sqlite3.connect(self.path, timeout=10)) as c, c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT reserved_micro,charged_micro FROM calls WHERE id=?',(ident,)).fetchone()
            if row is None or row[1] is not None or charge > row[0]:
                raise BudgetExceeded('spend_usage_unresolved')
            c.execute('UPDATE calls SET charged_micro=?,input_tokens=?,output_tokens=?,finished=1 WHERE id=?',(charge,inp,out,ident))

    def finish_unreported(self, ident):
        _ACTIVE_CALLS.discard((str(self.path), ident))
        # The stream has closed, but final usage is unknown. Keep its entire upper-bound
        # reservation against the allowance; never pretend that Stop made it free.
        with closing(sqlite3.connect(self.path, timeout=10)) as c, c:
            c.execute('UPDATE calls SET finished=1 WHERE id=? AND charged_micro IS NULL',(ident,))

    def status(self):
        with closing(sqlite3.connect(self.path)) as c:
            used, held, count, active = c.execute('SELECT COALESCE(SUM(charged_micro),0),COALESCE(SUM(CASE WHEN charged_micro IS NULL THEN reserved_micro ELSE 0 END),0),COUNT(*),COALESCE(SUM(CASE WHEN finished=0 THEN 1 ELSE 0 END),0) FROM calls').fetchone()
        return dict(limit_usd=self.limit/1e6, charged_estimate_usd=used/1e6, unresolved_reserve_usd=held/1e6,
                    remaining_usd=(self.limit-used-held)/1e6, calls=count, blocked=bool(active))


class BudgetedMessages:
    """Guard the direct runner's synchronous messages.create with the same counter."""
    def __init__(self, messages, ledger):
        self.messages, self.ledger = messages, ledger

    def create(self, **request):
        ident = self.ledger.reserve(request)
        try:
            response = self.messages.create(**request)
        except BaseException:
            self.ledger.finish_unreported(ident)
            raise
        self.ledger.settle(ident,response.usage)
        return response


class BudgetedProvider:
    def __init__(self, provider, ledger):
        self.provider, self.ledger = provider, ledger

    async def generate(self, request, on_text):
        ident = self.ledger.reserve(request)
        try:
            response = await self.provider.generate(request,on_text)
        except BaseException:
            # Includes explicit cancellation. The provider has exited its stream context.
            # Later requests may use only the allowance left after this full reservation.
            self.ledger.finish_unreported(ident)
            raise
        # Unexpected/missing usage or a broken price bound stays blocked for review.
        # A process crash also leaves an unfinished reservation; never auto-clear it.
        self.ledger.settle(ident,response.usage)
        return response

    async def close(self):
        await self.provider.close()
