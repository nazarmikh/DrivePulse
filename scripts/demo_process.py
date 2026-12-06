"""Private detached supervisor. Never terminates a process by a saved PID.

Windows children enter a kill-on-close Job Object *before* their first instruction.
The supervisor holds the handle for its lifetime; stop requests use a per-run nonce.
No taskkill/PID lookup can hit a reused PID or escape through pnpm/venv children.
"""
import ctypes
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time


def identity(pid):
    """Read an incarnation, never terminate by PID. None means exited/unqueryable."""
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.OpenProcess.restype = w.HANDLE
    k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
    k.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    k.CloseHandle.argtypes = [w.HANDLE]
    handle = k.OpenProcess(0x1000, False, pid)
    if not handle:
        return None
    try:
        times = [w.FILETIME() for _ in range(4)]
        exit_code = w.DWORD()
        if not k.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)) or not k.GetExitCodeProcess(handle, ctypes.byref(exit_code)) or exit_code.value != 259:
            return None
        return [pid, times[0].dwHighDateTime << 32 | times[0].dwLowDateTime]
    finally:
        k.CloseHandle(handle)


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value), encoding='utf-8')
    for attempt in range(40):  # Windows refuses a replace while another process briefly has the file open
        try:
            temporary.replace(path)
            return
        except PermissionError:
            if attempt == 39:
                raise
            time.sleep(0.05)


class WindowsJob:
    def __init__(self, command, cwd, env):
        k = self.k = ctypes.WinDLL('kernel32', use_last_error=True)
        class STARTUPINFO(ctypes.Structure):
            _fields_ = [('cb', w.DWORD), ('lpReserved', w.LPWSTR), ('lpDesktop', w.LPWSTR),
                        ('lpTitle', w.LPWSTR), ('dwX', w.DWORD), ('dwY', w.DWORD),
                        ('dwXSize', w.DWORD), ('dwYSize', w.DWORD), ('dwXCountChars', w.DWORD),
                        ('dwYCountChars', w.DWORD), ('dwFillAttribute', w.DWORD), ('dwFlags', w.DWORD),
                        ('wShowWindow', w.WORD), ('cbReserved2', w.WORD), ('lpReserved2', ctypes.c_void_p),
                        ('hStdInput', w.HANDLE), ('hStdOutput', w.HANDLE), ('hStdError', w.HANDLE)]
        class PROCESSINFO(ctypes.Structure):
            _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('pid', w.DWORD), ('tid', w.DWORD)]
        class BASIC(ctypes.Structure):
            _fields_ = [('perProcess', ctypes.c_int64), ('perJob', ctypes.c_int64), ('flags', w.DWORD),
                        ('min', ctypes.c_size_t), ('max', ctypes.c_size_t), ('active', w.DWORD),
                        ('affinity', ctypes.c_size_t), ('priority', w.DWORD), ('scheduling', w.DWORD)]
        class EXTENDED(ctypes.Structure):
            _fields_ = [('basic', BASIC), ('io', ctypes.c_uint64 * 6), ('processMem', ctypes.c_size_t),
                        ('jobMem', ctypes.c_size_t), ('peakProcess', ctypes.c_size_t), ('peakJob', ctypes.c_size_t)]
        k.CreateJobObjectW.restype = w.HANDLE
        k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
        k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
        k.CloseHandle.argtypes = [w.HANDLE]
        k.TerminateProcess.argtypes = [w.HANDLE, w.UINT]
        k.ResumeThread.argtypes = [w.HANDLE]
        k.ResumeThread.restype = w.DWORD
        k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        k.GetExitCodeProcess.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
        k.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL,
                                    w.DWORD, ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(STARTUPINFO), ctypes.POINTER(PROCESSINFO)]
        self.job = k.CreateJobObjectW(None, None)
        self.process = None
        self.reader = None
        try:
            if not self.job:
                raise ctypes.WinError(ctypes.get_last_error())
            limits = EXTENDED()
            limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not k.SetInformationJobObject(self.job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
            import msvcrt
            read_fd, write_fd = os.pipe()
            self.reader = os.fdopen(read_fd, 'rb')
            os.set_inheritable(write_fd, True)
            with open(os.devnull, 'rb') as null:
                os.set_inheritable(null.fileno(), True)
                si = STARTUPINFO(cb=ctypes.sizeof(STARTUPINFO), dwFlags=0x100,
                    hStdInput=msvcrt.get_osfhandle(null.fileno()),
                    hStdOutput=msvcrt.get_osfhandle(write_fd), hStdError=msvcrt.get_osfhandle(write_fd))
                pi = PROCESSINFO()
                block = ctypes.create_unicode_buffer('\0'.join(f'{key}={value}' for key, value in sorted(env.items())) + '\0\0')
                try:
                    ok = k.CreateProcessW(command[0], ctypes.create_unicode_buffer(subprocess.list2cmdline(command)),
                        None, None, True, 0x08000404, block, cwd, ctypes.byref(si), ctypes.byref(pi))
                finally:
                    os.close(write_fd)
                if not ok:
                    raise ctypes.WinError(ctypes.get_last_error())
                self.process = pi.process
                try:
                    if not k.AssignProcessToJobObject(self.job, pi.process):
                        k.TerminateProcess(pi.process, 1)
                        raise ctypes.WinError(ctypes.get_last_error())
                    if k.ResumeThread(pi.thread) == 0xffffffff:
                        raise ctypes.WinError(ctypes.get_last_error())
                finally:
                    k.CloseHandle(pi.thread)
        except BaseException:
            self.close()
            raise

    def alive(self):
        return self.k.WaitForSingleObject(self.process, 0) == 0x102

    def exit_code(self):
        code=w.DWORD()
        if not self.k.GetExitCodeProcess(self.process,ctypes.byref(code)):
            raise ctypes.WinError(ctypes.get_last_error())
        return code.value

    def close(self):
        if self.job:
            self.k.CloseHandle(self.job)
            self.job = None
        if self.process:
            self.k.CloseHandle(self.process)
            self.process = None


def capture(command, cwd, env, timeout):
    """Bounded preparation commands need the same child-tree ownership as servers."""
    child=WindowsJob(command,cwd,env)
    output=[]
    def drain():
        while chunk:=child.reader.read1(4096):
            output.append(chunk)
    thread=threading.Thread(target=drain,daemon=True)
    thread.start()
    try:
        deadline=time.monotonic()+timeout
        while child.alive():
            if time.monotonic()>=deadline:
                raise subprocess.TimeoutExpired(command,timeout)
            time.sleep(.05)
        code=child.exit_code()
    finally:
        child.close()
        thread.join(timeout=5)
    return subprocess.CompletedProcess(command,code,b''.join(output).decode('utf-8',errors='replace'),'')


def supervise(directory):
    request = directory / 'request.json'
    data = json.loads(request.read_text(encoding='utf-8'))
    request.unlink()  # credentials are not durable process state
    status = directory / 'status.json'
    incarnation = identity(os.getpid())
    child = None
    try:
        stop = directory / 'stop.json'
        if stop.exists() and json.loads(stop.read_text(encoding='utf-8')).get('token') == data['token']:
            save(status, {'token': data['token'], 'state': 'stopped', 'heartbeat': time.time()})
            return
        child = WindowsJob(data['command'], data['cwd'], data['env'])
        def log_output():
            # Decode bounded chunks, not arbitrarily long lines; secret values cannot
            # straddle a chunk because carry retains the longest possible secret.
            secrets = sorted((v for v in data['redact'] if v), key=len, reverse=True)
            carry = ''; keep = max(map(len, secrets), default=1)
            with (directory / 'service.log').open('a', encoding='utf-8') as log:
                while True:
                    chunk = child.reader.read1(4096)
                    carry += chunk.decode('utf-8', errors='replace')
                    for value in secrets:
                        carry = carry.replace(value, '[redacted]')
                    if not chunk:
                        log.write(carry); log.flush(); return
                    cut = max(0, len(carry) - keep)
                    log.write(carry[:cut]); log.flush(); carry = carry[cut:]
        thread = threading.Thread(target=log_output, daemon=True)
        thread.start()
        while child.alive():
            stop = directory / 'stop.json'
            if stop.exists() and json.loads(stop.read_text(encoding='utf-8')).get('token') == data['token']:
                break
            save(status, {'token': data['token'], 'state': 'running', 'heartbeat': time.time(), 'identity': incarnation})
            time.sleep(.25)
        child.close()
        thread.join(timeout=3)
        save(status, {'token': data['token'], 'state': 'stopped', 'heartbeat': time.time()})
    except BaseException:
        if child:
            child.close()
        # Never log an exception carrying environment, command or database secrets.
        save(status, {'token': data['token'], 'state': 'failed', 'heartbeat': time.time()})


if __name__ == '__main__':
    supervise(Path(sys.argv[1]).resolve())
