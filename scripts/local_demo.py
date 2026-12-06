"""Windows-only scripted demo lifecycle. No inference, resets or unknown PID kills."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from urllib.request import Request, urlopen, ProxyHandler, build_opener
from urllib.parse import quote
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / '.local-demo'
SAFE_ENV = {'PATH', 'SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'TEMP', 'TMP',
            'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'PROGRAMFILES', 'PROGRAMFILES(X86)',
            'PROGRAMDATA', 'SYSTEMDRIVE', 'HOMEDRIVE', 'HOMEPATH', 'PROCESSOR_ARCHITECTURE'}


class Problem(Exception):
    pass


def environment():
    # Nothing inherited from .env, provider settings or NEXT_PUBLIC_* reaches children.
    env = {k: v for k, v in os.environ.items() if k.upper() in SAFE_ENV}
    env.update(PYTHONUNBUFFERED='1', NEXT_TELEMETRY_DISABLED='1', NO_COLOR='1')
    return env


def run(command, *, env=None, cwd=ROOT, timeout=60):
    try:
        result = execute(command, str(cwd), env or environment(), timeout)
    except (OSError, subprocess.TimeoutExpired):
        raise Problem('A prerequisite command failed or timed out. Check docs/local-demo.md and service logs.') from None
    if result.returncode:
        # Command output may contain credentials (Docker inspect/config, psycopg).
        raise Problem(f'{Path(command[0]).stem} check failed. Check Docker/dependencies/private configuration; see docs/local-demo.md.')
    return result.stdout.strip()


def execute(command, cwd, env, timeout):
    if os.name=='nt':
        from demo_process import capture
        # Win32 CreateProcess requires an executable path (unlike subprocess's
        # PATH lookup). Never resolve private settings into command arguments.
        executable=shutil.which(command[0]) or command[0]
        return capture([executable,*command[1:]],cwd,env,timeout)
    return subprocess.run(command,cwd=cwd,env=env,capture_output=True,text=True,
                          encoding='utf-8',errors='replace',timeout=timeout)


def read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise Problem(f'Cannot read {path.name}; use valid JSON or consult docs/local-demo.md.') from None


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2), encoding='utf-8')
    for attempt in range(40):  # Windows refuses a replace while another process briefly has the file open
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


def config(path):
    value = read(path)
    if not isinstance(value, dict) or set(value) - {'postgres_password', 'postgres_port', 'api_port', 'frontend_port', 'compose_project'}:
        raise Problem('Unknown private configuration fields. Use the example in docs/local-demo.md.')
    password = value.get('postgres_password')
    if not isinstance(password, str) or len(password) < 12 or any(c in password for c in '\0\r\n'):
        raise Problem('Set postgres_password to a private password of at least 12 characters (one line).')
    value = {'postgres_port': 5433, 'api_port': 8000, 'frontend_port': 3000,
             'compose_project': 'drivepulse-demo-' + hashlib.sha256(str(ROOT).lower().encode()).hexdigest()[:10], **value}
    import re
    if not isinstance(value['compose_project'], str) or not re.fullmatch(r'[a-z][a-z0-9-]{2,60}', value['compose_project']):
        raise Problem('compose_project must be a lower-case Docker project name (3–61 letters, digits or hyphens).')
    ports = [value[k] for k in ('postgres_port', 'api_port', 'frontend_port')]
    if any(type(p) is not int or not 1024 <= p <= 65535 for p in ports) or len(set(ports)) != 3:
        raise Problem('Set three distinct integer ports between 1024 and 65535 in the private configuration.')
    return value


def fingerprint(c):
    # Password never becomes status output or a persisted password hash.
    public = {k:v for k,v in c.items() if k != 'postgres_password'}
    public['python'] = str(Path(sys.executable).resolve())
    public['root'] = str(ROOT)
    return hashlib.sha256(json.dumps(public, sort_keys=True).encode()).hexdigest()


def secure_state():
    STATE.mkdir(exist_ok=True)
    # Temporary launch requests carry a database URL. Limit Windows directory ACL
    # before writing them; children inherit this ACL. Never echo a secret to a shell.
    import csv
    sid = next(csv.reader([run(['whoami', '/user', '/fo', 'csv', '/nh'])]))[1]
    run(['icacls', str(STATE), '/inheritance:r', '/grant:r', f'*{sid}:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F'])


@contextmanager
def locked():
    import msvcrt
    with (STATE / 'lifecycle.lock').open('a+b') as handle:
        handle.seek(0); handle.write(b'0'); handle.flush(); handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise Problem('Another start/status/stop operation is active. Wait for it to finish.') from None
        try:
            yield
        finally:
            handle.seek(0); msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def free_port(port):
    with socket.socket() as s:
        try:
            # Exclusive bind prevents Windows SO_REUSEADDR accepting an occupied port.
            if os.name == 'nt':
                s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            s.bind(('127.0.0.1', port))
        except OSError:
            raise Problem(f'Port {port} is occupied by an unverified service. Leave it running; choose a different port in the private configuration.') from None


def preflight():
    if not (3,11) <= sys.version_info[:2] < (3,13):
        raise Problem('Use supported Python 3.11 or 3.12; see docs/local-demo.md.')
    for tool in ('docker', 'node', 'pnpm'):
        if not shutil.which(tool):
            raise Problem(f'{tool} is missing from PATH. Install the documented prerequisite yourself, then reopen PowerShell.')
    run(['docker', 'info', '--format', '{{.ServerVersion}}'])
    endpoint = run(['docker', 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'])
    if not endpoint.startswith('npipe://'):
        raise Problem('Select a local Docker Desktop named-pipe context. Remote Docker endpoints are outside this local-only launcher.')
    run(['docker', 'compose', 'version'])
    node = run(['node', '--version']).lstrip('v').split('.')
    if int(node[0]) not in (22,24):
        raise Problem('Use Node.js 22 or 24 LTS with this launcher.')
    package = read(ROOT/'frontend/package.json')
    if run(pnpm_command(['--version'])) != package['packageManager'].split('@')[1]:
        raise Problem('Use the pnpm version pinned in frontend/package.json; see first-run setup.')
    if not (ROOT/'frontend/node_modules/next/package.json').is_file():
        raise Problem('Frontend dependencies are missing. Run pnpm install --frozen-lockfile in frontend/.')
    if read(ROOT/'frontend/node_modules/next/package.json')['version'] != package['dependencies']['next']:
        raise Problem('Installed Next.js differs from the declared version. Run pnpm install --frozen-lockfile in frontend/.')
    for file in ('.env', '.env.local', '.env.development', '.env.development.local'):
        if (ROOT/'frontend'/file).exists():
            raise Problem('Frontend .env files can override safe scripted configuration. Use a clean launcher worktree and the root private JSON instead; do not delete user files.')
    run([sys.executable, '-c', 'import uvicorn, starlette, httpx, psycopg, pyarrow, lightgbm, pandas; import drivepulse.chat.api.scripted'], env=backend_environment())


def pnpm_command(args):
    path = shutil.which('pnpm')
    if not path:
        raise Problem('pnpm is missing; follow docs/local-demo.md first-run setup.')
    if path.lower().endswith(('.cmd','.bat')):
        # No private configuration or user-controlled strings enter this command.
        return [os.environ.get('COMSPEC', r'C:\Windows\System32\cmd.exe'), '/d', '/s', '/c', subprocess.list2cmdline([path, *args])]
    return [path, *args]


def backend_environment():
    return {**environment(), 'PYTHONPATH': str(ROOT/'backend/src')}


def compose(c, args, extra=None):
    command = ['docker','compose','--project-name',c['compose_project'],'-f',str(ROOT/'compose.postgres.yml')]
    if extra:
        command += ['-f',str(extra)]
    return run(command + args, env={**environment(), 'DRIVEPULSE_POSTGRES_PASSWORD': c['postgres_password'],
                                'DRIVEPULSE_POSTGRES_PORT': str(c['postgres_port'])}, timeout=120)


def inspect_container(ident):
    try:
        return json.loads(run(['docker','inspect',ident]))[0]
    except Problem:
        # Distinguish a genuinely missing container from an unavailable daemon or
        # failed inspect. Never claim cleanup succeeded when ownership is unknown.
        ids=run(['docker','ps','--all','--no-trunc','--format','{{.ID}}']).splitlines()
        if any(i.startswith(ident) for i in ids):
            raise Problem('Cannot inspect the tracked PostgreSQL container; restore Docker access before stop.')
        return None


def compatible_container(info, c):
    labels = info['Config'].get('Labels', {})
    env = set(info['Config']['Env'])
    ports = info['HostConfig']['PortBindings'] or {}
    return (labels.get('com.docker.compose.project') == c['compose_project']
        and labels.get('com.docker.compose.service') == 'postgres'
        and info['Config']['Image'] == 'postgres:17.11'
        and {f"POSTGRES_PASSWORD={c['postgres_password']}", 'POSTGRES_DB=drivepulse','POSTGRES_USER=drivepulse'} <= env
        and ports == {'5432/tcp':[{'HostIp':'127.0.0.1','HostPort':str(c['postgres_port'])}]})


def wait_for(check, label, seconds=90, owner=None):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if owner and not process_running(owner):
            raise Problem(f'{label} process exited or lost its supervisor. Inspect its .local-demo service.log.')
        try:
            result = check()
            if result:
                return result
        except (OSError, ValueError, Problem):
            pass
        time.sleep(.5)
    raise Problem(f'{label} did not become ready. Inspect .local-demo logs and docs/local-demo.md; no success was reported.')


def database(c, state):
    ids = compose(c, ['ps','--all','--quiet','postgres']).splitlines()
    if len(ids) > 1:
        raise Problem('Multiple PostgreSQL containers match this project. Choose an unambiguous compose_project.')
    if ids:
        info = inspect_container(ids[0])
        if not info or not compatible_container(info,c):
            raise Problem('Existing PostgreSQL container differs in image, credentials or loopback port. Choose another compose_project/port or restore its matching private configuration.')
        if not info['State']['Running']:
            # Existing container/data is kept; only this activation is owned.
            state['database'] = {'id':info['Id'], 'owned':False}
            save(STATE/'state.json',state)
            run(['docker','start',info['Id']])
            info = inspect_container(info['Id'])
            state['database'].update(owned=True, started=info['State']['StartedAt'])
        elif 'database' not in state:
            state['database'] = {'id':info['Id'], 'owned':False}
    else:
        free_port(c['postgres_port'])
        # A unique ownership label lets failed-start cleanup identify even a create
        # that succeeds before docker compose itself times out.
        override = STATE/'compose-owner.json'
        save(override, {'services':{'postgres':{'labels':{'io.drivepulse.launcher':state['token']}}}})
        state['database'] = {'owned':True, 'creation_token':state['token']}
        save(STATE/'state.json',state)
        compose(c, ['up','--detach','--no-recreate','postgres'], override)
        info = inspect_container(compose(c,['ps','--all','--quiet','postgres']))
        if not info or info['Config']['Labels'].get('io.drivepulse.launcher') != state['token']:
            raise Problem('PostgreSQL ownership could not be confirmed; inspect Docker before retrying.')
        state['database'].update(id=info['Id'],started=info['State']['StartedAt'])
    save(STATE/'state.json',state)
    def ready():
        info = inspect_container(state['database']['id'])
        return info and info['State']['Running'] and info['State'].get('Health',{}).get('Status') == 'healthy'
    wait_for(ready,'PostgreSQL',120)


def prepare(c):
    url = f"postgresql://drivepulse:{quote(c['postgres_password'],safe='')}@127.0.0.1:{c['postgres_port']}/drivepulse?connect_timeout=5"
    env = {**backend_environment(),'DRIVEPULSE_DATABASE_URL':url}
    run([sys.executable,'-m','drivepulse.prediction','migrate'],env=env)
    result = json.loads(run([sys.executable,'-m','drivepulse.prediction','import-demo'],env=env,timeout=300))
    # Resolve the declared date from the installed packaged dataset, without
    # independently inventing source IDs, stream IDs or selecting an arbitrary row.
    raw = run([sys.executable,'-c', 'from drivepulse.prediction.demo import DEMO_DATE; print(DEMO_DATE)'],env=env)
    knowledge = json.loads(run([sys.executable, '-m', 'drivepulse.knowledge', 'ingest',
        '--corpus', str(ROOT/'knowledge'), '--retriever', 'bm25'], env=env))
    if not all(isinstance(result.get(k),str) and result[k] for k in ('source_id','stream_id')):
        raise Problem('Demo importer did not return exact source and stream references.')
    result['knowledge'] = knowledge
    return url, {'source_id':result['source_id'],'stream_id':result['stream_id'],'date':raw,
                 'knowledge_index_id':knowledge['index_id']}, result


def process_running(record):
    try:
        status = read(Path(record['directory'])/'status.json')
        return status.get('token') == record['token'] and status['state'] == 'running' and 0 <= time.time()-status['heartbeat'] < 5 and incarnation_alive(status)
    except (Problem, KeyError, TypeError):
        return False


def incarnation_alive(status):
    from demo_process import identity
    expected = status.get('identity')
    return bool(expected) and identity(expected[0]) == expected


def launch(kind, command, cwd, env, secrets, state):
    directory = STATE / (kind + '-' + uuid4().hex)
    directory.mkdir()
    record = {'directory':str(directory),'token':uuid4().hex}
    state[kind] = record
    save(STATE/'state.json',state)  # register before creating any child
    save(directory/'request.json',dict(command=command,cwd=str(cwd),env=env,redact=secrets,token=record['token']))
    subprocess.Popen([sys.executable,str(ROOT/'scripts/demo_process.py'),str(directory)],
        env=environment(),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        close_fds=True)
    wait_for(lambda:process_running(record),kind+' process',15)


def stop_process(record):
    # Token control, never a persisted PID. Even a delayed supervisor reads this
    # request on startup and stops its own handle-owned tree.
    directory = Path(record['directory'])
    if directory.parent != STATE or not directory.is_dir():
        raise Problem('Invalid process ownership path; no process was stopped.')
    save(directory/'stop.json',{'token':record['token']})
    def ended():
        if not (directory/'status.json').exists():
            # Cancel a request not yet consumed. A delayed supervisor cannot spawn.
            (directory/'request.json').unlink(missing_ok=True)
            return True
        status=read(directory/'status.json')
        return status.get('token')!=record['token'] or status['state']!='running' or not incarnation_alive(status)
    wait_for(ended,'Owned process stop',15)


def stop_database(state):
    db = state.get('database',{})
    if db.get('owned'):
        ident = db.get('id')
        if not ident and db.get('creation_token'):
            # Recover an interrupted compose create using its unguessable label.
            ids = run(['docker','ps','--all','--quiet','--filter','label=io.drivepulse.launcher='+db['creation_token']]).splitlines()
            ident = ids[0] if len(ids)==1 else None
        info = inspect_container(ident) if ident else None
        if info and info['State']['Running']:
            owns = (info['Config'].get('Labels',{}).get('io.drivepulse.launcher') == db.get('creation_token')) if not db.get('started') else info['State']['StartedAt'] == db['started']
            if owns:
                try:
                    run(['docker','stop',info['Id']],timeout=45)
                except Problem:
                    raise Problem('database could not be stopped') from None
            else:
                raise Problem('database ownership changed; left running')


def cleanup(state):
    errors = []
    for kind in ('frontend','backend'):
        if kind in state:
            try:
                stop_process(state[kind])
            except Problem:
                errors.append(kind)
    try:
        stop_database(state)
    except Problem as error:
        errors.append(str(error))
    state['phase'] = 'stopped' if not errors else 'cleanup-required'
    save(STATE/'state.json',state)
    if errors:
        raise Problem('Cleanup needs review: '+', '.join(errors)+'. No volumes or containers were removed.')


def http(port, path, origin=None):
    headers={'X-DrivePulse-Mode':'scripted'}
    if origin:
        headers['Origin']=origin
    # Ignore proxy settings for loopback readiness; do not leak to proxy endpoints.
    with build_opener(ProxyHandler({})).open(Request(f'http://127.0.0.1:{port}{path}',headers=headers), timeout=3) as response:
        body = response.read(2_000_000)
        return response.status, response.headers, body


def backend_ready(c, refs):
    origin=f"http://127.0.0.1:{c['frontend_port']}"
    code,headers,body=http(c['api_port'],'/configuration',origin)
    if code!=200 or json.loads(body).get('provider_mode')!='scripted' or headers.get('access-control-allow-origin')!=origin:
        return False
    _,_,body=http(c['api_port'],'/drives?limit=1',origin)
    value=json.loads(body)
    item=value.get('items',[None])[0] if value.get('items') else None
    if not item or value.get('context_date')!=refs['date']:
        return False
    if item.get('dataset_id')!=refs['source_id'] or item.get('date')!=refs['date'] or not all(item.get(k) for k in ('drive_id','prediction_id','snapshot_id')):
        return False
    return item


def frontend_ready(c):
    _,_,body=http(c['frontend_port'],'/workspace')
    # The workspace renders in the browser, so the server HTML only carries the page title and a loading
    # placeholder. The launcher separately verifies the stored drives through the API before reporting success.
    return b'DrivePulse' in body and b'Workspace' in body


def start(c):
    print('Checking local Docker, runtimes and installed dependencies...',flush=True)
    preflight()
    old=read(STATE/'state.json') if (STATE/'state.json').exists() else None
    if old and old['phase']!='stopped':
        if old['fingerprint']!=fingerprint(c):
            raise Problem('Launcher configuration changed while resources are tracked. Run stop with this worktree before changing ports/runtime/project, then start again.')
        if old['phase']=='running' and all(process_running(old.get(k,{})) for k in ('backend','frontend')):
            # Revalidate Docker authentication/configuration and real stored context.
            database(c,old)
            print('Rechecking repeat-safe demo preparation...',flush=True)
            _,refs,result=prepare(c)
            save(STATE/'preparation.json',result)
            if refs!=old['references'] or not backend_ready(c,refs) or not frontend_ready(c):
                raise Problem('Existing launcher services are incompatible/unhealthy. Inspect logs and run stop before retrying.')
            print('Already running; repeat-safe preparation checked. '+workspace(c))
            return
        raise Problem('Stale or incomplete launcher state. Run status, then stop to clean only tracked resources before retrying.')
    # Reject unknown HTTP listeners before touching any database or owned service.
    free_port(c['api_port']);free_port(c['frontend_port'])
    state={'phase':'starting','fingerprint':fingerprint(c),'token':uuid4().hex,
           'ports':{k:c[k] for k in ('api_port','frontend_port','postgres_port')}}
    save(STATE/'state.json',state)
    try:
        print('Preparing local PostgreSQL (persistent data is preserved)...',flush=True)
        database(c,state)
        print('Applying migrations and importing the packaged demo; this can take a few minutes...',flush=True)
        url,refs,result=prepare(c)
        state['references']=refs
        save(STATE/'preparation.json',result)
        env={**backend_environment(),'DRIVEPULSE_DATABASE_URL':url,
             'DRIVEPULSE_SOURCE_ID':refs['source_id'],'DRIVEPULSE_ALERT_STREAM_ID':refs['stream_id'],
             'DRIVEPULSE_DEMO_DATE':refs['date'],'DRIVEPULSE_CHAT_PROVIDER':'scripted',
             'DRIVEPULSE_KNOWLEDGE_INDEX_ID':refs['knowledge_index_id'],
             'DRIVEPULSE_SCRIPT_SCENARIO':'normal','DRIVEPULSE_CHAT_PORT':str(c['api_port']),
             'DRIVEPULSE_CHAT_ORIGINS':f"http://127.0.0.1:{c['frontend_port']}"}
        print('Starting the scripted backend...',flush=True)
        launch('backend',[sys.executable,'-m','drivepulse.chat.api'],ROOT/'backend',env,[url,c['postgres_password'],quote(c['postgres_password'],safe='')],state)
        wait_for(lambda:backend_ready(c,refs),'Scripted backend / exact stored demo drives',owner=state['backend'])
        front={**environment(),'NEXT_PUBLIC_DRIVEPULSE_API_URL':f"http://127.0.0.1:{c['api_port']}",
               'NEXT_PUBLIC_DRIVEPULSE_FIXTURES':'0'}
        print('Starting the frontend workspace...',flush=True)
        launch('frontend',pnpm_command(['dev','--hostname','127.0.0.1','--port',str(c['frontend_port'])]),ROOT/'frontend',front,[],state)
        wait_for(lambda:frontend_ready(c),'Frontend workspace',120,owner=state['frontend'])
        if not all(process_running(state[k]) for k in ('backend','frontend')):
            raise Problem('A service exited during readiness; inspect its log.')
        state['phase']='running';save(STATE/'state.json',state)
        print('Ready: scripted provider, stored demo drives and workspace verified. '+workspace(c))
        print('Logs: '+str(STATE)+' (backend-*/service.log and frontend-*/service.log)')
    except BaseException:
        cleanup(state)
        raise


def workspace(c):
    return f"http://127.0.0.1:{c['frontend_port']}/workspace"


def status():
    if not (STATE/'state.json').exists():
        print('Not started by this launcher. No services were probed or changed.')
        return
    state=read(STATE/'state.json')
    print('Launcher state: '+state['phase'])
    for kind in ('backend','frontend'):
        print(kind+': '+('owned supervisor running' if process_running(state.get(kind,{})) else 'not running / stale'))
    info=inspect_container(state['database']['id']) if state.get('database',{}).get('id') else None
    print('PostgreSQL: '+('running' if info and info['State']['Running'] else 'stopped / unavailable'))
    if state.get('references'):
        c=state['ports']
        try:
            good=backend_ready(c,state['references']) and frontend_ready(c)
        except (OSError,ValueError):
            good=False
        print('Scripted application readiness: '+('verified' if good else 'unavailable / mismatched'))
        if good:
            print(workspace(c))
    print('Logs: '+str(STATE))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('start','status','stop'))
    parser.add_argument('--config',type=Path,default=ROOT/'.env.local-demo.json')
    args=parser.parse_args()
    try:
        if os.name!='nt':
            raise Problem('This entry point supports Windows PowerShell; see docs/local-demo.md.')
        secure_state()
        with locked():
            if args.command=='start':
                start(config(args.config))
            elif args.command=='status':
                status()
            elif (STATE/'state.json').exists():
                cleanup(read(STATE/'state.json'))
                print('Stopped only launcher-owned resources. Reused services, containers, volumes and chats were preserved.')
            else:
                print('No launcher-owned resources to stop.')
    except (Problem, ValueError, KeyError) as error:
        # Only our authored errors are safe for operator output.
        print('Demo startup: '+(str(error) if isinstance(error,Problem) else 'Invalid state or preparation output; inspect docs/local-demo.md.'),file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('Interrupted; run stop to reconcile launcher state.',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
