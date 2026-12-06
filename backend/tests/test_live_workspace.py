"""Live startup and budget controls, verified without API calls."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
import pytest
from drivepulse.chat.api.budgets import BudgetExceeded
from drivepulse.chat.api.spending import SpendingLedger, BudgetedProvider
from drivepulse.chat.workspace import configuration, main, WorkspaceError


def request(**kw):
    return dict(model='claude-haiku-5-5',max_tokens=100,system='local',tools=[],messages=[{'role':'user','content':'hello'}],**kw)


def test_allowance_persists_and_actual_usage_releases_unused_reservation(tmp_path):
    path = tmp_path/'budget.sqlite3'
    ledger = SpendingLedger(path)
    ident = ledger.reserve(request())
    assert ledger.status()['blocked']
    ledger.settle(ident,SimpleNamespace(input_tokens=100,output_tokens=20))
    status = SpendingLedger(path).status()
    assert status['calls'] == 1 and not status['blocked']
    assert status['charged_estimate_usd'] == .000020
    with pytest.raises(ValueError,match='differs'): SpendingLedger(path,'1')


@pytest.mark.parametrize('amount',['0','-1','2.01','NaN','Infinity','0.0000001'])
def test_invalid_allowance_rejected(tmp_path,amount):
    with pytest.raises(ValueError): SpendingLedger(tmp_path/'budget',amount)


def test_insufficient_budget_and_unknown_model_never_reach_provider(tmp_path):
    ledger = SpendingLedger(tmp_path/'budget','0.000001')
    with pytest.raises(BudgetExceeded,match='spending_limit'): ledger.reserve(request())
    r=request();r['model']='other'
    with pytest.raises(BudgetExceeded,match='unpriced_model'): ledger.reserve(r)
    assert ledger.status()['calls']==0


@pytest.mark.parametrize('kind',['image','document'])
def test_non_text_requests_not_priced(tmp_path,kind):
    r=request();r['messages']=[{'role':'user','content':[{'type':kind,'source':{}}]}]
    with pytest.raises(BudgetExceeded,match='unpriced_request'): SpendingLedger(tmp_path/'budget').reserve(r)


def test_disabled_thinking_is_priceable_and_other_controls_remain_rejected(tmp_path):
    ledger = SpendingLedger(tmp_path/'budget')
    with pytest.raises(BudgetExceeded, match='unpriced_request'):
        ledger.reserve(request(thinking={'type':'adaptive'}))
    ident = ledger.reserve(request(thinking={'type':'disabled'}))
    ledger.settle(ident, SimpleNamespace(input_tokens=200, output_tokens=20))
    assert ledger.status()['charged_estimate_usd'] == .00003
    assert ledger.status()['calls'] == 1


def test_atomic_reservation_blocks_parallel_or_unresolved_calls(tmp_path):
    ledger = SpendingLedger(tmp_path/'budget')
    def attempt(_):
        try: return ledger.reserve(request())
        except BudgetExceeded: return None
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(attempt,range(2)))
    assert sum(x is not None for x in results)==1
    with pytest.raises(BudgetExceeded,match='spend_call_active'): SpendingLedger(ledger.path).reserve(request())


async def test_cancelled_call_keeps_full_reservation_without_disabling_retry(tmp_path):
    class Fake:
        closed=False
        async def generate(self,*args): raise asyncio.CancelledError
        async def close(self): self.closed=True
    fake=Fake(); ledger=SpendingLedger(tmp_path/'budget'); provider=BudgetedProvider(fake,ledger)
    with pytest.raises(asyncio.CancelledError): await provider.generate(request(),None)
    await provider.close()
    assert fake.closed and not ledger.status()['blocked']
    held=ledger.status()['unresolved_reserve_usd']
    assert held > 0 and ledger.status()['remaining_usd'] == pytest.approx(2-held)
    ident=ledger.reserve(request())
    ledger.settle(ident,SimpleNamespace(input_tokens=1,output_tokens=1))
    assert ledger.status()['calls']==2 and ledger.status()['unresolved_reserve_usd']==held


async def test_successful_wrapper_settles_before_returning(tmp_path):
    class Fake:
        async def generate(self,*args): return SimpleNamespace(usage=SimpleNamespace(input_tokens=100,output_tokens=20))
        async def close(self): pass
    ledger=SpendingLedger(tmp_path/'budget')
    await BudgetedProvider(Fake(),ledger).generate(request(),None)
    assert not ledger.status()['blocked']


def test_missing_usage_and_excess_charge_fail_closed(tmp_path):
    ledger=SpendingLedger(tmp_path/'budget'); ident=ledger.reserve(request())
    with pytest.raises(BudgetExceeded): ledger.settle(ident,SimpleNamespace(input_tokens=None,output_tokens=1))
    with pytest.raises(BudgetExceeded): ledger.settle(ident,SimpleNamespace(input_tokens=100000000,output_tokens=1))
    assert ledger.status()['blocked']


def config_file(tmp_path,**values):
    data=dict(DRIVEPULSE_DATABASE_URL='postgresql://u:private@127.0.0.1:5434/test',
              DRIVEPULSE_KNOWLEDGE_INDEX_ID='reviewed-v3',DRIVEPULSE_EMBEDDING_DIR='../knowledge/model',
              DRIVEPULSE_SPEND_LEDGER='../.local-demo/budget.sqlite3')
    data.update(values); path=tmp_path/'backend.env'
    path.write_text('\n'.join(f'{k}={v}' for k,v in data.items()))
    return path


def test_private_configuration_is_explicit_and_paths_relative_to_env(tmp_path,monkeypatch):
    path=config_file(tmp_path)
    monkeypatch.setenv('ANTHROPIC_API_KEY','must-not-be-inherited')
    values=configuration(path)
    assert not values.get('ANTHROPIC_API_KEY')
    assert values['DRIVEPULSE_KNOWLEDGE_INDEX_ID']=='reviewed-v3'
    assert values['DRIVEPULSE_EMBEDDING_DIR']==str((tmp_path/'../knowledge/model').resolve())
    path=config_file(tmp_path,DRIVEPULSE_DATABASE_URL='postgresql://u:secret@remote/test')
    with pytest.raises(WorkspaceError,match='loopback'): configuration(path)


def test_serve_needs_explicit_opt_in_and_key_without_printing_private_values(tmp_path,capsys):
    path=config_file(tmp_path)
    with pytest.raises(SystemExit,match='--live'): main(['serve','--env-file',str(path)])
    with pytest.raises(SystemExit,match='ANTHROPIC_API_KEY'): main(['serve','--live','--env-file',str(path)])
    assert 'private' not in capsys.readouterr().out


def test_frontend_configuration_never_contains_secrets(tmp_path,capsys):
    path=config_file(tmp_path,ANTHROPIC_API_KEY='secret-never-print')
    main(['frontend','--env-file',str(path)])
    output=capsys.readouterr().out
    assert 'secret-never-print' not in output and 'postgresql' not in output
    assert 'anthropic' in output


def test_readiness_failure_does_not_expose_private_configuration(tmp_path, monkeypatch, capsys):
    import drivepulse.chat.workspace as workspace
    path=config_file(tmp_path)
    def fail(values): raise RuntimeError('postgresql://private:secret@localhost')
    monkeypatch.setattr(workspace,'check',fail)
    with pytest.raises(SystemExit,match='no credentials') as error: main(['check','--env-file',str(path)])
    assert 'postgresql' not in str(error.value) and 'secret@' not in str(error.value)


def test_explicit_live_startup_passes_only_validated_settings(tmp_path,monkeypatch):
    import drivepulse.chat.workspace as workspace
    from drivepulse.chat.api import __main__ as cli
    path=config_file(tmp_path,ANTHROPIC_API_KEY='private-test-only')
    monkeypatch.setattr(workspace,'check',lambda values: {'budget':{'blocked':False}})
    monkeypatch.setattr(workspace,'context',lambda values: {'DRIVEPULSE_SOURCE_ID':'exact'})
    # Keep environment changes in the test scope.
    for key in workspace.configuration(path): monkeypatch.setenv(key,'old')
    monkeypatch.setenv('DRIVEPULSE_CHAT_PROVIDER','old')
    monkeypatch.setenv('DRIVEPULSE_SOURCE_ID','old')
    seen=[]
    monkeypatch.setattr(cli,'main',lambda: seen.append(workspace.os.environ.copy()))
    main(['serve','--live','--env-file',str(path)])
    assert seen[0]['DRIVEPULSE_CHAT_PROVIDER']=='anthropic'
    assert seen[0]['ANTHROPIC_API_KEY']=='private-test-only'
    assert seen[0]['DRIVEPULSE_SOURCE_ID']=='exact'


def test_live_cli_defers_to_the_guarded_provider(tmp_path, monkeypatch):
    from drivepulse.chat.api import __main__ as cli
    from drivepulse.mcp import postgres
    import uvicorn
    values={'DRIVEPULSE_CHAT_PROVIDER':'anthropic','DRIVEPULSE_DATABASE_URL':'offline-placeholder',
            'DRIVEPULSE_SOURCE_ID':'demo','DRIVEPULSE_DEMO_DATE':'2026-05-15','DRIVEPULSE_ALERT_STREAM_ID':'saved',
            'ANTHROPIC_API_KEY':'offline-placeholder','DRIVEPULSE_SPEND_LEDGER':str(tmp_path/'budget'),
            'DRIVEPULSE_SPEND_LIMIT_USD':'2'}
    for key,value in values.items(): monkeypatch.setenv(key,value)
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX',raising=False)
    monkeypatch.delenv('DRIVEPULSE_KNOWLEDGE_INDEX_ID',raising=False)
    monkeypatch.setattr(postgres,'PostgresBackend',lambda *a,**kw: SimpleNamespace())
    fake=SimpleNamespace()
    monkeypatch.setattr(cli,'AnthropicProvider',lambda key: fake)
    captured=[]
    monkeypatch.setattr(cli,'ChatService',lambda url,backend,factory,evidence,**kw: captured.append(factory()))
    monkeypatch.setattr(cli,'create_app',lambda *a,**kw: None)
    monkeypatch.setattr(uvicorn,'run',lambda *a,**kw: None)
    cli.main()
    assert captured == [fake]  # guard belongs to AnthropicProvider, not an optional CLI flag


def test_unreported_closed_calls_still_exhaust_the_allowance(tmp_path):
    ledger=SpendingLedger(tmp_path/'budget','0.02')
    for _ in range(2): ledger.finish_unreported(ledger.reserve(request()))
    assert not ledger.status()['blocked'] and ledger.status()['unresolved_reserve_usd'] > 0
    with pytest.raises(BudgetExceeded,match='spending_limit'): ledger.reserve(request())


@pytest.mark.parametrize('tokens,expected',[(100000,.01005),(100001,.050251)])
def test_price_tier_boundary_is_applied_to_reported_usage(tmp_path,tokens,expected):
    ledger=SpendingLedger(tmp_path/'budget');r=request()
    r['messages'][0]['content']='x'*110000
    ident=ledger.reserve(r)
    ledger.settle(ident,SimpleNamespace(input_tokens=tokens,output_tokens=100))
    assert ledger.status()['charged_estimate_usd']==pytest.approx(expected)


def test_project_ledger_is_shared_and_env_cannot_fork_or_raise_it(tmp_path,monkeypatch):
    from drivepulse.chat.api import spending
    canonical=tmp_path/'canonical.sqlite3'
    monkeypatch.setattr(spending,'project_ledger_path',lambda: canonical)
    monkeypatch.setenv('DRIVEPULSE_SPEND_LEDGER',str(tmp_path/'bypass.sqlite3'))
    monkeypatch.setenv('DRIVEPULSE_SPEND_LIMIT_USD','100')
    first=spending.project_ledger(); ident=first.reserve(request())
    first.settle(ident,SimpleNamespace(input_tokens=100,output_tokens=20))
    second=spending.project_ledger()
    assert second.path==canonical and second.status()['limit_usd']==2
    assert second.status()['calls']==1
    assert not (tmp_path/'bypass.sqlite3').exists()


async def test_sync_and_async_calls_share_the_same_cumulative_allowance(tmp_path):
    from drivepulse.chat.api.spending import BudgetedMessages
    ledger=SpendingLedger(tmp_path/'shared.sqlite3','0.02')
    class Sync:
        def create(self,**kw): return SimpleNamespace(usage=SimpleNamespace(input_tokens=100,output_tokens=20))
    class Async:
        async def generate(self,*a): return SimpleNamespace(usage=SimpleNamespace(input_tokens=100,output_tokens=20))
        async def close(self): pass
    BudgetedMessages(Sync(),ledger).create(**request())
    await BudgetedProvider(Async(),SpendingLedger(ledger.path,'0.02')).generate(request(),None)
    assert ledger.status()['calls']==2 and ledger.status()['charged_estimate_usd']==pytest.approx(.00004)


def test_direct_client_refuses_exhausted_allowance_before_sdk_call(tmp_path):
    from drivepulse.chat.api.spending import BudgetedMessages
    class Forbidden:
        def create(self,**kw): pytest.fail('An exhausted project reached the SDK')
    ledger=SpendingLedger(tmp_path/'shared.sqlite3','0.000001')
    with pytest.raises(BudgetExceeded,match='spending_limit'):
        BudgetedMessages(Forbidden(),ledger).create(**request())


def test_client_factory_always_installs_the_shared_guard(tmp_path,monkeypatch):
    from drivepulse.chat.api import spending
    from drivepulse.chat.llm import create_client
    from drivepulse.config import Settings
    monkeypatch.setattr(spending,'project_ledger_path',lambda:tmp_path/'shared.sqlite3')
    client=create_client(Settings(anthropic_api_key='offline-test'))
    try:
        assert isinstance(client.messages,spending.BudgetedMessages)
        assert client.max_retries==0
    finally: client.close()


def test_unrecognized_reservation_stays_blocked_for_review(tmp_path):
    from drivepulse.chat.api.spending import _ACTIVE_CALLS
    ledger = SpendingLedger(tmp_path/'budget')
    ident = ledger.reserve(request())
    _ACTIVE_CALLS.discard((str(ledger.path), ident))  # simulate restart, never clears persisted reserve
    with pytest.raises(BudgetExceeded, match='spend_usage_unresolved'):
        ledger.reserve(request())
    assert ledger.status()['blocked'] and ledger.status()['remaining_usd'] < 2


def test_invalid_usage_is_not_misreported_as_an_active_call(tmp_path):
    ledger = SpendingLedger(tmp_path/'budget')
    ident = ledger.reserve(request())
    with pytest.raises(BudgetExceeded):
        ledger.settle(ident, SimpleNamespace(input_tokens=None, output_tokens=1))
    with pytest.raises(BudgetExceeded, match='spend_usage_unresolved'):
        ledger.reserve(request())
