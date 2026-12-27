"""Admission control shared by export workers in one Windows user session."""
from contextlib import contextmanager
import ctypes
import os
import time


def commit_mib():
    if os.name!='nt':
        import psutil
        return psutil.virtual_memory().available//2**20
    # MEMORYSTATUSEX. ullAvailPageFile includes process/system commit limits.
    class Memory(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('load',ctypes.c_uint32)]+[
            (k,ctypes.c_uint64) for k in ('phys','free','limit','available','virtual','va','extended')]
    status=Memory()
    status.size=ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    return status.available//2**20


def wait_memory(height,progress,cancel,timeout=120):
    # Existing GL composition works in multiples of 1080p. Leave headroom for
    # FFmpeg initialization, cover textures and buffered frames.
    required={1080:2100,1440:2700,2160:3900}[height]
    deadline=time.monotonic()+timeout
    while True:
        cancel()
        available=commit_mib()
        if available>=required:return available
        msg=f'等待系统内存 · 可提交 {available} MiB，建议至少 {required} MiB'
        if time.monotonic()>=deadline:
            raise MemoryError(msg+'，释放资源后可从队列重试')
        progress(0,msg)
        time.sleep(.5)


@contextmanager
def render_slot(progress,cancel):
    if os.name!='nt':
        yield
        return
    from ctypes import wintypes as wt
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    create=kernel.CreateMutexW
    create.argtypes=[ctypes.c_void_p,wt.BOOL,wt.LPCWSTR]
    create.restype=wt.HANDLE
    wait=kernel.WaitForSingleObject
    wait.argtypes=[wt.HANDLE,wt.DWORD]
    wait.restype=wt.DWORD
    kernel.ReleaseMutex.argtypes=[wt.HANDLE]
    kernel.CloseHandle.argtypes=[wt.HANDLE]
    handle=create(None,False,r'Local\SUI.SongStudio.Render.v1')
    if not handle:raise ctypes.WinError(ctypes.get_last_error())
    acquired=False
    try:
        while True:
            cancel()
            status=wait(handle,300)
            if status in (0,128): # including an abandoned mutex after a crash
                acquired=True
                break
            if status!=258:raise ctypes.WinError(ctypes.get_last_error())
            progress(0,'另一窗口正在导出，等待渲染资源')
        yield
    finally:
        if acquired:kernel.ReleaseMutex(handle)
        kernel.CloseHandle(handle)
