"""Thread-safe readback for one explicit quota operation; no tokens or raw OAuth payloads."""
import secrets
import threading


def devices_fresh(result):
    return (isinstance(result.get("device_inventory"), dict)
            and not result.get("device_inventory_stale")
            and bool(result.get("device_status_fetched_at")))


class QuotaOperation:
    PHASES = {"starting", "browser", "verifying", "devices"}

    def __init__(self):
        self._lock = threading.Lock()
        self._state = {}

    def begin(self, kind, email=""):
        with self._lock:
            operation_id = secrets.token_hex(16)
            self._state = {"operation_id": operation_id, "kind": kind,
                           "email": email, "phase": "starting", "running": True}
            return operation_id

    def phase(self, operation_id, phase):
        with self._lock:
            if (self._state.get("operation_id") == operation_id and
                    self._state.get("running") and phase in self.PHASES):
                self._state["phase"] = phase

    def verified(self, operation_id, email):
        with self._lock:
            if self._state.get("operation_id") == operation_id and self._state.get("running"):
                self._state.update(verified=True, ok=True, phase="devices",
                                   email=email, devices_fresh=False)

    def finish(self, operation_id, ok, email="", error="", devices_fresh=None):
        with self._lock:
            if self._state.get("operation_id") != operation_id:
                return
            self._state.update(running=False, phase="done" if ok else "failed",
                               email=email or self._state.get("email", ""),
                               ok=bool(ok), verified=bool(ok), error=str(error or "")[:500],
                               devices_fresh=devices_fresh)

    def status(self, operation_id):
        with self._lock:
            if self._state.get("operation_id") != operation_id:
                return {"ok": False, "error": "本次授权记录已结束，请刷新账号列表。", "missing": True}
            return dict(self._state)


class BatchRefreshOperation:
    """Keep the latest progress readable even if an event is lost."""
    def __init__(self):
        self._lock = threading.Lock()
        self._state = {}

    def begin(self, total):
        with self._lock:
            operation_id = secrets.token_hex(16)
            self._state = dict(operation_id=operation_id, total=total,
                               done=0, ok=0, skipped=0, failed=0, device_pending=0, finished=False)
            return operation_id

    def update(self, operation_id, progress):
        with self._lock:
            if operation_id == self._state.get("operation_id"):
                self._state.update({k: progress[k] for k in ("total", "done", "ok", "skipped", "failed", "finished")})
                self._state["device_pending"] = int(progress.get("device_pending", 0))

    def status(self, operation_id):
        with self._lock:
            if self._state.get("operation_id") != operation_id:
                return {"missing": True, "error": "刷新记录已结束，请重新刷新。"}
            return dict(self._state)
