# -*- coding: utf-8 -*-
"""RDC Tools 核心逻辑：跨平台凭据管理、设备授权、运行控制与额度读取。"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import platform
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import tempfile
import uuid
import time
import urllib.error
import urllib.parse
import urllib.request
from rdc_runtime import ManagedRuntime, DEFAULT_AGENT_VERSION
from rdc_runtime_status import ConnectionState, official_device_state
from rdc_startup import StartupNetworkGate
from rdc_quota import QuotaManager
from rdc_connections import normalize_email
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------- 常量与路径

MCP_ORIGIN = "https://mcp.desktopcommander.app"
AUTH_ORIGIN = "https://auth.desktopcommander.app"
SUPABASE_ORIGIN = "https://olvbkozcufcbptfogatw.supabase.co"
CLIENT_ID = "mcp-device"
SCOPE = "mcp:tools"

CLIENT_UA = "RDC-Tools/2.0"

DEVICE_DIR = Path.home() / ".desktop-commander-device"
DEVICE_JSON = DEVICE_DIR / "device.json"
MQTT_DIR = DEVICE_DIR / ".mqtt"
SUPPRESS_LOCK = DEVICE_DIR / ".rdc-suppress.lock"

WEEKDAY_NAMES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def is_windows() -> bool:
    return sys.platform == "win32"


def is_macos() -> bool:
    return sys.platform == "darwin"


def default_data_dir() -> Path:
    if os.environ.get("RDC_TOOLS_DATA_DIR"):
        return Path(os.environ["RDC_TOOLS_DATA_DIR"])
    if is_windows():
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local"))) / "RDC Tools"
    if is_macos():
        return Path.home() / "Library" / "Application Support" / "RDC Tools"
    return Path.home() / ".rdc-tools"


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name+".", suffix=".tmp", dir=path.parent)
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def parse_jwt(token: str) -> dict[str, Any]:
    """只解 JWT 中间段的非敏感字段，不校验签名，不输出令牌内容。"""
    try:
        parts = token.split(".")
        if len(parts) < 2:
            return {}
        raw = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(raw).decode("utf-8"))
        return {
            "email": payload.get("email") or "",
            "user_id": payload.get("sub") or "",
            "exp": payload.get("exp"),
            "iat": payload.get("iat"),
        }
    except Exception:
        return {}


def token_state(exp: Any) -> tuple[str, str]:
    if not isinstance(exp, (int, float)):
        return ("unknown", "无法解析有效期")
    left = exp - time.time()
    if left <= 0:
        dt = datetime.fromtimestamp(exp).strftime("%Y-%m-%d")
        return ("expired", f"已于 {dt} 过期")
    if left < 7 * 86400:
        dt = datetime.fromtimestamp(exp).strftime("%Y-%m-%d")
        return ("expiring", f"{dt} 到期，即将续期")
    dt = datetime.fromtimestamp(exp).strftime("%Y-%m-%d")
    return ("valid", f"{dt} 到期")


def safe_device_name(device_id: str = "") -> str:
    """按官方写法返回 device_name：os.hostname()，与 /device/start 上报的 device_name 一致。"""
    return socket.gethostname()


# ---------------------------------------------------------------- 核心类


def _serialized(method):
    import functools
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        if not self._operation_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有操作正在进行，请稍候"}
        try:
            return method(self, *args, **kwargs)
        finally:
            self._operation_lock.release()
    return wrapper


class RDCore:
    def __init__(self, data_dir: Path | None = None, start_background: bool = True):
        self.data_dir: Path = Path(data_dir) if data_dir else default_data_dir()
        for sub in ("profiles", "backups", "webview-data"):
            (self.data_dir / sub).mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"
        self.config = read_json(self.config_path, {})
        if not isinstance(self.config, dict):
            self.config = {}
        self.config.setdefault("proxy", "")
        self.config.setdefault("desired_running", False)
        self.config.setdefault("agent_version", DEFAULT_AGENT_VERSION)
        if self.config["agent_version"] == "latest":
            self.config["agent_version"] = DEFAULT_AGENT_VERSION
        self.config.setdefault("autostart_agent", False)
        self.config.setdefault("startup_minimized", True)
        self.config.setdefault("startup_wait_network", False)
        self.config.setdefault("theme", "system")
        self.config.setdefault("quota_warning_threshold", 20)
        self.config.setdefault("data_dir", str(self.data_dir))
        self.config.setdefault("import_legacy_done", False)
        self.save_config()

        self.accounts_path = self.data_dir / "accounts.json"
        self.devices_path = self.data_dir / "devices.json"
        self.accounts: dict[str, dict] = read_json(self.accounts_path, {}) or {}
        self.devices: dict[str, dict] = read_json(self.devices_path, {}) or {}
        canonical = read_json(self.data_dir / "relations.json", {}) or {}
        if "accounts" in canonical and "devices" in canonical:
            self.accounts, self.devices = canonical["accounts"], canonical["devices"]

        # 把旧版自造设备名「本机-xxxxxxxx」迁移为官方 device_name（主机名）
        official_name = safe_device_name()
        if any(str(v.get("name", "")).startswith("本机-") for v in self.devices.values()):
            for rec in self.devices.values():
                if str(rec.get("name", "")).startswith("本机-"):
                    rec["name"] = official_name
            self._save_indices()

        # 内存中的授权会话：auth_id -> 授权上下文（不含隐私日志）
        self._auth_sessions: dict[str, dict] = {}
        # 额度缓存：email -> {"at": ts, "data": {...}}
        self.quota = QuotaManager(proxy=self.config.get("proxy"), cache_path=self.data_dir / "quota-cache.json")
        self._lock = threading.RLock()
        self._operation_lock = threading.RLock()
        self.runtime = ManagedRuntime(self.data_dir)
        self._next_watchdog = 0.0
        self._watchdog_failures = 0
        self._network_gate = StartupNetworkGate()
        self._healthy_since = None
        self._connection_state = ConnectionState()
        self._status_model_lock = threading.RLock()
        self._status_refresh_target = None
        self._status_refresh_after = 0.0

        if not self.config.get("import_legacy_done"):
            self.import_legacy()
            self.config["import_legacy_done"] = True
            self.save_config()

        # 界面线程不做耗时网络探测，统一由后台线程刷新缓存
        self._status_cache: dict = {
            "running": False, "pids": [], "ready": False,
            "device_id": "", "email": "", "proxy_ok": False,
            "proxy": self.config.get("proxy", ""), "platform": platform.system(),
            "data_dir": str(self.data_dir),
        }

        self._proxy_ok = False
        self._online_ids: set[str] = set()

        def _init_status():
            self._online_ids = self._compute_online_ids()
            self._status_cache = self.runtime_status_live()

        if start_background:
            threading.Thread(target=self._status_loop, daemon=True, name="rdc-status").start()

    def save_config(self) -> None:
        atomic_write_json(self.config_path, self.config)

    # ------------------------------------------------------------ 网络请求

    def _opener(self, need_proxy: bool = True) -> urllib.request.OpenerDirector:
        proxy = (self.config.get("proxy") or "").strip() if need_proxy else ""
        if proxy:
            return urllib.request.build_opener(
                urllib.request.ProxyHandler({"http": proxy, "https": proxy})
            )
        return urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def http_json(
        self,
        url: str,
        method: str = "GET",
        body: dict | None = None,
        headers: dict | None = None,
        timeout: int = 20,
        use_proxy: bool = True,
    ) -> tuple[int, Any]:
        hdrs = {
            "User-Agent": CLIENT_UA,
            "Accept": "application/json",
        }
        if headers:
            hdrs.update(headers)
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with self._opener(use_proxy).open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", "ignore")
                try:
                    return resp.status, json.loads(raw)
                except ValueError:
                    return resp.status, {"raw": raw[:400]}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", "ignore")
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, {"raw": raw[:400]}
        except Exception as e:
            return 0, {"error": f"{type(e).__name__}: {e}"}

    def proxy_ok_live(self) -> bool:
        code, _ = self.http_json(f"{MCP_ORIGIN}/api/mcp-info", timeout=6, use_proxy=True)
        return 200 <= code < 400

    def proxy_ok(self) -> bool:
        return bool(self._proxy_ok)

    def _status_loop(self) -> None:
        last_proxy = 0.0
        while True:
            try:
                self._status_cache = self.runtime_status_live()
                self._online_ids = {self._status_cache["device_id"]} if self._status_cache.get("state") == "online" else set()
                gated = self.network_gate_enabled() and self.config.get("desired_running") and not self._status_cache["running"]
                # No redundant periodic HTTP probe while the gate is waiting.
                if not gated and time.monotonic() - last_proxy > 25:
                    last_proxy = time.monotonic()
                    self._proxy_ok = self.proxy_ok_live()
                self._watchdog_tick(self._status_cache)
            except Exception as exc:
                # Avoid emitting credential-bearing exception messages.
                self._record_runtime_event("status check failed: " + type(exc).__name__)
            time.sleep(6)

    def _record_runtime_event(self, event):
        try:
            path = self.data_dir / "runtime-events.log"
            if path.exists() and path.stat().st_size > 512 * 1024:
                os.replace(path, path.with_suffix(".log.1"))
            with path.open("a", encoding="utf-8") as f:
                f.write(now_iso() + " " + event + "\n")
        except OSError:
            pass

    def network_gate_enabled(self):
        return (is_windows() and self.config.get("autostart_agent") is True and
                self.config.get("startup_wait_network") is True)

    def _network_gate_probe(self):
        code, _ = self.http_json(f"{MCP_ORIGIN}/api/mcp-info", timeout=6, use_proxy=True)
        self._proxy_ok = code == 200
        return code

    def _watchdog_tick(self, status):
        now = time.monotonic()
        if not self.network_gate_enabled() or not self.config.get("desired_running") or status.get("running"):
            self._network_gate.reset()
        if status.get("state") == "online":
            if self._healthy_since is None: self._healthy_since = now
            if now - self._healthy_since >= 60: self._watchdog_failures = 0
            return
        self._healthy_since = None
        # Upstream 0.3.9 already repairs the channel and local executor.
        # Never restart a live process because quota/status lookup says offline.
        if not (self.current_credential() and self.config.get("desired_running") and
                self.config.get("autostart_agent") and not status.get("running") and
                now >= self._next_watchdog):
            return
        if not self._operation_lock.acquire(blocking=False): return
        try:
            if self.runtime.owned() or self.runtime.external(): return
            if self.network_gate_enabled() and not self._network_gate.allow(now, self._network_gate_probe):
                self._proxy_ok = False
                self._status_cache = dict(self._status_cache, state="waiting_network", proxy_ok=False,
                                          detail="等待网络就绪，满足条件后会自动连接。")
                return
            delay = min(900, 30 * 2 ** min(self._watchdog_failures, 5))
            self._next_watchdog = now + delay
            self._watchdog_failures += 1
            outcome = self.runtime.start(self.config.get("proxy", ""), self.config.get("agent_version", DEFAULT_AGENT_VERSION))
            self._record_runtime_event("watchdog restart " + ("started" if outcome.get("ok") else "failed"))
        finally:
            self._operation_lock.release()

    def connection_refresh_due(self):
        """Request one coalesced noninteractive verification using the existing
        quota worker only for the active device; ordinary refresh cadence stays.
        """
        rt = self.runtime_status()
        if not rt.get("running") or not rt.get("ready") or not rt.get("email"):
            return None
        target = (rt["email"], rt.get("device_id"), rt.get("ready_at"))
        now = time.monotonic()
        if target != self._status_refresh_target:
            self._status_refresh_target = target
            self._status_refresh_after = 0.0
        if now < self._status_refresh_after: return None
        if not rt.get("official_state") or rt.get("official_state") == "offline":
            self._status_refresh_after = now + 45
            return rt["email"]
        return None

    # ------------------------------------------------------------ 凭据与导入

    def current_credential(self) -> dict | None:
        return read_json(DEVICE_JSON, None)

    def current_email(self) -> str:
        cred = self.current_credential() or {}
        jwt = parse_jwt((cred.get("session") or {}).get("access_token", ""))
        return jwt.get("email") or self.devices.get(cred.get("deviceId", ""), {}).get("email", "")

    def _upsert_credential(
        self,
        cred: dict,
        source: str,
        status: str = "authorized",
        name: str | None = None,
    ) -> dict | None:
        """把一份完整凭据纳入档案体系，返回设备记录。"""
        if not isinstance(cred, dict):
            return None
        device_id = cred.get("deviceId")
        token = (cred.get("session") or {}).get("access_token", "")
        jwt = parse_jwt(token)
        try:
            uuid.UUID(str(device_id))
        except (ValueError, TypeError):
            return None
        if not device_id or not jwt.get("email"):
            return None
        email = jwt["email"]
        user_id = jwt.get("user_id", "")
        with self._lock:
            email = next((name for name in self.accounts if name.casefold() == email.casefold()), email)
            prof = self.data_dir / "profiles" / f"{device_id}.json"
            existing_dev = self.devices.get(device_id, {})
            if existing_dev.get("status") == "revoked" and source != "浏览器授权":
                return None
            # 已有档案令牌可能更新，按 exp 保留较新的一份
            existing_prof = read_json(prof, None)
            existing_exp = parse_jwt((existing_prof or {}).get("session", {}).get("access_token", "")).get("exp", 0)
            if existing_prof and (jwt.get("exp") or 0) >= existing_exp:
                if existing_prof != cred:
                    atomic_write_json(prof, cred)
            elif not existing_prof:
                atomic_write_json(prof, cred)

            rec = {
                "device_id": device_id,
                "name": name or existing_dev.get("name") or safe_device_name(device_id),
                "email": email,
                "user_id": user_id,
                "status": status,
                "source": source,
                "updated_at": now_iso(),
            }
            old_email = existing_dev.get("email")
            if old_email and old_email != email and old_email in self.accounts:
                self.accounts[old_email]["devices"] = [d for d in self.accounts[old_email].get("devices", []) if d != device_id]
            self.devices[device_id] = rec
            acc = self.accounts.get(email, {})
            devices = sorted(set(acc.get("devices", []) + [device_id]))
            self.accounts[email] = {
                "email": email,
                "user_id": user_id,
                "devices": devices,
                "updated_at": now_iso(),
            }
            self._save_indices()
            return rec

    def _save_indices(self) -> None:
        # Canonical state is atomic; the legacy index files remain compatibility exports.
        atomic_write_json(self.data_dir / "relations.json", {"accounts": self.accounts, "devices": self.devices})
        if read_json(self.accounts_path, None) != self.accounts:
            atomic_write_json(self.accounts_path, self.accounts)
        if read_json(self.devices_path, None) != self.devices:
            atomic_write_json(self.devices_path, self.devices)

    def import_legacy(self) -> dict:
        """首次运行：导入 profiles/、当期 device.json 与旧备份。"""
        imported: list[str] = []
        for p in sorted((self.data_dir / "profiles").glob("*.json")):
            cred = read_json(p, None)
            rec = self._upsert_credential(cred, "档案")
            if rec:
                imported.append(f"{rec['email']} / {rec['device_id'][:8]}")
        # Current official CLI identity is only displayed; do not copy its
        # credential into profiles during first startup. User-selected profile
        # import or a new device authorization creates managed records.
        return {"imported": imported}

    @_serialized
    def register_account(self, email: str) -> dict:
        """Register non-secret metadata only; authorization is a separate explicit action."""
        try:
            email = normalize_email(email)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        with self._lock:
            existing = next((k for k in self.accounts if k.casefold() == email), None)
            if existing:
                return {"ok": True, "email": existing, "already_registered": True}
            self.accounts[email] = {"user_id": "", "devices": []}
            self._save_indices()
            return {"ok": True, "email": email}

    @_serialized
    def activate_account(self, email: str, device_id: str | None = None) -> dict:
        """Manual account selection; the existing device switch still owns the lifecycle."""
        if self.runtime.external():
            return {"ok": False, "error": "外部客户端在线，当前维护连接不受本工具控制。"}
        try:
            target = normalize_email(email)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        with self._lock:
            candidates = [d for d in self.scan_devices()
                          if d.get("email", "").casefold() == target and d.get("status") == "authorized"
                          and d.get("token_state") in ("valid", "expiring")]
            if device_id is not None:
                candidates = [d for d in candidates if d.get("device_id") == device_id]
            if len(candidates) != 1:
                return {"ok": False, "error": "请先选择一台凭据有效的已授权设备。",
                        "select_device": len(candidates) > 1}
            chosen = candidates[0]["device_id"]
            profile = read_json(self.data_dir / "profiles" / f"{chosen}.json", None) or {}
            profile_email = parse_jwt((profile.get("session") or {}).get("access_token", "")).get("email", "")
            if profile.get("deviceId") != chosen or not isinstance(profile_email, str) or profile_email.casefold() != target:
                return {"ok": False, "error": "设备凭据与目标账号不匹配，未切换。"}
        # activate_device remains serialized with external-process guard, readiness and rollback.
        return self.activate_device(chosen)

    def scan_accounts(self) -> list[dict]:
        """读取所有本地账号与占用关系，并刷新状态。"""
        with self._lock:
            cur = self.current_credential() or {}
            cur_dev_id = cur.get("deviceId", "")
            online_dev_ids = self._online_device_ids()
            result: list[dict] = []
            for email, acc in sorted(self.accounts.items()):
                dev_rows = []
                for did in acc.get("devices", []):
                    dev = self.devices.get(did, {})
                    prof = read_json(self.data_dir / "profiles" / f"{did}.json", None)
                    exp = parse_jwt((prof or {}).get("session", {}).get("access_token", "")).get("exp")
                    st, st_text = token_state(exp)
                    dev_rows.append({
                        "device_id": did,
                        "name": dev.get("name") or safe_device_name(did),
                        "status": dev.get("status", "authorized"),
                        "token_state": st,
                        "token_text": st_text,
                        "is_active": did == cur_dev_id,
                        "is_online": did in online_dev_ids,
                    })
                bound = [d for d in dev_rows if d["status"] == "authorized"]
                best_state = "unbound"
                if bound:
                    states = [d["token_state"] for d in bound]
                    if "valid" in states:
                        best_state = "valid"
                    elif "expiring" in states:
                        best_state = "expiring"
                    elif all(state == "expired" for state in states):
                        best_state = "expired"
                    else:
                        best_state = "unknown"
                result.append({
                    "email": email,
                    "user_id": acc.get("user_id", ""),
                    "devices": dev_rows,
                    "bound": bound,
                    "token_state": best_state,
                    "is_current": any(d["is_active"] for d in dev_rows),
                })
            return result

    def scan_devices(self) -> list[dict]:
        with self._lock:
            cur = self.current_credential() or {}
            cur_dev_id = cur.get("deviceId", "")
            online = self._online_device_ids()
            rows = []
            for did, dev in sorted(self.devices.items(), key=lambda x: x[1].get("updated_at", ""), reverse=True):
                prof = read_json(self.data_dir / "profiles" / f"{did}.json", None)
                exp = parse_jwt((prof or {}).get("session", {}).get("access_token", "")).get("exp")
                st, st_text = token_state(exp)
                rows.append({
                    "device_id": did,
                    "name": dev.get("name") or safe_device_name(did),
                    "email": dev.get("email", ""),
                    "user_id": dev.get("user_id", ""),
                    "status": dev.get("status", "authorized"),
                    "token_state": st,
                    "token_text": st_text,
                    "is_active": did == cur_dev_id,
                    "is_online": did in online,
                    "source": dev.get("source", ""),
                })
            return rows

    @_serialized
    def delete_account(self, email: str) -> dict:
        acc = self.accounts.get(email)
        if not acc:
            return {"ok": False, "error": "账号不存在"}
        if str(self.current_email() or "").casefold() == str(email).casefold():
            return {"ok": False, "error": "本机正在使用此账号，不能删除"}
        bound = [d for d in acc.get("devices", []) if self.devices.get(d, {}).get("status") == "authorized"]
        if bound:
            return {"ok": False, "error": f"该账号仍绑定 {len(bound)} 台设备，请先解除授权"}
        for did in acc.get("devices", []):
            self.devices.pop(did, None)
            prof = self.data_dir / "profiles" / f"{did}.json"
            if prof.exists():
                prof.unlink()
        self.accounts.pop(email, None)
        self._save_indices()
        return {"ok": True}

    @_serialized
    def delete_device(self, device_id: str, allow_expired=False) -> dict:
        dev = self.devices.get(device_id)
        if not dev:
            return {"ok": False, "error": "设备不存在"}
        if device_id == (self.current_credential() or {}).get("deviceId"):
            return {"ok": False, "error": "当前生效设备不能删除，请先切换"}
        if dev.get("status") == "authorized":
            row = next((d for d in self.scan_devices() if d.get("device_id")==device_id),None)
            if allow_expired is not True or not row or row.get("token_state")!="expired":
                return {"ok": False, "error": "有效授权不能直接删除；可先移除显示或解除授权"}
        email = dev.get("email")
        if email in self.accounts:
            self.accounts[email]["devices"] = [
                d for d in self.accounts[email].get("devices", []) if d != device_id
            ]
            # Retain the account independently of removed device relationships.
        self.devices.pop(device_id, None)
        prof = self.data_dir / "profiles" / f"{device_id}.json"
        if prof.exists():
            prof.unlink()
        self._save_indices()
        return {"ok": True}

    # ------------------------------------------------------------ 设备运行状态

    def dc_processes(self) -> list[dict]:
        own = self.runtime.owned()
        return [{"pid": own.pid}] if own else []

    def log_path(self, day_offset: int = 0) -> Path:
        idx = (datetime.now().weekday() - day_offset) % 7
        return DEVICE_DIR / f"remote-{WEEKDAY_NAMES[idx]}.log"

    def read_log_tail(self, lines: int = 120, day_offset: int = 0) -> list[str]:
        p = self.log_path(day_offset)
        try:
            with p.open("rb") as f:
                f.seek(0, 2)
                f.seek(max(0, f.tell() - 256*1024))
                return f.read().decode("utf-8", "replace").splitlines(keepends=True)[-lines:]
        except OSError:
            return []

    def _compute_online_ids(self) -> set[str]:
        status = self.runtime_status_live()
        return {status["device_id"]} if status.get("state") == "online" else set()

    def _online_device_ids(self) -> set[str]:
        return set(self._online_ids)

    def runtime_status_live(self) -> dict:
        own = self.runtime.owned()
        external = self.runtime.external()
        cred = self.current_credential() or {}
        did = cred.get("deviceId", "")
        email = self.current_email()
        if hasattr(self.runtime, "health"):
            health = self.runtime.health(did)
        else:
            ready = bool(own and self.runtime.ready(did))
            health = {"phase": "ready" if ready else "starting", "ready": ready}
        ready = bool(own and health.get("ready"))
        official = self.quota.snapshot(email) if email else {}
        official_state, official_stamp = official_device_state(official, email, did)
        generation = (getattr(own, "pid", None), did, email, health.get("ready_at"))
        with self._status_model_lock:
            state = self._connection_state.resolve(generation, own, external, health, official_state,
                                                   official_stamp, not self.is_suppressed())
        if (not own and not external and self.network_gate_enabled() and not self.is_suppressed()
                and self._network_gate.waiting):
            state = "waiting_network"
        return {
            "running": bool(own or external), "managed": bool(own), "external": bool(external),
            "state": state, "pids": ([own.pid] if own else []) + [p.pid for p in external],
            "ready": ready, "device_id": did, "email": email, "official_state": official_state,
            "official_fetched_at": official_stamp, "ready_at": health.get("ready_at", ""),
            "phase": health.get("phase"), "exit_code": health.get("exit_code"),
            "proxy_ok": self._proxy_ok, "proxy": self.config.get("proxy", ""),
            "platform": platform.system(), "data_dir": str(self.data_dir),
            "updated_at": now_iso(),
            "last_seen": health.get("ready_at", "") or official_stamp,
            "detail": "等待网络就绪，满足条件后会自动连接。" if state == "waiting_network" else
                      "此连接由其他 RDC 程序管理。" if external and not own else
                      "正在准备远控组件，首次安装可能需要几分钟。" if health.get("phase") == "preparing" else
                      "连接已就绪，正在核对设备状态。" if state == "online" and official_state != "online" else
                      "远控连接正在恢复。" if state == "reconnecting" else
                      "远控连接已断开。" if state == "offline" else "",
        }

    def runtime_status(self) -> dict:
        return dict(self._status_cache)

    def local_usage(self) -> dict:
        """仅统计当前可读取的7个轮转日志，不等同于完整月度或账号配额。"""
        pattern = re.compile(r"^(\d{4}-\d{2}-\d{2})T.*Calling MCP tool:\s*([A-Za-z0-9_-]+)")
        by_day: dict[str, int] = {}
        by_tool: dict[str, int] = {}
        month = datetime.now().strftime("%Y-%m")
        month_count = 0
        for off in range(7):
            p = self.log_path(off)
            try:
                with open(p, "r", encoding="utf-8", errors="ignore") as f:
                    for line in f:
                        m = pattern.match(line)
                        if not m:
                            continue
                        day, tool = m.group(1), m.group(2)
                        by_day[day] = by_day.get(day, 0) + 1
                        by_tool[tool] = by_tool.get(tool, 0) + 1
                        if day.startswith(month):
                            month_count += 1
            except OSError:
                continue
        return {
            "month": month,
            "month_count": month_count,
            "by_day": dict(sorted(by_day.items(), reverse=True)[:7]),
            "by_tool": dict(sorted(by_tool.items(), key=lambda x: -x[1])[:6]),
            "coverage_days": len(by_day), "scope": "local recent logs, all devices",
        }

    # ------------------------------------------------------------ 启停与抑制锁

    def set_suppress(self, seconds: int = 180) -> None:
        self._network_gate.reset()
        self.config["desired_running"] = False
        self.save_config()

    def clear_suppress(self) -> None:
        self.config["desired_running"] = True
        self.save_config()

    def is_suppressed(self) -> bool:
        return not self.config.get("desired_running", False)

    @_serialized
    def stop(self) -> dict:
        with self._operation_lock:
            self.set_suppress()
            result = self.runtime.stop()
            self._status_cache = self.runtime_status_live()
            self._record_runtime_event("manual stop " + ("finished" if result.get("ok") else "failed"))
            return result

    @_serialized
    def start(self) -> dict:
        with self._operation_lock:
            if not self.current_credential():
                return {"ok": False, "error": "请先授权设备并切换生效"}
            result = self.runtime.start(self.config.get("proxy", ""), self.config.get("agent_version", DEFAULT_AGENT_VERSION))
            if result.get("ok"):
                self._network_gate.reset()
                self.clear_suppress()
                self._status_cache = self.runtime_status_live()
                self._record_runtime_event("manual start " + ("already running" if result.get("already_running") else "started"))
            return result

    @_serialized
    def restart(self) -> dict:
        with self._operation_lock:
            if self.runtime.external():
                return {"ok": False, "error": "外部官方客户端运行中，请勿重启。"}
            current = self.runtime_status_live()
            if current.get("running") and current.get("state") == "starting":
                return {"ok": False, "error": "远控正在启动，请等待连接完成或先停止。"}
            stopped = self.stop()
            return self.start() if stopped.get("ok") else stopped

    def wait_ready(self, timeout: float = 45.0, expect_device: str | None = None) -> dict:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if self.runtime.ready(expect_device):
                return {"ok": True}
            time.sleep(1)
        return {"ok": False, "error": "本次启动未确认指定设备，不能视为在线"}

    @_serialized
    def activate_device(self, device_id: str) -> dict:
        with self._operation_lock:
            if self.runtime.external():
                return {"ok": False, "error": "外部维护客户端在线，切换会影响它。请先正常结束该客户端。"}
            # Never interpolate an arbitrary path supplied by the frontend.
            if device_id not in self.devices:
                return {"ok": False, "error": "设备不存在"}
            cred = read_json(self.data_dir / "profiles" / f"{device_id}.json", None)
            if not cred or cred.get("deviceId") != device_id or self.devices[device_id].get("status") != "authorized":
                return {"ok": False, "error": "设备未授权或缺少匹配凭据"}
            old = self.current_credential()
            if old and old.get("deviceId") == device_id:
                return {"ok": True, "already_active": True}
            was_running = bool(self.runtime.owned())
            desired = self.config.get("desired_running", False)
            if old:
                self._upsert_credential(old, "当前在用")
            stopped = self.runtime.stop()
            if not stopped.get("ok"):
                return stopped
            try:
                self._clear_mqtt_identity()
                atomic_write_json(DEVICE_JSON, cred)
                result = self.start()
                if result.get("ok") and self.wait_ready(360 if result.get("cold") else 90, device_id).get("ok"):
                    return {"ok": True, "device_id": device_id}
                raise RuntimeError(result.get("error") or "新设备未确认在线")
            except Exception as exc:
                rolled_back = False
                try:
                    self.runtime.stop()
                    self._clear_mqtt_identity()
                    if old:
                        atomic_write_json(DEVICE_JSON, old)
                    else:
                        DEVICE_JSON.unlink(missing_ok=True)
                    self.config["desired_running"] = desired
                    self.save_config()
                    if was_running and old:
                        outcome = self.runtime.start(self.config.get("proxy", ""), self.config.get("agent_version", DEFAULT_AGENT_VERSION))
                        rolled_back = bool(outcome.get("ok") and self.wait_ready(360 if outcome.get("cold") else 90, old.get("deviceId")).get("ok"))
                    else:
                        rolled_back = True
                except Exception:
                    pass
                return {"ok": False, "error": f"切换未成功：{exc}；原状态{'已恢复' if rolled_back else '恢复未确认，请检查'}", "rolled_back": rolled_back}

    def _clear_mqtt_identity(self) -> None:
        for name in ("identity.json", "certificate.json"):
            try:
                (MQTT_DIR / name).unlink(missing_ok=True)
            except OSError:
                pass

    @_serialized
    def logout_current(self) -> dict:
        """走官方 /device/revoke，后端确认后才删本地凭据。"""
        if self.runtime.external():
            return {"ok": False, "error": "外部客户端在线，不能吊销当前设备"}
        cred = self.current_credential()
        if not cred:
            return {"ok": False, "error": "当前没有本地凭据"}
        device_id = cred.get("deviceId", "")
        token = (cred.get("session") or {}).get("access_token", "")
        if not device_id or not token:
            return {"ok": False, "error": "凭据不完整，本地文件已保留"}
        code, data = self.http_json(
            f"{MCP_ORIGIN}/device/revoke",
            method="POST",
            headers={"Authorization": f"Bearer {token}"},
            body={"device_id": device_id},
        )
        if not (code == 200 and isinstance(data, dict) and data.get("success") is True and data.get("mqtt_revoked") is True):
            msg = (data or {}).get("error") or (data or {}).get("message") or f"HTTP {code}"
            return {"ok": False, "error": f"后端未确认吊销（{msg}），本地凭据已保留"}
        self.stop()
        try:
            DEVICE_JSON.unlink(missing_ok=True)
        except OSError:
            pass
        self._clear_mqtt_identity()
        if device_id in self.devices:
            self.devices[device_id]["status"] = "revoked"
            self.devices[device_id]["updated_at"] = now_iso()
            email = self.devices[device_id].get("email")
            if email in self.accounts:
                self.accounts[email]["devices"] = [
                    d for d in self.accounts[email]["devices"] if d != device_id
                ]
            self._save_indices()
        return {"ok": True}

    @_serialized
    def revoke_device(self, device_id: str) -> dict:
        """解除某台设备的账号授权，使它能被另一个账号接管。"""
        if device_id == (self.current_credential() or {}).get("deviceId") and self.runtime.external():
            return {"ok": False, "error": "外部客户端在线，不能吊销当前设备"}
        if device_id not in self.devices:
            return {"ok": False, "error": "设备不存在"}
        cred = read_json(self.data_dir / "profiles" / f"{device_id}.json", None)
        if not cred:
            return {"ok": False, "error": "找不到设备凭据"}
        token = (cred.get("session") or {}).get("access_token", "")
        if not token:
            return {"ok": False, "error": "凭据缺少令牌"}
        code, data = self.http_json(
            f"{MCP_ORIGIN}/device/revoke",
            method="POST",
            headers={"Authorization": f"Bearer {token}"},
            body={"device_id": device_id},
        )
        if not (code == 200 and isinstance(data, dict) and data.get("success") is True and data.get("mqtt_revoked") is True):
            msg = (data or {}).get("error") or (data or {}).get("message") or f"HTTP {code}"
            return {"ok": False, "error": f"后端未确认解除授权（{msg}）"}
        if device_id == (self.current_credential() or {}).get("deviceId"):
            self.stop()
            try:
                DEVICE_JSON.unlink(missing_ok=True)
            except OSError:
                pass
            self._clear_mqtt_identity()
        dev = self.devices.get(device_id, {})
        dev["status"] = "revoked"
        dev["updated_at"] = now_iso()
        self.devices[device_id] = dev
        email = dev.get("email")
        if email in self.accounts:
            self.accounts[email]["devices"] = [
                d for d in self.accounts[email]["devices"] if d != device_id
            ]
        self._save_indices()
        return {"ok": True}

    # ------------------------------------------------------------ 设备码授权

    @_serialized
    def start_auth(self, device_id: str | None = None, account_email: str | None = None) -> dict:
        """发起 OAuth 设备码授权；device_id 为空时由服务端分配新设备。"""
        if any(not sess.get("cancel") and sess.get("expires_at", 0) > time.time() for sess in self._auth_sessions.values()):
            return {"ok": False, "error": "已有授权进行中"}
        verifier = secrets.token_urlsafe(32)
        challenge = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode("ascii")).digest()
        ).rstrip(b"=").decode("ascii")
        body = {
            "client_id": CLIENT_ID,
            "scope": SCOPE,
            "device_name": socket.gethostname(),
            "device_type": "mcp",
            "device_id": device_id or None,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        code, data = self.http_json(f"{MCP_ORIGIN}/device/start", method="POST", body=body)
        if code != 200 or not isinstance(data, dict) or not data.get("device_code"):
            msg = (data or {}).get("error_description") or (data or {}).get("error") or f"HTTP {code}"
            return {"ok": False, "error": f"申请授权码失败：{msg}"}
        auth_id = secrets.token_hex(8)
        self._auth_sessions[auth_id] = {
            "device_code": data["device_code"],
            "verifier": verifier,
            "interval": int(data.get("interval") or 5),
            "expires_at": time.time() + int(data.get("expires_in") or 600),
            "device_id": device_id,
            "account_email": account_email,
            "cancel": False,
        }
        return {
            "ok": True,
            "auth_id": auth_id,
            "verification_uri": data.get("verification_uri") or f"{MCP_ORIGIN}/device",
            "verification_uri_complete": data.get("verification_uri_complete") or data.get("verification_uri"),
            "user_code": data.get("user_code") or "",
            "expires_in": int(data.get("expires_in") or 600),
            "interval": int(data.get("interval") or 5),
        }

    def poll_auth(
        self,
        auth_id: str,
        on_progress: Callable[[dict], None] | None = None,
    ) -> dict:
        """轮询授权结果，成功则把凭据保存为设备档案。"""
        sess = self._auth_sessions.get(auth_id)
        if not sess:
            return {"ok": False, "error": "授权会话不存在或已结束"}
        interval = max(2, sess["interval"])
        while time.time() < sess["expires_at"]:
            if sess["cancel"]:
                self._auth_sessions.pop(auth_id, None)
                return {"ok": False, "error": "已取消授权", "cancelled": True}
            time.sleep(interval)
            if sess["cancel"]:
                self._auth_sessions.pop(auth_id, None)
                return {"ok": False, "error": "已取消授权", "cancelled": True}
            body = {
                "device_code": sess["device_code"],
                "client_id": CLIENT_ID,
                "code_verifier": sess["verifier"],
            }
            code, data = self.http_json(f"{MCP_ORIGIN}/device/poll", method="POST", body=body)
            if sess["cancel"]:
                self._auth_sessions.pop(auth_id, None)
                return {"ok": False, "error": "已取消授权", "cancelled": True}
            if code == 200 and isinstance(data, dict) and data.get("access_token"):
                device_id = data.get("device_id") or sess.get("device_id")
                if device_id:
                    cred = {
                        "deviceId": device_id,
                        "authContext": {
                            "serverOrigin": MCP_ORIGIN,
                            "supabaseUrl": SUPABASE_ORIGIN,
                        },
                        "session": {
                            "access_token": data["access_token"],
                            "refresh_token": data.get("refresh_token") or "",
                        },
                    }
                    jwt = parse_jwt(data["access_token"])
                    expected = sess.get("account_email")
                    if expected and (not jwt.get("email") or expected.lower() != jwt["email"].lower()):
                        self._auth_sessions.pop(auth_id, None)
                        return {
                            "ok": False,
                            "error": f"浏览器授权账号为 {jwt.get('email', '无法确认')}，与目标账号 {expected} 不一致，请切换浏览器账号后重试",
                        }
                    rec = self._upsert_credential(
                        cred,
                        source="浏览器授权",
                        status="authorized",
                        name=safe_device_name(device_id),
                    )
                    self._auth_sessions.pop(auth_id, None)
                    if not rec:
                        return {"ok": False, "error": "服务端凭据缺少可确认设备或账号"}
                    return {
                        "ok": True,
                        "device_id": device_id,
                        "email": (rec or {}).get("email") or jwt.get("email", ""),
                    }
                return {"ok": False, "error": "服务端未返回 device_id"}
            err = (data or {}).get("error") if isinstance(data, dict) else None
            if err == "authorization_pending":
                if on_progress:
                    on_progress({"state": "pending"})
                continue
            if err == "slow_down":
                interval = min(interval + 5, 30)
                if on_progress:
                    on_progress({"state": "slow_down", "interval": interval})
                continue
            if code in (0, 429, 500, 502, 503, 504) and not err:
                continue
            msg = (data or {}).get("error_description") or err or f"HTTP {code}"
            self._auth_sessions.pop(auth_id, None)
            return {"ok": False, "error": f"授权失败：{msg}"}
        self._auth_sessions.pop(auth_id, None)
        return {"ok": False, "error": "授权码已超时，请重新发起"}

    def cancel_auth(self, auth_id: str) -> None:
        if auth_id in self._auth_sessions:
            self._auth_sessions[auth_id]["cancel"] = True

    # ------------------------------------------------------------ 官方额度

    def fetch_official_quota(self, force: bool = False, ttl: int = 300) -> dict:
        email = self.current_email()
        if not email:
            return {"official_ok": False, "reason": "尚无活动账号"}
        return self.quota.snapshot(email)

    # ------------------------------------------------------------ 总览

    def overview(self) -> dict:
        rt = self.runtime_status()
        dev = self.devices.get(rt["device_id"], {})
        acc = self.accounts.get(rt["email"], {})
        return {
            "runtime": rt,
            "device": {
                "device_id": rt["device_id"],
                "name": dev.get("name") or (safe_device_name(rt["device_id"]) if rt["device_id"] else ""),
                "status": dev.get("status", "authorized" if rt["device_id"] else "none"),
            },
            "account": {
                "email": rt["email"],
                "user_id": acc.get("user_id", ""),
                "bound_devices": acc.get("devices", []),
            },
            "usage": self.local_usage(),
            "quota": self.fetch_official_quota(),
            "suppressed": self.is_suppressed(),
            "auth_url": f"{AUTH_ORIGIN}/",
        }
