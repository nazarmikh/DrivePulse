"""Bounded smartctl ATA HDD parser. Original representations remain evidence."""
import hashlib
import json
from datetime import datetime, timezone

MAX_BYTES = 2 * 1024 * 1024


def fail(message):
    raise ValueError(message)


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            fail('Duplicate JSON keys are not supported')
        result[key] = value
    return result


def parse_report(raw):
    if not raw or len(raw) > MAX_BYTES:
        fail('Report must be a nonempty JSON file no larger than 2 MiB')
    try:
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_pairs,
                          parse_constant=lambda _: fail('Non-finite JSON numbers are not supported'))
    except (UnicodeError, RecursionError, json.JSONDecodeError):
        fail('Invalid UTF-8 JSON report')
    count = 0
    def bounded(value, depth=0):
        nonlocal count
        count += 1
        if depth > 24 or count > 100000:
            fail('Report structure exceeds supported limits')
        if isinstance(value, dict):
            for k, v in value.items():
                if len(k) > 200 or '\x00' in k: fail('Invalid report field name')
                try: k.encode('utf-8')
                except UnicodeError: fail('Invalid Unicode report field name')
                bounded(v, depth+1)
        elif isinstance(value, list):
            for v in value: bounded(v, depth+1)
        elif isinstance(value, str):
            if len(value) > 16000 or '\x00' in value: fail('Report string exceeds supported limits')
            try: value.encode('utf-8')
            except UnicodeError: fail('Invalid Unicode report string')
        elif isinstance(value, float):
            import math
            if not math.isfinite(value): fail('Non-finite JSON numbers are not supported')
            if abs(value)>2**53: fail('Floating-point value exceeds supported precision; use an integer counter')
    bounded(data)
    version=data.get('json_format_version') if isinstance(data,dict) else None
    if not isinstance(version,list) or not version or type(version[0]) is not int or version[0]!=1 or not isinstance(data.get('smartctl'), dict):
        fail('Expected a smartctl JSON report (format version 1)')
    device = data.get('device')
    if not isinstance(device, dict) or device.get('protocol') != 'ATA':
        fail('This version supports ATA/SATA HDD reports only; NVMe/SCSI reports are unsupported')
    rate = data.get('rotation_rate')
    if rate is not None and (type(rate) is not int or rate < 0): fail('Invalid rotation rate')
    if rate == 0: fail('SSD reports are not supported in this version')
    status=data.get('smart_status')
    if status is not None and (not isinstance(status,dict) or (status.get('passed') is not None and type(status['passed']) is not bool)):
        fail('Invalid report-declared SMART status')
    exit_status=data['smartctl'].get('exit_status')
    if exit_status is not None and (type(exit_status) is not int or not 0<=exit_status<=255): fail('Invalid smartctl collection status')
    attributes = data.get('ata_smart_attributes', {}).get('table', []) if isinstance(data.get('ata_smart_attributes', {}), dict) else None
    if not isinstance(attributes, list) or len(attributes) > 253: fail('Invalid SMART attribute table')
    seen = set()
    for a in attributes:
        if not isinstance(a, dict) or type(a.get('id')) is not int or not 1 <= a['id'] <= 253 or a['id'] in seen:
            fail('Invalid or duplicate SMART attribute ID')
        seen.add(a['id'])
        for key in ('name','when_failed'):
            if a.get(key) is not None and not isinstance(a[key],str): fail('Invalid SMART attribute text field')
        if 'raw' in a and a['raw'] is not None and not isinstance(a['raw'], dict): fail('Invalid raw attribute representation')
        for key in ('value', 'worst', 'thresh'):
            if key in a and a[key] is not None and type(a[key]) is not int: fail('Invalid normalized SMART value')
        if a.get('raw'):
            for key, v in a['raw'].items():
                if isinstance(v, (dict,list)) or isinstance(v,bool): fail('Invalid raw attribute representation')
    # These named smartctl fields have format-defined units, unlike vendor raw values.
    # Reject malformed types rather than attach a unit to a string or boolean.
    for field, key in (('temperature','current'),('power_on_time','hours'),('user_capacity','bytes')):
        obj=data.get(field)
        if obj is None: continue
        if not isinstance(obj,dict): fail('Invalid named measurement object')
        value=obj.get(key)
        if value is None: continue
        kinds=(int,float) if field=='temperature' else (int,)
        if type(value) not in kinds or (field!='temperature' and value<0):
            fail('Invalid named measurement value')
    cycles=data.get('power_cycle_count')
    if cycles is not None and (type(cycles) is not int or cycles<0): fail('Invalid power cycle count')
    logs = {k: data[k] for k in ('ata_smart_error_log','ata_smart_self_test_log','ata_smart_extended_self_test_log') if isinstance(data.get(k),dict) and data[k]}
    if not attributes and not logs:
        fail('No supported SMART attributes or diagnostic logs were collected; collection errors are not drive failures')
    def identity(key):
        value = data.get(key)
        if value is not None and (not isinstance(value,str) or len(value)>200): fail('Invalid hardware identity field')
        return value if value and value.strip() and value.strip().upper() not in ('REDACTED','UNKNOWN','N/A','NA','XXX') else None
    observed = None
    local = data.get('local_time')
    if isinstance(local,dict) and type(local.get('time_t')) is int:
        try: observed = datetime.fromtimestamp(local['time_t'], timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError): fail('Invalid report observation timestamp')
    warning = []
    if not observed: warning.append('Observation time unavailable; upload time is not measurement time')
    if not identity('model_name'): warning.append('Exact model must be supplied before hardware-specific lookup')
    if not identity('firmware_version'): warning.append('Firmware unavailable')
    if not identity('serial_number'): warning.append('Serial missing or redacted; use a local label or explicitly associate reports')
    if not logs: warning.append('No supported error or self-test logs available')
    if rate is None: warning.append('Report does not establish HDD media type; confirmation is required')
    return {'sha256':hashlib.sha256(raw).hexdigest(), 'model':identity('model_name'),
        'family':identity('model_family'),'firmware':identity('firmware_version'),'serial':identity('serial_number'),
        'observed_at':observed,'media_confirm_required':rate is None,'attributes':attributes,'logs':logs,
        'reported_health':data.get('smart_status'), 'collection':data['smartctl'],
        'warnings':warning,'device':device,'rotation_rate':rate,
        'reported_identity':{k:data.get(k) for k in ('model_name','model_family','firmware_version','serial_number')},
        'reported_measurements':{k:data[k] for k in ('temperature','power_on_time','power_cycle_count','user_capacity','interface_speed') if k in data}}
