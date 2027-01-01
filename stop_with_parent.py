"""Ends a page reader when the app that started it is gone, so it does not keep the processor busy for nothing."""

import os
import threading
import time

PARENT = "READER_PARENT"  # the environment variable with the app's process id


def watch() -> None:
    parent = os.environ.get(PARENT)
    if parent:
        threading.Thread(target=_wait, args=(int(parent),), daemon=True).start()


def _wait(parent: int) -> None:
    if os.name == "nt":
        import ctypes

        # The Python of a virtual environment starts through a launcher, so os.getppid() is not the app.
        kernel = ctypes.WinDLL("kernel32")
        kernel.OpenProcess.restype = ctypes.c_void_p
        app = kernel.OpenProcess(0x00100000, False, parent)  # SYNCHRONIZE: only to wait for its end
        if app:
            kernel.WaitForSingleObject(ctypes.c_void_p(app), 0xFFFFFFFF)
    else:
        while os.getppid() == parent:
            time.sleep(1)
    os._exit(1)
