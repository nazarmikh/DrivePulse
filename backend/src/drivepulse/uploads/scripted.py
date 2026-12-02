"""Offline transport fixture for uploads; no web lookup or predictive claims."""
import asyncio
import json
from types import SimpleNamespace as Block
from drivepulse.chat.api.scripted import ScriptedProvider


class UploadedScriptedProvider(ScriptedProvider):
    async def generate(self,request,on_text):
        contexts=[]
        for m in reversed(request['messages']):
            if m['role']=='user' and isinstance(m['content'],str):
                try: contexts=json.loads(m['content']).get('selected_context',[])
                except (ValueError,AttributeError): continue
                if contexts: break
        self.step+=1
        if contexts and self.step==1:
            return self._response([Block(type='tool_use',id='uploaded-'+str(i),name='read_uploaded_report',
                input={'report_id':c['report_id']}) for i,c in enumerate(contexts[:3])],'tool_use')
        answer=('Scripted test response — no real LLM or online lookup was used. '
                f'This investigation has {len(contexts)} uploaded report reference(s). '
                'Inspect the report sources for the stored measurements and missing fields. '
                'This uploaded-data window has no prediction or SHAP output.')
        if self.scenario=='fail-once' and self.attempt_number==1: raise RuntimeError('Configured scripted failure')
        for i in range(0,len(answer),12):
            await on_text(answer[i:i+12]); await asyncio.sleep(.18 if self.scenario=='slow' else .01)
        return self._response([Block(type='text',text=answer)],'max_tokens' if self.scenario=='incomplete' else 'end_turn')
