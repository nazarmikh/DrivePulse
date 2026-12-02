"""Transactional original reports, parsed evidence and explicit metadata provenance."""
import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4, UUID
from psycopg.types.json import Jsonb
from drivepulse.storage.database import connect
from drivepulse.chat.api.store import ChatError, require
from .parser import parse_report


class ReportStore:
    def __init__(self,url): self.url=url

    def import_report(self,raw,*,model=None,label=None,observed_at=None,drive_id=None,confirm_hdd=False):
        parsed=parse_report(raw)
        for text in (model,label):
            if text is not None and (not text.strip() or len(text)>200): raise ValueError('Invalid supplied identity')
        if model and parsed['model'] and model != parsed['model']: raise ValueError('Supplied model conflicts with report identity')
        model=parsed['model'] or model
        if not model: raise ValueError('Supply the exact HDD model')
        if parsed['media_confirm_required'] and not confirm_hdd: raise ValueError('Confirm this report is from an HDD, not an SSD')
        supplemental={}
        if not parsed['model']: supplemental['model']=model
        if observed_at:
            if parsed['observed_at']: raise ValueError('Cannot override the report observation time')
            stamp=datetime.fromisoformat(observed_at.replace('Z','+00:00'))
            if stamp.tzinfo is None: raise ValueError('Supplied observation time must include a timezone')
            supplemental['observed_at']=stamp.astimezone(timezone.utc).isoformat()
        if parsed['media_confirm_required']: supplemental['hdd_confirmed_by_user']=True
        if label: supplemental['label']=label
        with connect(self.url) as c:
            c.execute('SELECT pg_advisory_xact_lock(7017066)')
            if drive_id:
                drive=require(c.execute('SELECT * FROM uploaded_drives WHERE id=%s',(UUID(str(drive_id)),)).fetchone())
                if drive['model']!=model or (parsed['serial'] and drive['serial']!=parsed['serial']):
                    raise ValueError('Selected drive identity conflicts with this report')
            else:
                drive=c.execute('SELECT * FROM uploaded_drives WHERE model=%s AND serial=%s',(model,parsed['serial'])).fetchone() if parsed['serial'] else None
                if not drive:
                    previous=c.execute('SELECT drive_id FROM uploaded_reports WHERE sha256=%s AND metadata=%s',(parsed['sha256'],Jsonb(supplemental))).fetchone()
                    if previous: drive=c.execute('SELECT * FROM uploaded_drives WHERE id=%s',(previous['drive_id'],)).fetchone()
                if not drive:
                    drive=c.execute('INSERT INTO uploaded_drives(id,model,serial,label) VALUES (%s,%s,%s,%s) RETURNING *',
                        (uuid4(),model,parsed['serial'],label or parsed['serial'] or model)).fetchone()
            old=c.execute('SELECT id FROM uploaded_reports WHERE drive_id=%s AND sha256=%s AND metadata=%s',
                (drive['id'],parsed['sha256'],Jsonb(supplemental))).fetchone()
            if old: return {'report':self._read(c,old['id']),'inserted':False}
            ident=uuid4()
            c.execute('INSERT INTO uploaded_reports(id,drive_id,sha256,original,parsed,metadata) VALUES (%s,%s,%s,%s,%s,%s)',
                (ident,drive['id'],parsed['sha256'],raw,Jsonb(parsed),Jsonb(supplemental)))
            return {'report':self._read(c,ident),'inserted':True}

    def _read(self,c,ident,full=False):
        row=require(c.execute('SELECT r.*,d.model,d.serial,d.label FROM uploaded_reports r JOIN uploaded_drives d ON d.id=r.drive_id WHERE r.id=%s',(UUID(str(ident)),)).fetchone())
        if hashlib.sha256(bytes(row['original'])).hexdigest()!=row['sha256']: raise ValueError('Stored report checksum mismatch')
        parsed=row['parsed']
        if parse_report(bytes(row['original']))!=parsed: raise ValueError('Stored parsed evidence differs from original report')
        out={'report_id':str(row['id']),'drive_id':str(row['drive_id']),'sha256':row['sha256'],
            'model':row['model'],'serial':row['serial'],'label':row['metadata'].get('label') or row['label'],
            'drive_label':row['label'],'label_source':'user' if row['metadata'].get('label') else 'drive',
            'observed_at':parsed['observed_at'] or row['metadata'].get('observed_at'),
            'observation_time_source':'report' if parsed['observed_at'] else 'user' if row['metadata'].get('observed_at') else 'unknown',
            'firmware':parsed['firmware'],'family':parsed['family'],'warnings':parsed['warnings'],
            'available_attribute_ids':[a['id'] for a in parsed['attributes']], 'uploaded_at':row['created_at'].isoformat()}
        if full: out.update(attributes=parsed['attributes'],logs=parsed['logs'],reported_health=parsed['reported_health'],
                            collection=parsed['collection'],reported_measurements=parsed['reported_measurements'],reported_identity=parsed['reported_identity'],
                            user_supplied_metadata=row['metadata'])
        return out

    def read(self,ident,full=False):
        with connect(self.url) as c: return self._read(c,ident,full)

    def list(self,limit=30,offset=0):
        if type(limit)is not int or not 1<=limit<=50 or type(offset)is not int or not 0<=offset<=10000: raise ValueError('Invalid report page')
        with connect(self.url) as c:
            ids=c.execute('SELECT id FROM uploaded_reports ORDER BY created_at DESC,id LIMIT %s OFFSET %s',(limit+1,offset)).fetchall()
            return {'items':[self._read(c,r['id']) for r in ids[:limit]],'next_offset':offset+limit if len(ids)>limit else None}

    def delete(self,ident):
        with connect(self.url) as c:
            require(c.execute('DELETE FROM uploaded_reports WHERE id=%s RETURNING id',(UUID(str(ident)),)).fetchone())

    def cache_get(self,key):
        with connect(self.url) as c:
            row=c.execute("SELECT record FROM uploaded_document_cache WHERE id=%s AND created_at>now()-interval '7 days'",(key,)).fetchone()
            return row['record'] if row else None

    def cache_put(self,key,model,query,record):
        with connect(self.url) as c:
            c.execute('INSERT INTO uploaded_document_cache VALUES (%s,%s,%s,%s,now()) ON CONFLICT(id) DO UPDATE SET record=excluded.record,created_at=now()',
                      (key,model,query,Jsonb(record)))
