# -*- coding: utf-8 -*-
"""批量额度授权：B 路线（邮箱+密码自动登录）与 C 路线（备用手动逐账号授权）。

设计边界：
- 只支持邮箱+密码账号；不支持 Google 登录；
- 密码只存在于本次批量任务的内存参数中，不写入状态、磁盘、日志或事件；
- B 路线每个账号使用独立临时浏览器配置，串行执行；遇到需要人工介入的情况
  （验证码、二次验证、Google 登录、账号不一致等）立即暂停整批；
- C 路线不接收密码，逐个用系统浏览器打开官方授权页，由用户人工登录并同意；
- 与单账号授权/刷新共用同一把额度操作锁，同一时刻只有一个额度操作。
"""

from __future__ import annotations

import copy
import re
import secrets
import threading

MAX_TARGETS = 100
EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_\x60{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
_TERMINAL = {"done", "failed", "needs_user", "skipped", "stopped"}
_PASSWORD_SEPARATORS = ("\t", ",", "，", "|", "----")


def _clean_email(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("邮箱格式不对。")
    email = value.strip().casefold()
    if len(email) > 254 or not EMAIL_RE.fullmatch(email):
        raise ValueError("邮箱格式不对。")
    return email


def _split_credentials_line(line: str) -> tuple[str, str]:
    """把一行拆成邮箱与密码；错误信息绝不回显该行内容（可能包含密码）。"""
    for sep in _PASSWORD_SEPARATORS:
        if sep in line:
            left, right = line.split(sep, 1)
            return left, right.lstrip(" ")
    # 退回到空白分隔：第一个空白前的部分当邮箱，其余（含空格）当密码
    parts = line.split(None, 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    raise ValueError("格式不对")


def pending_account_emails(rows) -> list[dict]:
    """Only locally known identity/status metadata; never read passwords or grants."""
    states = {}
    rank = {"unread": 1, "unauthorized": 2, "reauthorize": 3, "authorized": 4}
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            email = _clean_email(row.get("email"))
        except ValueError:
            continue
        q = row.get("quota") or {}
        if not isinstance(q, dict) or q.get("busy"):
            continue
        owner = str(q.get("account_email") or q.get("account") or q.get("email") or "").strip().casefold()
        matching = q.get("official_ok") is True and owner == email
        state = None
        if matching and q.get("auth_required") is not True:
            state = "authorized"
        elif q.get("auth_required") is True and (not owner or owner == email):
            state = "reauthorize" if matching else "unauthorized"
        elif not matching and not q.get("official_ok") and (not owner or owner == email) and q.get("reason", "") in ("", "尚未读取官方额度。"):
            # A missing observation is not proof of revoked/invalid credentials.
            state = "unread"
        if state and rank[state] > rank.get(states.get(email), 0):
            states[email] = state
    return [{"email": email, "state": state} for email, state in states.items() if state != "authorized"]


def parse_password_rows(rows) -> list[dict]:
    """Structured input preserves the password exactly, never echo it in errors."""
    if not isinstance(rows, list) or not rows or len(rows) > MAX_TARGETS:
        raise ValueError(f"请选择 1 至 {MAX_TARGETS} 个账号。")
    result, seen = [], set()
    for i, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            raise ValueError(f"第 {i} 行格式不对。")
        try:
            email = _clean_email(row.get("email"))
        except ValueError:
            raise ValueError(f"第 {i} 行邮箱格式不对。") from None
        password = row.get("password")
        if not isinstance(password, str) or not password or len(password) > 256:
            raise ValueError(f"第 {i} 行密码为空或过长。")
        if email in seen:
            raise ValueError(f"第 {i} 行邮箱重复。")
        seen.add(email)
        result.append({"email": email, "password": password})
    return result


def parse_credentials(text) -> list[dict]:
    """解析“每行：邮箱,密码”的多行文本，返回 [{email, password}]（仅内存使用）。"""
    if not isinstance(text, str):
        raise ValueError("请粘贴账号和密码列表。")
    rows: list[dict] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip().lstrip("\ufeff")
        if not line or line.startswith("#"):
            continue
        try:
            left, password = _split_credentials_line(line)
            email = _clean_email(left)
        except ValueError:
            raise ValueError(f"第 {lineno} 行格式不对：每行应为 邮箱,密码（支持逗号、制表符、竖线或空格分隔）。") from None
        if not password:
            raise ValueError(f"第 {lineno} 行的密码为空。")
        if len(password) > 256:
            raise ValueError(f"第 {lineno} 行的密码过长。")
        if email in seen:
            continue
        seen.add(email)
        rows.append({"email": email, "password": password})
        if len(rows) > MAX_TARGETS:
            raise ValueError(f"单次最多处理 {MAX_TARGETS} 个账号。")
    if not rows:
        raise ValueError("没有识别到账号；每行一个账号，格式为 邮箱,密码。")
    return rows


def parse_emails(text) -> list[str]:
    """解析“每行一个邮箱”的多行文本（也接受逗号/分号/空白分隔）。"""
    if not isinstance(text, str):
        raise ValueError("请粘贴 RDC 邮箱列表。")
    rows: list[str] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.strip().lstrip("\ufeff")
        if not line or line.startswith("#"):
            continue
        for token in re.split(r"[\s,，;；]+", line):
            if not token:
                continue
            try:
                email = _clean_email(token)
            except ValueError:
                raise ValueError(f"第 {lineno} 行包含无效邮箱，请检查。") from None
            if email in seen:
                continue
            seen.add(email)
            rows.append(email)
            if len(rows) > MAX_TARGETS:
                raise ValueError(f"单次最多处理 {MAX_TARGETS} 个账号。")
    if not rows:
        raise ValueError("没有识别到邮箱；每行填写一个 RDC 账号邮箱。")
    return rows


def quota_fresh(snapshot: dict, email: str) -> bool:
    """已有匹配该邮箱且未过期的官方额度结果。"""
    if not isinstance(snapshot, dict):
        return False
    return (snapshot.get("official_ok") is True and not snapshot.get("stale")
            and not snapshot.get("auth_required") and not snapshot.get("busy")
            and str(snapshot.get("account_email") or snapshot.get("account") or "").casefold() == email.casefold())


def devices_fresh(snapshot: dict) -> bool:
    return (isinstance(snapshot, dict) and isinstance(snapshot.get("device_inventory"), dict)
            and not snapshot.get("device_inventory_stale")
            and bool(snapshot.get("device_status_fetched_at")))


def _default_driver_factory(browser, on_state=None, cancel_event=None):
    from rdc_password_login import PasswordLoginDriver
    return PasswordLoginDriver(browser=browser or "auto", on_state=on_state, cancel_event=cancel_event)


class BatchAuthorizationRunner:
    """串行批量授权队列；状态可按 operation_id 在任意时刻读回。"""

    def __init__(self, quota, register, shared_lock, finished=None, quitting=None,
                 notify=None, driver_factory=None):
        self.quota = quota
        self.register = register
        self.shared_lock = shared_lock
        self.finished = finished or (lambda: None)
        self.quitting = quitting or (lambda: False)
        self.notify = notify
        self._driver_factory = driver_factory or _default_driver_factory
        self._lock = threading.Lock()
        self._state: dict = {}
        self._stop = threading.Event()
        self._cancel = lambda: self._stop.is_set() or bool(self.quitting())

    # ------------------------------------------------------------ 对外接口

    def start(self, mode: str, text: str, browser: str = "auto", confirmed: bool = False) -> dict:
        if confirmed is not True:
            return {"ok": False, "error": "请确认本批 RDC 账号授权。"}
        if mode not in ("password", "assisted"):
            return {"ok": False, "error": "未知的批量授权方式。"}
        try:
            if mode == "password":
                items = parse_password_rows(text) if isinstance(text, list) else parse_credentials(text)
            else:
                items = parse_emails(text)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        browser = browser if isinstance(browser, str) and browser else "auto"
        if mode == "password":
            from rdc_browser_cdp import BrowserError, resolve_browser
            try:
                resolve_browser(browser)
            except BrowserError as exc:
                return {"ok": False, "error": str(exc)}
        elif browser == "auto":
            # C 路线使用系统浏览器或已安装的普通浏览器，不接受 auto。
            browser = "default"
        if not self.shared_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有额度刷新或授权正在进行，请稍候。"}
        with self._lock:
            if self._state.get("running"):
                self.shared_lock.release()
                return {"ok": False, "error": "批量授权正在进行。"}
            self._stop.clear()
            operation_id = secrets.token_hex(16)
            self._state = {
                "operation_id": operation_id, "mode": mode, "browser": browser,
                "running": True, "stopping": False, "paused": False, "finished": False,
                "error": "",
                "rows": [{"email": (item["email"] if mode == "password" else item),
                          "state": "waiting", "detail": ""} for item in items],
            }
            state = self._snapshot_locked()
        try:
            thread = threading.Thread(
                target=self._work, args=(operation_id, mode, items, browser),
                daemon=True, name="rdc-batch-auth",
            )
            thread.start()
        except RuntimeError:
            with self._lock:
                self._state["running"] = False
                self._state["finished"] = True
                self._state["error"] = "未能开始批量授权。"
            self.shared_lock.release()
            return {"ok": False, "error": "未能开始批量授权。"}
        self._push(state)
        return {"ok": True, "pending": True, "operation_id": operation_id, "total": len(items)}

    def stop(self) -> dict:
        self._stop.set()
        with self._lock:
            if self._state.get("running"):
                self._state["stopping"] = True
        return {"ok": True}

    def status(self, operation_id: str | None = None) -> dict:
        with self._lock:
            if not self._state or (operation_id is not None and self._state.get("operation_id") != operation_id):
                return {"ok": False, "error": "本次批量授权记录已结束，请刷新列表。", "missing": True}
            return self._snapshot_locked()

    # ------------------------------------------------------------ 内部状态

    def _snapshot_locked(self) -> dict:
        rows = [dict(r) for r in self._state.get("rows", [])]
        total = len(rows)
        done = sum(1 for r in rows if r["state"] in _TERMINAL)
        ok = sum(1 for r in rows if r["state"] == "done")
        failed = sum(1 for r in rows if r["state"] in ("failed", "needs_user"))
        skipped = sum(1 for r in rows if r["state"] == "skipped")
        stopped = sum(1 for r in rows if r["state"] == "stopped")
        return {
            "ok": True, "operation_id": self._state.get("operation_id", ""),
            "mode": self._state.get("mode", ""), "browser": self._state.get("browser", ""),
            "running": bool(self._state.get("running")), "stopping": bool(self._state.get("stopping")),
            "paused": bool(self._state.get("paused")), "finished": bool(self._state.get("finished")),
            "error": self._state.get("error", ""),
            "total": total, "done": done, "ok_count": ok, "failed": failed,
            "skipped": skipped, "stopped": stopped, "rows": rows,
        }

    def _push(self, snapshot: dict | None = None) -> None:
        if self.notify is None:
            return
        try:
            self.notify(snapshot if snapshot is not None else self.status())
        except Exception:
            pass

    def _row(self, index: int, state: str, detail: str = "") -> None:
        with self._lock:
            rows = self._state.get("rows") or []
            if index >= len(rows):
                return
            row = rows[index]
            if row.get("state") in _TERMINAL:
                return
            row["state"] = state
            row["detail"] = detail
            snapshot = self._snapshot_locked()
        self._push(snapshot)

    def _pause(self, index: int, state: str, detail: str, error: str = "") -> None:
        with self._lock:
            rows = self._state.get("rows") or []
            if index < len(rows):
                rows[index].update(state=state, detail=detail)
            self._state["paused"] = True
            if error:
                self._state["error"] = error
            snapshot = self._snapshot_locked()
        self._push(snapshot)

    # ------------------------------------------------------------ 工作线程

    def _work(self, operation_id: str, mode: str, items, browser: str) -> None:
        try:
            for index, item in enumerate(items):
                if self._stop.is_set() or self.quitting():
                    self._row(index, "stopped", "已停止。")
                    break
                if mode == "password":
                    keep_going = self._authorize_password(index, item, browser)
                else:
                    keep_going = self._authorize_assisted(index, item, browser)
                if not keep_going:
                    break
        except Exception:
            with self._lock:
                self._state["error"] = "批量授权遇到意外错误，已停止。"
                self._state["paused"] = True
        finally:
            with self._lock:
                self._state["running"] = False
                self._state["stopping"] = False
                self._state["finished"] = True
                if self._state.get("paused"):
                    # 暂停后尚未轮到的账号明确标为未执行，避免误显示为仍在等待。
                    for row in self._state.get("rows", []):
                        if row.get("state") == "waiting":
                            row["detail"] = "已暂停，未执行。"
                elif self._stop.is_set() or self.quitting():
                    for row in self._state.get("rows", []):
                        if row.get("state") == "waiting":
                            row["state"] = "stopped"
                            row["detail"] = "已停止，未执行。"
                snapshot = self._snapshot_locked()
            self.shared_lock.release()
            self._push(snapshot)
            try:
                self.finished()
            except Exception:
                pass

    def _verified_handler(self, index: int):
        def verified(email: str):
            try:
                saved = self.register(email)
                if isinstance(saved, dict) and saved.get("ok") is False:
                    self._row(index, "failed", "授权已核实，但登记账号失败，请稍后重试。")
                    return
            except Exception:
                self._row(index, "failed", "授权已核实，但登记账号失败，请稍后重试。")
                return
            self._row(index, "syncing", "账号与额度已核实，正在后台读取设备…")
        return verified

    def _progress_handler(self, index: int):
        def progress(phase: str):
            if phase == "browser":
                self._row(index, "verifying", "浏览器已返回，正在核对 RDC 账号…")
            elif phase == "verifying":
                self._row(index, "verifying", "正在核对 RDC 账号与额度…")
            elif phase == "devices":
                self._row(index, "syncing", "账号已核对，正在读取设备信息…")
        return progress

    def _authorize_password(self, index: int, item: dict, browser: str) -> bool:
        """B 路线：独立浏览器自动登录。返回是否继续处理下一个账号。"""
        email, password = item["email"], item["password"]
        self._row(index, "running", "正在打开官方授权页并自动登录…")
        driver = self._driver_factory(browser=browser, cancel_event=self._stop)

        def opener(url: str):
            return driver.open_and_authorize(url, email, password)

        result = self.quota.authorize_new(
            browser="default", expected_email=email, open_url=opener,
            progress=self._progress_handler(index),
            on_verified=self._verified_handler(index),
        )
        return self._handle_result(index, email, result, mode="password")

    def _authorize_assisted(self, index: int, email: str, browser: str) -> bool:
        """C 路线（备用）：系统浏览器人工登录并同意，逐个进行。"""
        snapshot = self.quota.snapshot(email)
        if quota_fresh(snapshot, email):
            self._row(index, "skipped", "已授权读取额度，跳过。")
            return True
        self._row(index, "running", "请在打开的浏览器中登录该账号并点击 Allow…")
        result = self.quota.authorize_new(
            browser=browser or "default", expected_email=email,
            progress=self._progress_handler(index),
            on_verified=self._verified_handler(index),
            cancel=self._cancel,
        )
        return self._handle_result(index, email, result, mode="assisted")

    def _handle_result(self, index: int, email: str, result, mode: str) -> bool:
        result = result if isinstance(result, dict) else {"ok": False, "error": "授权未完成。"}
        if result.get("ok") and str(result.get("email") or email).casefold() == email.casefold():
            # 确保账号已登记（on_verified 通常已登记）；登记失败也不能当作已完成。
            try:
                saved = self.register(email)
            except Exception:
                saved = {"ok": False}
            if isinstance(saved, dict) and saved.get("ok") is False:
                self._row(index, "failed", "授权已核实，但登记账号失败，请稍后重试。")
                return True
            snapshot = self.quota.snapshot(email)
            detail = "已授权并同步额度与设备。" if devices_fresh(snapshot) else "已授权并同步额度；设备信息待刷新。"
            self._row(index, "done", detail)
            return True

        code = str(result.get("code") or "")
        message = str(result.get("error") or "授权未完成。")[:200]

        if self._stop.is_set() or self.quitting() or code == "cancelled":
            self._row(index, "stopped", "已停止。")
            return False
        if code == "bad_password" or "账号或密码不正确" in message:
            # 单个账号的密码错误不影响其余账号
            self._row(index, "failed", "账号或密码不正确，未授权。")
            return True
        if code == "unsupported_google" or "Google 登录" in message:
            self._pause(index, "needs_user", "该账号只提供 Google 登录，当前不支持；已暂停后续账号。",
                        "遇到不支持的登录方式，已暂停。")
            return False
        if code in ("needs_user", "rate_limited") or "需要验证" in message or "需要人工" in message:
            self._pause(index, "needs_user", "需要人工处理（验证码、二次验证或账号确认）；已暂停后续账号。",
                        "需要人工介入，批量授权已暂停。")
            return False
        if code == "wrong_identity" or "另一个账号" in message:
            self._pause(index, "failed", "登录的账号与目标邮箱不一致，已停止整批。",
                        "账号身份不一致，请检查账号密码与邮箱是否对应。")
            return False
        if code in ("browser_error", "invalid_url", "bad_input"):
            self._pause(index, "failed", "自动登录浏览器未能完成操作，已暂停。",
                        "浏览器自动化失败，请检查 Chrome/Edge 后重试。")
            return False
        if code in ("session_invalid", "timeout"):
            self._pause(index, "failed", message or "授权超时，已暂停。", message or "授权未完成。")
            return False
        # C 路线人工等待超时或其他错误
        detail = "需要人工完成授权，已暂停后续账号。" if mode == "assisted" else (message or "授权未完成。")
        self._pause(index, "failed", detail, "未完成授权，请查看失败原因。")
        return False
