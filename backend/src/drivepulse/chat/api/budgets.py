"""Conservative offline request sizing; never silently drops history or evidence."""
from dataclasses import dataclass
import json


class BudgetExceeded(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def serialized(value):
    if hasattr(value, 'model_dump'):
        return value.model_dump()
    if hasattr(value, '__dict__'):
        return vars(value)
    raise TypeError(type(value).__name__)


def size(value):
    return len(json.dumps(value, default=serialized, ensure_ascii=False).encode('utf-8'))


@dataclass(frozen=True)
class Limits:
    # Context uses a conservative byte-based estimate, not exact provider tokens.
    # Evidence/tool/output_bytes count UTF-8 bytes; output counts reported tokens.
    context: int = 128000
    evidence: int = 65536
    output: int = 8000
    tool_calls: int = 12
    tool_bytes: int = 12288
    output_bytes: int = 32768
    seconds: float = 180

    def __post_init__(self):
        if min(self.context, self.evidence, self.output, self.tool_calls, self.tool_bytes, self.output_bytes, self.seconds) <= 0:
            raise ValueError('Limits must be positive')
        if self.context <= self.evidence + self.output:
            raise ValueError('Context must exceed evidence and output reserves')

    def check(self, messages, tools, system, *, preflight=False):
        used = size({'messages': messages, 'tools': tools, 'system': system}) + 1024
        ceiling = self.context - self.output - (self.evidence if preflight else 0)
        if used > ceiling:
            raise BudgetExceeded('context_limit')
        return used
