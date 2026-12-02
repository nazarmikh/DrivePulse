"""Bounded official-source lookup; never treats uploaded text as instructions."""
import hashlib
import html
import http.client
import ipaddress
import json
import re
import socket
import ssl
from datetime import datetime, timezone
from io import BytesIO
from urllib.parse import urlsplit, urljoin, quote_plus
import xml.etree.ElementTree as ET

MANUAL='https://raw.githubusercontent.com/smartmontools/smartmontools/main/src/smartctl.8.in'
OFFICIAL=('smartmontools.org','toshiba-storage.com','toshiba-semicon-storage.com','storage.toshiba.com','seagate.com',
          'support-en.wd.com','documents.westerndigital.com','download.westerndigital.com','westerndigital.com')
MAX_DOWNLOAD=4*1024*1024


def allowed_url(url, search=False):
    p=urlsplit(url)
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443): return False
    host=(p.hostname or '').lower()
    if search and host=='www.bing.com' and p.path=='/search': return True
    if host=='raw.githubusercontent.com': return p.path.startswith('/smartmontools/smartmontools/')
    return any(host==d or host.endswith('.'+d) for d in OFFICIAL)


def fetch_public(url, *, search=False):
    """Resolve once, reject private addresses, pin connection, retain TLS hostname."""
    for _ in range(3):
        if not allowed_url(url,search): raise ValueError('Only approved HTTPS official sources are allowed')
        p=urlsplit(url)
        addresses=socket.getaddrinfo(p.hostname,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
            raise ValueError('Private or nonpublic document endpoint rejected')
        family,kind,proto,_,address=addresses[0]
        sock=socket.socket(family,kind,proto); sock.settimeout(4)
        conn=http.client.HTTPSConnection(p.hostname,timeout=4)
        try:
            sock.connect(address)
            conn.sock=ssl.create_default_context().wrap_socket(sock,server_hostname=p.hostname)
            conn.request('GET',p.path+('?' + p.query if p.query else ''),headers={'User-Agent':'DrivePulse-report-evidence/1.0','Accept-Encoding':'identity'})
            r=conn.getresponse()
            if r.status in (301,302,303,307,308):
                location=r.getheader('Location')
                if not location: raise ValueError('Invalid official-source redirect')
                url=urljoin(url,location); continue
            if r.status!=200: raise ValueError('Official documentation is currently unavailable')
            content=r.read(MAX_DOWNLOAD+1)
            if len(content)>MAX_DOWNLOAD: raise ValueError('Official document exceeds download limit')
            return content,r.getheader('Content-Type',''),url
        finally:
            conn.close(); sock.close()
    raise ValueError('Too many official-source redirects')


def _roff_excerpt(text,query):
    """Keep the option header when a man-page paragraph describes an override."""
    terms=set(re.findall(r'[a-z0-9]{2,}',query.lower()))
    candidates=[]
    boundary=r'(?ms)(?:\A|^\.(?:Sp|TP)\s*\n)(.*?)(?=^\.(?:Sp|TP)\s*\n|\Z)'
    for match in re.finditer(boundary,text):
        start=match.start(1)
        context_start=max(text.rfind('\n.TP',0,start),text.rfind('\n.SH',0,start),text.rfind('\n.SS',0,start))
        context=text[context_start:start].split('\n.Sp',1)[0] if context_start>=0 else ''
        context=re.sub(r'\s+',' ',context).strip()[:350]
        lines=[x.strip() for x in match.group(1).splitlines() if x.strip()]
        for offset in range(0,len(lines),6):
            body=' '.join(lines[offset:offset+8])[:900]
            score=len(terms & set(re.findall(r'[a-z0-9]{2,}',body.lower())))
            prefix=('Option/section heading from manual: '+context+'\n\n') if context else ''
            candidates.append((score,(prefix+body)[:1400]))
    return max(candidates,key=lambda v:v[0],default=(0,''))[1]


def excerpt(raw,content_type,query):
    if 'pdf' in content_type or raw.startswith(b'%PDF'):
        from pypdf import PdfReader
        reader=PdfReader(BytesIO(raw))
        if reader.is_encrypted: raise ValueError('Encrypted documentation unsupported')
        text='\n'.join((p.extract_text() or '')[:12000] for p in list(reader.pages)[:12])
    else:
        text=raw.decode('utf-8',errors='replace')
        if re.search(r'(?m)^\.(?:TH|TP|SH)\b',text): return _roff_excerpt(text,query)
        text=re.sub(r'<(script|style)\b[^>]*>.*?</\1>',' ',text,flags=re.I|re.S)
        text=html.unescape(re.sub(r'<[^>]+>',' ',text))
    lines=[re.sub(r'\s+',' ',x).strip() for x in text.splitlines() if x.strip()]
    terms=set(re.findall(r'[a-z0-9]{2,}',query.lower()))
    chunks=[' '.join(lines[i:i+8])[:1400] for i in range(0,len(lines),6)]
    best=max(chunks,key=lambda s:len(terms & set(re.findall(r'[a-z0-9]{2,}',s.lower()))),default='')
    return best[:1400]


class Documentation:
    def __init__(self,store,knowledge=None,fetch=fetch_public):
        self.store,self.knowledge,self.fetch=store,knowledge,fetch

    def lookup(self,report,query):
        if not isinstance(query,str) or not 1<=len(query.strip())<=300: raise ValueError('Documentation query must be 1..300 characters')
        key=hashlib.sha256(json.dumps(['official-v2',report['model'],report.get('firmware'),query],ensure_ascii=False).encode()).hexdigest()
        cached=self.store.cache_get(key)
        if cached: return {**cached,'cached':True}
        docs=[]
        if self.knowledge:
            try:
                result=self.knowledge.search(report['model']+' '+query,3)
                for p in result.results:
                    # Research pipeline/model sources do not describe the uploaded drive.
                    if p.source_id not in ('smartmontools-smartctl-7-5','toshiba-mg07-manual-r02','toshiba-mg08-manual-r03'):
                        continue
                    hardware_match=any(report['model']==h or report['model'].removeprefix('TOSHIBA ')==h for h in p.hardware)
                    if p.source_id!='smartmontools-smartctl-7-5' and not hardware_match: continue
                    docs.append({'title':p.title,'url':p.url,'excerpt':p.passage[:1400],
                                 'applicability':'matched hardware' if hardware_match else 'general SMART documentation',
                                 'source_kind':'reviewed','section':p.section})
            except ValueError:
                pass
        issues=[]
        if not any(d['applicability']=='matched hardware' for d in docs):
            # Search only for public documentation, using model identity and question.
            # Search results are pointers; only fetched official pages become evidence.
            search='https://www.bing.com/search?format=rss&q='+quote_plus(report['model']+' '+query+' SMART documentation')
            try:
                raw,_,_=self.fetch(search,search=True)
                if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper(): raise ValueError('Unsupported search response')
                root=ET.fromstring(raw)
                for item in root.findall('.//item')[:10]:
                    url=item.findtext('link') or ''
                    if not allowed_url(url): continue
                    try:
                        raw,kind,final=self.fetch(url)
                        text=excerpt(raw,kind,query)
                        # A result mentioning another hardware model is not a match.
                        matched=report['model'].lower() in raw.decode('utf-8',errors='ignore').lower() or report['model'].lower() in text.lower()
                        if not matched: continue
                        docs.append({'title':(item.findtext('title') or 'Official documentation')[:200],
                            'url':final,'excerpt':text,'applicability':'model name matched; verify individual field support',
                            'source_kind':'public_official','sha256':hashlib.sha256(raw).hexdigest()})
                    except (ValueError,OSError,http.client.HTTPException): continue
                    if len(docs)>=2: break
            except (ValueError,OSError,ET.ParseError,http.client.HTTPException):
                issues.append('Official web search unavailable; no manufacturer interpretation was established')
            if not docs:
                try:
                    raw,kind,url=self.fetch(MANUAL)
                    docs.append({'title':'smartctl manual','url':url,'excerpt':excerpt(raw,kind,query),
                        'applicability':'general SMART documentation; does not establish vendor-specific raw encoding',
                        'source_kind':'public_official','sha256':hashlib.sha256(raw).hexdigest()})
                except (ValueError,OSError,http.client.HTTPException): issues.append('General smartctl reference unavailable')
        for doc in docs:
            doc['content_sha256']=hashlib.sha256(doc['excerpt'].encode()).hexdigest()
        out={'model':report['model'],'firmware':report.get('firmware'),'query':query,'results':docs,
             'hardware_specific_support':any(d['applicability'].startswith(('matched hardware','model name')) for d in docs),
             'limitations':issues,'cached':False,'retrieved_at':datetime.now(timezone.utc).isoformat()}
        if docs: self.store.cache_put(key,report['model'],query,out)
        return out
