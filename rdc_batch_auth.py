"""Sequential, explicitly consented quota/device authorization; no passwords or automatic account switching."""
from __future__ import annotations

import copy
import re
import threading

MAX_TARGETS = 50
# Accept simple mailbox addresses only, never passwords or CSV credentials.
EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


def batch_emails(values):
    if not isinstance(values, list) or not values or len(values) > MAX_TARGETS:
        raise ValueError(f"请选择 1–{MAX_TARGETS} 个 RDC 邮箱。")
    result = []
    for value in values:
        if not isinstance(value, str):
            raise ValueError("只可输入 RDC 邮箱，不要输入密码。")
        email = value.strip().casefold()
        if len(email) > 254 or not EMAIL.fullmatch(email):
            raise ValueError("列表每项必须是单个 RDC 邮箱，不要输入密码。")
        if email not in result:
            result.append(email)
    return result


def fresh_for(result, email):
    return (result.get("official_ok") is True and not result.get("stale")
            and not result.get("busy") and not result.get("demo")
            and str(result.get("account_email") or result.get("account") or "").casefold() == email)


def devices_fresh(result):
    return (isinstance(result.get("device_inventory"), dict)
            and not result.get("device_inventory_stale")
            and bool(result.get("device_status_fetched_at")))


class BatchQuotaAuthorization:
    """One worker; serialized using the same lock as existing quota operations.

    Every new or expired grant is granted by the user on the official site. A
    mismatch or cancellation pauses all later work; only verified identities
    may be registered. The queue and unverified targets stay in memory.
    """
    def __init__(self, quota, register, shared_lock, finished=None, quitting=None):
        self.quota, self.register, self.shared_lock = quota, register, shared_lock
        self.finished = finished or (lambda: None)
        self.quitting = quitting or (lambda: False)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._state = {"running": False, "stopping": False, "rows": []}

    def status(self):
        with self._lock:
            return copy.deepcopy(self._state)

    def start(self, values, browser="default", confirmed=False):
        if confirmed is not True:
            return {"ok": False, "error": "请确认本批 RDC 账号授权。"}
        try:
            targets = batch_emails(values)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        if not self.shared_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有额度刷新或授权正在进行，请稍候。"}
        with self._lock:
            if self._state["running"]:
                self.shared_lock.release()
                return {"ok": False, "error": "批量授权正在进行。"}
            self._stop.clear()
            self._state = {"running": True, "stopping": False,
                           "rows": [{"email": e, "state": "waiting"} for e in targets]}
        try:
            threading.Thread(target=self._work, args=(targets, browser), daemon=True,
                             name="rdc-batch-authorization").start()
        except Exception:
            with self._lock:
                self._state["running"] = False
            self.shared_lock.release()
            return {"ok": False, "error": "未能开始批量授权。"}
        return {"ok": True, "pending": True, "total": len(targets)}

    def stop(self):
        with self._lock:
            if self._state["running"]:
                self._state["stopping"] = True
                self._stop.set()
        return {"ok": True}

    def _row(self, i, state, detail=""):
        with self._lock:
            self._state["rows"][i].update(state=state, detail=detail)

    def _work(self, targets, browser):
        try:
            for i, email in enumerate(targets):
                if self._stop.is_set() or self.quitting():
                    break
                self._row(i, "refreshing")
                try:
                    registered = {}
                    def verified(target):
                        nonlocal registered
                        registered = self.register(target)
                        if registered.get("ok"):
                            self._row(i, "syncing", "账号与额度已核实，正在后台读取设备。")
                    # Read a previously granted identity in the background only;
                    # the existing MCP query may not open a browser in this mode.
                    result = self.quota.refresh(email, interactive=False)
                    if not fresh_for(result, email):
                        if not result.get("auth_required") or result.get("busy"):
                            self._row(i, "failed", "额度查询失败，请稍后重试。")
                            break
                        if self._stop.is_set() or self.quitting():
                            self._row(i, "waiting")
                            break
                        self._row(i, "authorizing")
                        # New interactive grant only after explicit batch consent.
                        grant = self.quota.authorize_new(browser, expected_email=email,
                            progress=lambda phase: self._row(i, {"browser": "authorizing", "verifying": "verifying", "devices": "syncing" if registered.get("ok") else "refreshing"}.get(phase, "authorizing")),
                            on_verified=verified)
                        if not grant.get("ok") or grant.get("email", "").casefold() != email:
                            self._row(i, "failed", grant.get("error") or "官方账号未核对，授权未保存。")
                            break
                        result = self.quota.snapshot(email)
                    if not fresh_for(result, email):
                        self._row(i, "failed", "未核实目标账号的新额度。")
                        break
                    saved = registered if registered.get("ok") else self.register(email)
                    if not saved.get("ok"):
                        self._row(i, "failed", "授权已核实，但未能登记账号，请重试。")
                        break
                    if devices_fresh(result):
                        self._row(i, "done", "已同步额度与设备。")
                    else:
                        self._row(i, "partial", "额度已同步，设备待刷新。")
                except Exception:
                    self._row(i, "failed", "查询或授权未完成，请重试。")
                    break
        finally:
            with self._lock:
                self._state["running"] = False
                self._state["stopping"] = False
            self.shared_lock.release()
            try:
                self.finished()
            except Exception:
                pass
