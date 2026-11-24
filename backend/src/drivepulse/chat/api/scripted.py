"""Explicit local test provider. No SDK, credentials, remote calls or client tools."""
import asyncio
import json
from types import SimpleNamespace as Block

SCENARIOS = ('normal', 'slow', 'fail-once', 'incomplete', 'markdown')


class ScriptedProvider:
    def __init__(self, scenario='normal'):
        if scenario not in SCENARIOS:
            raise ValueError('Unknown local scripted scenario')
        self.scenario, self.step, self.attempt_number = scenario, 0, 1
        self.closed = False

    async def generate(self, request, on_text):
        # Only server-validated selected_context envelopes, never prose/tool arguments.
        contexts = []
        for message in reversed(request['messages']):
            if message['role'] != 'user' or not isinstance(message['content'], str):
                continue
            try:
                envelope = json.loads(message['content'])
            except ValueError:
                continue
            if isinstance(envelope, dict) and 'selected_context' in envelope:
                contexts = envelope['selected_context']
                break
        self.step += 1
        if contexts and self.step == 1:
            blocks = [Block(type='tool_use', id=f'scripted-{i}', name='get_prediction', input={
                'drive_id': c['drive_id'], 'date': c['date'], 'snapshot_id': c['snapshot_id']})
                for i, c in enumerate(contexts)]
            if self.scenario == 'markdown':
                narration = "Now I'll check the measurements."
                await on_text(narration)
                blocks.insert(0, Block(type='text', text=narration))
            return self._response(blocks, 'tool_use')
        text = ('Scripted test response — no real LLM was called. '
                f'This question attached {len(contexts)} drive reference(s). '
                'Selected drives supply stored prediction sources for inspection. '
                'This deterministic response is not model reasoning or a diagnosis. '
                'Scores are uncalibrated; a model flag is distinct from recorded failure. '
                'No maintenance action is recommended.')
        if self.scenario == 'markdown':
            text = ('Scripted test response — Markdown fixture, not real model analysis.\n\n'
                    '## Evidence summary\n\n**Conclusion:** inspect the supporting evidence.\n\n'
                    '| Evidence | Meaning |\n| --- | --- |\n'
                    '| Prediction | Uncalibrated score |\n| SHAP | Model contribution |\n\n'
                    '- Keep measurements separate from estimates.\n- Inspect the saved source.\n')
        if self.scenario == 'incomplete':
            text = 'Scripted test response — deliberately incomplete. Available evidence may be incomplete.'
        if self.scenario == 'fail-once' and self.attempt_number == 1:
            await on_text('Scripted test response — interrupted by the configured local failure scenario. ')
            raise RuntimeError('Configured scripted failure')
        for i in range(0, len(text), 12):
            await on_text(text[i:i+12])
            await asyncio.sleep(.18 if self.scenario == 'slow' else .015)
        return self._response([Block(type='text', text=text)],
                              'max_tokens' if self.scenario == 'incomplete' else 'end_turn')

    def _response(self, blocks, reason):
        # Internal loop counters only; service exposes tokens as unavailable/synthetic.
        return Block(content=blocks, stop_reason=reason, usage=Block(input_tokens=0, output_tokens=0))

    async def close(self):
        self.closed = True
