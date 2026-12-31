"""Single panel instance per data directory. Never terminate another process."""
import os
from pathlib import Path


class InstanceLock:
    def __init__(self, root: Path):
        self.root=root
        self.show_request=root/"show.request"
        self.handle=None

    def acquire(self):
        self.root.mkdir(parents=True,exist_ok=True)
        h=(self.root/"panel.lock").open("a+b")
        h.seek(0)
        if not h.read(1):
            h.write(b"0")
            h.flush()
        h.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(h.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(h,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            h.close()
            return False
        self.handle=h
        return True

    def request_show(self):
        self.show_request.touch()

    def poll_show(self):
        if self.show_request.exists():
            self.show_request.unlink(missing_ok=True)
            return True
        return False

    def release(self):
        if self.handle:
            self.handle.close()
            self.handle=None
