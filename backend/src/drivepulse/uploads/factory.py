"""Reuse lifecycle/accounting while exposing only uploaded-evidence tools."""
from drivepulse.chat.api.service import ChatService
from .storage import ReportStore
from .documents import Documentation
from .evidence import UploadEvidence, build_upload_server, SYSTEM


def uploaded_service(url,provider_factory,*,knowledge=None,documents=None,**kwargs):
    store=ReportStore(url)
    evidence=UploadEvidence(store,documents or Documentation(store,knowledge))
    return ChatService(url,evidence,provider_factory,evidence,workspace='uploads',
        server_builder=build_upload_server,system_prompt=SYSTEM,**kwargs)
