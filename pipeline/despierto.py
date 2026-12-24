"""Que el equipo no se duerma durante un render largo. En Mac lo hace `caffeinate`; en Windows, la API."""
import contextlib
import os
import shutil
import subprocess
import sys

ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001


@contextlib.contextmanager
def despierto():
    kernel = cafe = None
    if os.name != "nt" and sys.platform == "darwin" and shutil.which("caffeinate"):
        try:   # -w: si este proceso muere, caffeinate se va con él
            cafe = subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])
        except OSError:
            cafe = None
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield
    finally:
        if kernel:
            kernel.SetThreadExecutionState(ES_CONTINUOUS)
        if cafe:
            cafe.terminate()
            cafe.wait()
