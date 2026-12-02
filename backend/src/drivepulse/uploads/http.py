"""Original-byte report uploads: preview then explicit confirmation/import."""
import asyncio
from uuid import UUID
from pydantic import Field
from starlette.responses import Response
from starlette.routing import Route
from drivepulse.chat.api.http import Submit, Json
from drivepulse.chat.api.store import ChatError
from .evidence import ReportSelection
from .parser import parse_report, MAX_BYTES


class UploadSubmit(Submit):
    context:list[ReportSelection]=Field(default_factory=list,max_length=10)


async def raw_body(request):
    if request.headers.get('content-type','').split(';')[0]!='application/json': raise ChatError('unsupported_report_type',415)
    data=bytearray()
    async for chunk in request.stream():
        if len(data)+len(chunk)>MAX_BYTES: raise ChatError('report_too_large',413)
        data.extend(chunk)
    return bytes(data)


def add_report_routes(app,service):
    store=service.evidence.store
    async def preview(request):
        try: value=await asyncio.to_thread(parse_report,await raw_body(request))
        except ValueError as error: raise ChatError('invalid_report',422,str(error)) from None
        return Json({k:v for k,v in value.items() if k not in ('original','attributes','logs')} |
            {'attribute_count':len(value['attributes']),'available_attribute_ids':[a['id'] for a in value['attributes']],
             'log_sections':list(value['logs'])})
    async def reports(request):
        q=request.query_params
        if request.method=='GET':
            return Json(await asyncio.to_thread(store.list,int(q.get('limit','30')),int(q.get('offset','0'))))
        if q.get('confirmed')!='true': raise ChatError('confirmation_required',422,'Preview and confirm the report before importing')
        if q.get('confirm_hdd') not in (None,'true','false'): raise ChatError('invalid_request',422)
        try:
            value=await asyncio.to_thread(store.import_report,await raw_body(request),model=q.get('model'),
                label=q.get('label'),observed_at=q.get('observed_at'),drive_id=q.get('drive_id'),confirm_hdd=q.get('confirm_hdd')=='true')
        except ValueError as error: raise ChatError('invalid_report',422,str(error)) from None
        return Json(value,status_code=201 if value['inserted'] else 200)
    async def report(request):
        ident=UUID(request.path_params['report_id'])
        if request.method=='DELETE':
            await asyncio.to_thread(store.delete,ident)
            return Response(status_code=204)
        return Json(await asyncio.to_thread(store.read,ident,True))
    app.routes.extend([Route('/reports/preview',preview,methods=['POST']),
        Route('/reports',reports,methods=['GET','POST']),Route('/reports/{report_id}',report,methods=['GET','DELETE'])])
