"""Startup tooling regression checks, no Docker mutations or model calls by default."""
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
spec = importlib.util.spec_from_file_location('local_demo', ROOT/'scripts/local_demo.py')
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.setattr(demo,'STATE',tmp_path)
    return {'postgres_password':'private-testing-only-value','postgres_port':55433,
            'api_port':58000,'frontend_port':53000,'compose_project':'drivepulse-test'}


def test_configuration_is_private_and_bounded(local,tmp_path):
    path=tmp_path/'private.json'
    for value in ({}, {**local,'frontend_port':local['api_port']}, {**local,'api_port':'8000'},
                  {**local,'compose_project':'bad/path'}, {**local,'api_key':'never needed'}):
        path.write_text(json.dumps(value),encoding='utf-8')
        with pytest.raises(demo.Problem):
            demo.config(path)
    path.write_text(json.dumps(local),encoding='utf-8')
    assert demo.config(path)==local
    assert demo.fingerprint(local)==demo.fingerprint({**local,'postgres_password':'different-private-value'})
    assert local['postgres_password'] not in demo.fingerprint(local)


def test_clean_environment_discards_live_and_browser_settings(monkeypatch):
    for name in ('ANTHROPIC_API_KEY','LLM_MODEL','LLM_EFFORT','DRIVEPULSE_CHAT_PROVIDER',
                 'DRIVEPULSE_DATABASE_URL','NEXT_PUBLIC_DRIVEPULSE_FIXTURES','NEXT_PUBLIC_SECRET',
                 'PYTHONPATH','NODE_OPTIONS','HTTP_PROXY','DOCKER_HOST'):
        monkeypatch.setenv(name,'live-or-private-setting')
    assert not any('live-or-private' in v for v in demo.environment().values())


def test_command_errors_never_echo_private_output(monkeypatch):
    from types import SimpleNamespace
    secret='private-password-and-connection-string'
    monkeypatch.setattr(demo,'execute',lambda *a,**k:SimpleNamespace(returncode=1,stdout=secret,stderr=secret))
    with pytest.raises(demo.Problem) as caught:
        demo.run(['docker','inspect','container'])
    assert secret not in str(caught.value)


def test_unknown_port_is_never_killed():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0));listener.listen()
        with pytest.raises(demo.Problem,match='occupied by an unverified service'):
            demo.free_port(listener.getsockname()[1])
        assert listener.fileno()!=-1


def test_readiness_requires_scripted_mode_exact_dataset_and_cors(local,monkeypatch):
    refs={'source_id':'source','stream_id':'stream','date':'2026-05-15'}
    item={'dataset_id':'source','date':refs['date'],'drive_id':'drive','snapshot_id':'snapshot','prediction_id':'prediction'}
    mode='scripted';origin=f"http://127.0.0.1:{local['frontend_port']}"
    def http(port,path,request_origin):
        value={'provider_mode':mode} if path=='/configuration' else {'items':[item],'context_date':refs['date']}
        return 200,{'access-control-allow-origin':origin},json.dumps(value).encode()
    monkeypatch.setattr(demo,'http',http)
    assert demo.backend_ready(local,refs)==item
    mode='anthropic';assert not demo.backend_ready(local,refs)
    mode='scripted';item['dataset_id']='different';assert not demo.backend_ready(local,refs)
    item['dataset_id']='source';item['snapshot_id']='';assert not demo.backend_ready(local,refs)
    item['snapshot_id']='snapshot';origin='http://wrong-origin';assert not demo.backend_ready(local,refs)


def test_unready_service_never_reports_success(monkeypatch):
    clock=iter([0,0,2])
    monkeypatch.setattr(demo.time,'monotonic',lambda:next(clock))
    monkeypatch.setattr(demo.time,'sleep',lambda _:None)
    with pytest.raises(demo.Problem,match='did not become ready'):
        demo.wait_for(lambda:False,'Scripted backend',1)


def test_dead_owned_service_fails_readiness_immediately(monkeypatch):
    monkeypatch.setattr(demo,'process_running',lambda _:False)
    with pytest.raises(demo.Problem,match='process exited'):
        demo.wait_for(lambda:True,'Frontend',owner={'token':'owned'})


def test_stale_or_reused_pid_is_not_a_stop_target(local,tmp_path,monkeypatch):
    directory=tmp_path/'backend-nonce';directory.mkdir()
    record={'directory':str(directory),'token':'new-token','pid':os.getpid()}
    demo.save(directory/'status.json',{'token':'old-token','state':'running','heartbeat':time.time()})
    assert not demo.process_running(record)
    monkeypatch.setattr(subprocess,'run',lambda *a,**k:pytest.fail('No PID command may execute'))
    demo.stop_process(record)
    assert demo.read(directory/'stop.json')=={'token':'new-token'}
    assert os.getpid()==record['pid']


def test_stop_reused_db_and_changed_activation_leave_services_alive(local,monkeypatch):
    calls=[]
    monkeypatch.setattr(demo,'run',lambda command,**kwargs:calls.append(command) or '')
    state={'database':{'id':'container','owned':False}}
    monkeypatch.setattr(demo,'inspect_container',lambda _:pytest.fail('Reused container must not be stopped'))
    demo.cleanup(state);assert not calls
    state={'database':{'id':'container','owned':True,'started':'original-start'}}
    monkeypatch.setattr(demo,'inspect_container',lambda _: {'State':{'Running':True,'StartedAt':'later-start'}})
    with pytest.raises(demo.Problem,match='ownership changed'):
        demo.cleanup(state)
    assert not calls


def test_owned_container_stop_never_removes_container_or_volume(local,monkeypatch):
    commands=[]
    monkeypatch.setattr(demo,'inspect_container',lambda _: {'Id':'exact-container','State':{'Running':True,'StartedAt':'owned-start'}})
    monkeypatch.setattr(demo,'run',lambda cmd,**kw:commands.append(cmd) or '')
    demo.cleanup({'database':{'id':'exact-container','owned':True,'started':'owned-start'}})
    assert commands==[['docker','stop','exact-container']]


def test_existing_database_requires_exact_loopback_mapping_and_configuration(local):
    import copy
    info={'Config':{'Labels':{'com.docker.compose.project':local['compose_project'],'com.docker.compose.service':'postgres'},
                    'Image':'postgres:17.11','Env':['POSTGRES_DB=drivepulse','POSTGRES_USER=drivepulse','POSTGRES_PASSWORD='+local['postgres_password']]},
          'HostConfig':{'PortBindings':{'5432/tcp':[{'HostIp':'127.0.0.1','HostPort':str(local['postgres_port'])}]}}}
    assert demo.compatible_container(info,local)
    assert not demo.compatible_container(info,{**local,'postgres_password':'different'})
    changed=copy.deepcopy(info);changed['HostConfig']['PortBindings']['5432/tcp'][0]['HostIp']='0.0.0.0'
    assert not demo.compatible_container(changed,local)


def test_unavailable_docker_cannot_report_successful_cleanup(local,monkeypatch):
    monkeypatch.setattr(demo,'inspect_container',lambda _: (_ for _ in ()).throw(demo.Problem('Docker unavailable')))
    state={'database':{'id':'owned','owned':True,'started':'this-start'}}
    with pytest.raises(demo.Problem,match='Cleanup needs review'):
        demo.cleanup(state)
    assert demo.read(demo.STATE/'state.json')['phase']=='cleanup-required'


def test_failed_start_cleans_only_registered_resources(local,monkeypatch):
    monkeypatch.setattr(demo,'preflight',lambda:None)
    monkeypatch.setattr(demo,'free_port',lambda _:None)
    def database(c,state):
        state['database']={'id':'reused','owned':False}
    monkeypatch.setattr(demo,'database',database)
    monkeypatch.setattr(demo,'prepare',lambda _:('private-url',{'source_id':'exact','stream_id':'exact-stream','date':'2026-05-15','knowledge_index_id':'reviewed-bm25-v1'},{}))
    launched=[]
    def launch(kind,command,cwd,env,secrets,state):
        launched.append((kind,env));state[kind]={'token':'registered'}
    monkeypatch.setattr(demo,'launch',launch)
    monkeypatch.setattr(demo,'wait_for',lambda *a,**k: (_ for _ in ()).throw(demo.Problem('not ready')))
    stopped=[]
    monkeypatch.setattr(demo,'stop_process',lambda record:stopped.append(record))
    monkeypatch.setattr(demo,'inspect_container',lambda _:pytest.fail('Reused DB cannot be stopped'))
    with pytest.raises(demo.Problem,match='not ready'):
        demo.start(local)
    assert launched[0][1]['DRIVEPULSE_CHAT_PROVIDER']=='scripted'
    assert launched[0][1]['DRIVEPULSE_SOURCE_ID']=='exact'
    assert stopped==[{'token':'registered'}]
    assert demo.read(demo.STATE/'state.json')['phase']=='stopped'


def test_repeat_start_checks_preparation_without_duplicate_processes(local,monkeypatch,capsys):
    refs={'source_id':'source','stream_id':'stream','date':'2026-05-15'}
    state={'phase':'running','fingerprint':demo.fingerprint(local),'references':refs,'backend':{},'frontend':{}}
    demo.save(demo.STATE/'state.json',state)
    checks=[]
    monkeypatch.setattr(demo,'preflight',lambda:None)
    monkeypatch.setattr(demo,'process_running',lambda _:True)
    monkeypatch.setattr(demo,'database',lambda *a:checks.append('db'))
    monkeypatch.setattr(demo,'prepare',lambda _:checks.append('import') or ('private',refs,{}))
    monkeypatch.setattr(demo,'backend_ready',lambda *a:True)
    monkeypatch.setattr(demo,'frontend_ready',lambda *a:True)
    monkeypatch.setattr(demo,'launch',lambda *a:pytest.fail('Repeated startup must reuse tracked servers'))
    demo.start(local)
    assert checks==['db','import']
    assert 'Already running' in capsys.readouterr().out


def test_success_forces_scripted_backend_and_secret_free_browser_environment(local,monkeypatch):
    monkeypatch.setenv('ANTHROPIC_API_KEY','never-forward')
    monkeypatch.setenv('DRIVEPULSE_CHAT_PROVIDER','anthropic')
    monkeypatch.setenv('NEXT_PUBLIC_DRIVEPULSE_FIXTURES','1')
    monkeypatch.setattr(demo,'preflight',lambda:None)
    monkeypatch.setattr(demo,'free_port',lambda _:None)
    monkeypatch.setattr(demo,'database',lambda c,s:None)
    refs={'source_id':'exact-source','stream_id':'exact-stream','date':'2026-05-15','knowledge_index_id':'reviewed-bm25-v1'}
    monkeypatch.setattr(demo,'prepare',lambda c:('private-database-url',refs,{}))
    # Startup is mocked: command construction must not require host frontend tools.
    monkeypatch.setattr(demo,'pnpm_command',lambda args:['test-pnpm',*args])
    captured={}
    def launch(kind,command,cwd,env,secrets,state):
        captured[kind]=env;state[kind]={'token':'owned-'+kind}
    monkeypatch.setattr(demo,'launch',launch)
    monkeypatch.setattr(demo,'wait_for',lambda *a,**kw:True)
    monkeypatch.setattr(demo,'process_running',lambda _:True)
    demo.start(local)
    assert captured['backend']['DRIVEPULSE_CHAT_PROVIDER']=='scripted'
    assert captured['backend']['DRIVEPULSE_SOURCE_ID']==refs['source_id']
    assert captured['backend']['DRIVEPULSE_KNOWLEDGE_INDEX_ID']=='reviewed-bm25-v1'
    assert captured['backend']['DRIVEPULSE_ALERT_STREAM_ID']==refs['stream_id']
    assert captured['frontend']['NEXT_PUBLIC_DRIVEPULSE_FIXTURES']=='0'
    assert captured['frontend']['NEXT_PUBLIC_DRIVEPULSE_API_URL']==f"http://127.0.0.1:{local['api_port']}"
    assert not any('KEY' in k or 'DATABASE' in k for k in captured['frontend'])
    assert 'ANTHROPIC_API_KEY' not in captured['backend']


def test_config_mismatch_and_unknown_http_listener_fail_before_database(local,monkeypatch):
    monkeypatch.setattr(demo,'preflight',lambda:None)
    monkeypatch.setattr(demo,'database',lambda *a:pytest.fail('Must fail before DB preparation'))
    demo.save(demo.STATE/'state.json',{'phase':'running','fingerprint':'old'})
    with pytest.raises(demo.Problem,match='configuration changed'):
        demo.start(local)
    (demo.STATE/'state.json').unlink()
    monkeypatch.setattr(demo,'free_port',lambda _: (_ for _ in ()).throw(demo.Problem('occupied')))
    with pytest.raises(demo.Problem,match='occupied'):
        demo.start(local)


def test_preflight_missing_dependency_and_docker_errors_are_actionable(monkeypatch,tmp_path):
    monkeypatch.setattr(demo.shutil,'which',lambda _:None)
    with pytest.raises(demo.Problem,match='missing from PATH'):
        demo.preflight()
    monkeypatch.setattr(demo.shutil,'which',lambda name:name)
    monkeypatch.setattr(demo,'run',lambda *a,**k: (_ for _ in ()).throw(demo.Problem('Docker daemon unavailable; start Docker Desktop')))
    with pytest.raises(demo.Problem,match='Docker'):
        demo.preflight()


def _windows_job_kills_descendants_without_touching_unrelated_process(tmp_path):
    spec=importlib.util.spec_from_file_location('demo_process',ROOT/'scripts/demo_process.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    import ctypes
    # Both parent and child hold a TCP listener: after Job close both ports release.
    ports=[]
    for _ in range(2):
        with socket.socket() as s:
            s.bind(('127.0.0.1',0));ports.append(s.getsockname()[1])
    code="import socket,time;s=socket.socket();s.bind(('127.0.0.1',PORT));s.listen();time.sleep(60)"
    child_code=code.replace('PORT',str(ports[1]))
    parent_code=f"import subprocess,sys;subprocess.Popen([sys.executable,'-c',{child_code!r}]);"+code.replace('PORT',str(ports[0]))
    unrelated=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)'])
    job=None
    try:
        job=module.WindowsJob([sys.executable,'-c',parent_code],str(tmp_path),demo.environment())
        def bound(port):
            try:
                with socket.create_connection(('127.0.0.1',port),timeout=.1): return True
            except OSError: return False
        demo.wait_for(lambda:all(bound(p) for p in ports),'Job descendants',10)
        job.close()
        demo.wait_for(lambda:not any(bound(p) for p in ports),'Job descendants stopped',10)
        assert unrelated.poll() is None
    finally:
        if job:job.close()
        unrelated.terminate();unrelated.wait(timeout=5)


if os.name=='nt':
    test_windows_job_kills_descendants_without_touching_unrelated_process = _windows_job_kills_descendants_without_touching_unrelated_process

    def test_windows_creation_time_rejects_reused_pid_and_stale_heartbeat(local,tmp_path):
        from demo_process import identity
        actual=identity(os.getpid())
        assert actual and actual[0]==os.getpid()
        directory=tmp_path/'backend-incarnation';directory.mkdir()
        record={'directory':str(directory),'token':'incarnation'}
        data={'token':'incarnation','state':'running','heartbeat':time.time(),'identity':actual}
        demo.save(directory/'status.json',data)
        assert demo.process_running(record)
        demo.save(directory/'status.json',{**data,'identity':[actual[0],actual[1]+1]})
        assert not demo.process_running(record)
        demo.save(directory/'status.json',{**data,'heartbeat':time.time()-60})
        assert not demo.process_running(record)

    def test_windows_preparation_timeout_kills_venv_descendants(tmp_path):
        from demo_process import capture
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0));port=listener.getsockname()[1]
        code=f"import socket,time;s=socket.socket();s.bind(('127.0.0.1',{port}));s.listen();time.sleep(60)"
        parent=f"import subprocess,sys,time;subprocess.Popen([sys.executable,'-c',{code!r}]);time.sleep(60)"
        with pytest.raises(subprocess.TimeoutExpired):
            capture([sys.executable,'-c',parent],str(tmp_path),demo.environment(),2)
        demo.free_port(port)

    def test_windows_supervisor_redacts_split_secrets_and_consumes_request(local,tmp_path):
        secret='fake-private-test-value-only'
        code=f"import sys,time;sys.stdout.write({secret[:12]!r});sys.stdout.flush();time.sleep(.2);sys.stdout.write({secret[12:]!r}+'\\n');sys.stdout.flush();time.sleep(1)"
        state={}
        try:
            demo.launch('backend',[sys.executable,'-c',code],tmp_path,demo.environment(),[secret],state)
            demo.wait_for(lambda:not demo.process_running(state['backend']),'Test supervisor completion',10)
            directory=Path(state['backend']['directory'])
            assert not (directory/'request.json').exists()
            text=(directory/'service.log').read_text(encoding='utf-8')
            assert secret not in text and '[redacted]' in text
        finally:
            if 'backend' in state:demo.stop_process(state['backend'])
