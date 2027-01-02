"""Account-scoped official Desktop Commander quota via its public MCP OAuth service.

This module never reads the Remote agent's device.json, browser cookies, or tokens
from another application. Its own OAuth grant lives in the OS credential vault.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import json
import logging
import math
import os
from pathlib import Path
import queue
import re
import secrets
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

MCP_ORIGIN = 'https://mcp.desktopcommander.app'
MCP_URL = MCP_ORIGIN + '/mcp'
SERVICE = 'RDC Tools - Desktop Commander official quota'
CALLBACK_PATH = '/rdc-quota/oauth/callback'
TTL = 600
# Avoid raw OAuth protocol errors (which may carry code or state) in app logs.
logging.getLogger('mcp.client.auth.oauth2').setLevel(logging.CRITICAL)


class QuotaError(RuntimeError):
    """A safe, user-readable quota error (no remote response or token)."""


class ReauthorizationNeeded(QuotaError):
    pass


class AuthorizationError(QuotaError):
    """带安全错误码的授权失败；不包含密码、令牌或远端原始响应。"""

    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


def canonical_email(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or '@' not in value:
        raise QuotaError('请先选择账号。')
    return value.strip().casefold()


def normalize_proxy(value: str | None) -> str | None:
    """One optional HTTP(S) proxy; empty means direct, independent of env."""
    if value is None or not str(value).strip():
        return None
    try:
        raw = str(value).strip()
        parsed = urlsplit(raw)
        if (parsed.scheme not in ('http', 'https') or not parsed.hostname
                or parsed.path not in ('', '/') or parsed.query or parsed.fragment
                or any(c.isspace() for c in raw)):
            raise ValueError
        # Accessing .port also rejects malformed and out-of-range ports.
        if parsed.port == 0:
            raise ValueError
        return raw
    except (ValueError, TypeError):
        raise QuotaError('代理地址应为有效的 HTTP(S) URL，或留空直连。') from None


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def parse_who_am_i(result, expected_email: str | None) -> dict:
    """Only accept explicit fields from the authenticated official who_am_i result."""
    expected = canonical_email(expected_email) if expected_email is not None else None
    if getattr(result, 'isError', False):
        raise QuotaError('官方服务未返回有效账号信息。')
    data = getattr(result, 'structuredContent', None)
    if not isinstance(data, dict) or 'email' not in data:
        data = None
        for item in getattr(result, 'content', []):
            if getattr(item, 'type', '') != 'text':
                continue
            try:
                candidate = json.loads(item.text)
            except (ValueError, TypeError):
                continue
            if isinstance(candidate, dict) and 'email' in candidate:
                data = candidate
                break
    if not isinstance(data, dict) or not data.get('email'):
        raise QuotaError('无法核对官方授权的账号。')
    actual = canonical_email(data['email'])
    if expected is not None and actual != expected:
        raise AuthorizationError('系统浏览器登录了另一个账号；未保存该授权。请切换到目标账号后重试。', 'wrong_identity')
    expected = actual
    remaining = data.get('remote_calls_left_pct')
    if isinstance(remaining, bool) or not isinstance(remaining, (int, float)) or not math.isfinite(remaining) or not 0 <= remaining <= 100:
        raise QuotaError('官方账号信息不含有效额度百分比。')
    # The vendor explicitly reports remaining percentage. Do not infer plan/reset.
    return {'official_ok': True, 'account': expected, 'account_email': expected,
            'remaining_pct': remaining, 'remaining_percent': remaining,
            'used_pct': 100 - remaining, 'pct': 100 - remaining, 'plan': '',
            'resets_at': '', 'source': 'Desktop Commander MCP who_am_i',
            'usage_details_url': MCP_ORIGIN + '/', 'fetched_at': now_iso(), 'stale': False}


def parse_device_inventory(result):
    """Narrowly parse explicit official device-list text, verified account-scoped upstream.
    No arbitrary raw response, credentials, URLs or instructions are retained.
    """
    if getattr(result, 'isError', False):
        return None
    pattern = re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')
    def safe_text(value, limit):
        return "".join(c for c in value.strip() if ord(c) >= 32 and ord(c) != 127)[:limit]
    for item in getattr(result, 'content', []):
        if getattr(item, 'type', '') != 'text' or not isinstance(item.text, str):
            continue
        lines = item.text.strip().splitlines()
        # The official list_devices response has an explicit empty-list form.
        if lines and lines[0].strip() == 'No Desktop Commander devices are connected yet.':
            return {}
        if not lines or lines[0].strip() != 'Desktop Commander devices':
            continue
        blocks = []
        for line in lines[1:]:
            head = re.match(r'^\d+\.\s+(\S.*)$', line)
            if head:
                blocks.append((safe_text(head.group(1), 100), []))
            elif blocks and (line.startswith(' ') or line.startswith('\t')):
                blocks[-1][1].append(line.strip())
        if not blocks:
            # No rows is not an offline report. Only an explicitly parsed list is usable.
            return None
        entries = {}
        for name, block in blocks:
            def field(prefix):
                return [line.partition(':')[2].strip() for line in block if line.startswith(prefix + ':')]
            states, ids = field('Status'), field('ID')
            if (len(states) != 1 or states[0] not in ('Online', 'Offline') or len(ids) != 1
                    or not pattern.fullmatch(ids[0])):
                return None
            did = ids[0].lower()
            if did in entries:
                return None
            last, version = field('Last seen'), field('App version')
            entries[did] = {'name': name or '未命名设备', 'status': states[0].lower(),
                            'last_seen': safe_text(last[0], 80) if len(last) == 1 else '',
                            'app_version': safe_text(version[0], 32) if len(version) == 1 else ''}
        return entries
    return None


def parse_device_status(result):
    """Compatibility status view; no missing or malformed row is guessed offline."""
    rows = parse_device_inventory(result)
    return None if rows is None else {did: row['status'] for did, row in rows.items()}


class NativeVault:
    """Windows current-user DPAPI / macOS Keychain; never plaintext fallback."""
    def __init__(self, windows_vault=None):
        self._windows_vault = windows_vault

    def _windows(self):
        if sys.platform != "win32":
            return None
        if self._windows_vault is None:
            from rdc_dpapi import WindowsDPAPIVault
            self._windows_vault = WindowsDPAPIVault()
        return self._windows_vault

    @staticmethod
    def _backend():
        import keyring
        import sys
        if sys.platform == 'win32':
            from keyring.backends.Windows import WinVaultKeyring
            backend = WinVaultKeyring()
        elif sys.platform == 'darwin':
            from keyring.backends.macOS import Keyring
            backend = Keyring()
        else:
            raise QuotaError('当前平台没有受支持的系统凭据保险库。')
        if backend.priority <= 0:
            raise QuotaError('系统凭据保险库不可用。')
        return backend

    @staticmethod
    def _key(account):
        return hashlib.sha256(account.encode('utf-8')).hexdigest()

    def read(self, account):
        try:
            windows = self._windows()
            if windows is not None:
                data = windows.read(account)
                if data is not None:
                    return data
                # Only consult this app's own legacy vault entry; no other credentials.
            raw = self._backend().get_password(SERVICE, self._key(account))
            return json.loads(raw) if raw else None
        except QuotaError:
            raise
        except Exception:
            raise QuotaError('无法访问系统凭据保险库。') from None

    def write(self, account, data):
        try:
            windows = self._windows()
            if windows is not None:
                # Large OAuth records cannot be stored in Windows Generic Credentials.
                windows.write(account, data)
            else:
                self._backend().set_password(SERVICE, self._key(account), json.dumps(data, separators=(',', ':')))
        except Exception as exc:
            if sys.platform == "win32":
                code = getattr(exc, "winerror", None) or (getattr(exc, "errno", None) if isinstance(exc, OSError) else None)
                detail = f"（系统错误 {code}）" if isinstance(code, int) else ""
                raise QuotaError(f'Windows 用户加密存储写入失败{detail}；本次授权未持久化。') from None
            raise QuotaError('无法保存到系统凭据保险库；本次授权未持久化。') from None

    def delete(self, account):
        try:
            backend = self._backend()
            if backend.get_password(SERVICE, self._key(account)) is not None:
                backend.delete_password(SERVICE, self._key(account))
            windows = self._windows()
            if windows is not None:
                windows.delete(account)
        except Exception:
            raise QuotaError('无法从系统凭据保险库删除授权。') from None


class StagedStorage:
    """MCP SDK TokenStorage; commits grants only after official identity matches."""
    def __init__(self, data=None):
        self.data = dict(data or {})

    async def get_tokens(self):
        from mcp.shared.auth import OAuthToken
        value = self.data.get('tokens')
        return OAuthToken.model_validate(value) if value else None

    async def set_tokens(self, tokens):
        raw = tokens.model_dump(mode='json')
        # Refresh responses may omit a rotated refresh token; retain existing token.
        if not raw.get('refresh_token'):
            raw['refresh_token'] = self.data.get('tokens', {}).get('refresh_token')
        self.data['tokens'] = raw
        expires = raw.get('expires_in')
        self.data['expires_at'] = time.time() + expires - 30 if isinstance(expires, (int, float)) else None

    async def get_client_info(self):
        from mcp.shared.auth import OAuthClientInformationFull
        value = self.data.get('client_info')
        return OAuthClientInformationFull.model_validate(value) if value else None

    async def set_client_info(self, client_info):
        self.data['client_info'] = client_info.model_dump(mode='json')


class LoopbackCallback:
    """Ephemeral loopback-only browser callback, with explicit state binding."""
    def __init__(self, browser="default", progress=None, open_url=None, cancel=None):
        self.browser = browser
        self.progress = progress
        self._open_url = open_url
        self._cancel = cancel
        self.result = queue.Queue(maxsize=1)
        self.state = None
        self._opened = False
        self._received = False
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlsplit(self.path)
                values = parse_qs(parsed.query)
                state = values.get('state', [''])[0]
                if parsed.path != CALLBACK_PATH or not outer.state or not secrets.compare_digest(state, outer.state):
                    self.send_error(400, 'Invalid callback')
                    return
                if outer._received:
                    self.send_error(409, 'Callback already received')
                    return
                if values.get('error') or not values.get('code'):
                    result = ReauthorizationNeeded('授权未完成。')
                    message = '授权未完成。请返回 RDC Tools 重试。\nAuthorization was not completed.'
                else:
                    result = (values['code'][0], state)
                    message = '浏览器授权已返回，请回到 RDC Tools 等待账号核对；此页面不代表授权已完成。\nBrowser authorization received. Return to RDC Tools for verification.'
                try:
                    outer.result.put_nowait(result)
                except queue.Full:
                    self.send_error(409, 'Callback already received')
                    return
                outer._received = True
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Referrer-Policy', 'no-referrer')
                self.end_headers()
                self.wfile.write(message.encode('utf-8'))

            def log_message(self, *_):
                pass

        self.server = HTTPServer(('127.0.0.1', 0), Handler)
        self.uri = f'http://127.0.0.1:{self.server.server_port}{CALLBACK_PATH}'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    async def open(self, url):
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.netloc != 'mcp.desktopcommander.app' or parsed.path != '/authorize':
            raise QuotaError('官方授权地址异常，已停止。')
        if self._opened:
            raise ReauthorizationNeeded('本次已打开浏览器授权，请手动重新授权。')
        vals = parse_qs(parsed.query)
        self.state = vals.get('state', [''])[0]
        if not self.state or vals.get('redirect_uri', [''])[0] != self.uri:
            raise QuotaError('官方授权回调参数异常，已停止。')
        self._opened = True
        if self._open_url is not None:
            # 批量自动登录：由调用方用独立浏览器完成登录与同意，异常携带安全错误码。
            try:
                opened = await asyncio.to_thread(self._open_url, url)
            except QuotaError:
                raise
            except Exception:
                raise QuotaError('无法启动自动登录浏览器。') from None
        elif self.browser == "default":
            opened = webbrowser.open(url)
        else:
            from rdc_native_import import launch_browser
            opened = launch_browser(url, self.browser)
        if not opened:
            raise QuotaError('无法打开系统浏览器。')
        if self.progress:
            self.progress("browser")

    async def wait(self):
        deadline = time.monotonic() + 180
        while True:
            try:
                result = await asyncio.to_thread(self.result.get, True, 0.5)
                break
            except queue.Empty:
                if self._cancel is not None and self._cancel():
                    raise ReauthorizationNeeded('授权已取消。') from None
                if time.monotonic() >= deadline:
                    raise ReauthorizationNeeded('授权超时，请重新点击授权。') from None
        if isinstance(result, Exception):
            raise result
        if self.progress:
            self.progress("verifying")
        return result

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


async def _official_query(account, data, interactive, proxy=None, browser="default", progress=None, on_verified=None, open_url=None, cancel=None):
    """One public MCP request. No browser interaction unless requested."""
    import httpx
    from mcp import ClientSession
    from mcp.client.auth import OAuthClientProvider
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared.auth import OAuthClientMetadata

    if not data and not interactive:
        raise ReauthorizationNeeded('尚未授权查询该账号的官方额度。')
    # Interactive flow uses a fresh callback and client registration; a background
    # refresh reuses only the previous account's registered client and own grant.
    callback = LoopbackCallback(browser, progress=progress, open_url=open_url, cancel=cancel) if interactive else None
    storage = StagedStorage(None if interactive else data)

    async def no_redirect(_url):
        raise ReauthorizationNeeded('官方授权已失效；请手动重新授权。')

    async def no_callback():
        raise ReauthorizationNeeded('官方授权已失效；请手动重新授权。')

    async def restrict_request(request):
        # Metadata verified to use the same official HTTPS origin for OAuth/MCP.
        if request.url.scheme != 'https' or request.url.host != 'mcp.desktopcommander.app' or request.url.port not in (None, 443):
            raise QuotaError('官方服务请求地址异常，已停止。')

    quota = None
    try:
        if callback:
            redirect_uri = callback.uri
        else:
            try:
                redirect_uri = storage.data['client_info']['redirect_uris'][0]
            except (KeyError, IndexError, TypeError):
                raise ReauthorizationNeeded('本地授权信息不完整，请重新授权。') from None
        provider = OAuthClientProvider(
            server_url=MCP_URL,
            client_metadata=OAuthClientMetadata(client_name='RDC Tools - official quota',
                redirect_uris=[redirect_uri], grant_types=['authorization_code', 'refresh_token'],
                response_types=['code'], token_endpoint_auth_method='none', scope='mcp:tools'),
            storage=storage, redirect_handler=callback.open if callback else no_redirect,
            callback_handler=callback.wait if callback else no_callback, timeout=180)
        # The installed v1 SDK does not restore absolute expiry from TokenStorage.
        # Restore its public context value for proactive renewal on subsequent runs.
        expiry = storage.data.get('expires_at')
        if isinstance(expiry, (int, float)):
            provider.context.token_expiry_time = expiry
        async with httpx.AsyncClient(auth=provider, timeout=httpx.Timeout(25, read=45),
                                     event_hooks={'request': [restrict_request]},
                                     proxy=normalize_proxy(proxy), trust_env=False) as client:
            async with streamable_http_client(MCP_URL, http_client=client) as (reader, writer, _):
                async with ClientSession(reader, writer) as session:
                    await session.initialize()
                    result = await session.call_tool('who_am_i', arguments={}, read_timeout_seconds=timedelta(seconds=25))
                    # No device query or persistent grant before official identity is verified.
                    candidate = parse_who_am_i(result, account)
                    if on_verified is not None:
                        # A user-visible claim of authorization requires a saved, verified grant.
                        grant = copy.deepcopy(storage.data)
                        tokens = grant.get("tokens") or {}
                        token = tokens.get("access_token")
                        if (not isinstance(token, str) or not token or
                                str(tokens.get("token_type", "Bearer")).casefold() != "bearer"):
                            raise QuotaError("官方授权信息不完整，未保存。")
                        on_verified(candidate, grant)
                        # Optional reads and session termination use the same verified bearer.
                        # Never initiate another OAuth/browser flow after the identity checkpoint.
                        # The existing same-origin HTTP hook also checks these requests.
                        client.auth = None
                        client.headers["Authorization"] = "Bearer " + token
                    quota = candidate
                    if progress:
                        progress("devices")
                    try:
                        devices = await session.call_tool('list_devices', arguments={}, read_timeout_seconds=timedelta(seconds=8))
                        inventory = parse_device_inventory(devices)
                        if inventory is not None:
                            quota.update(device_status={did: row["status"] for did, row in inventory.items()},
                                         device_inventory=inventory, device_status_fetched_at=now_iso())
                    except Exception:
                        # Device status is optional; the verified quota remains valid.
                        pass
                    finally:
                        # SDK v1.30 sends optional session DELETE on context exit. Do
                        # not let its former 45s HTTP read timeout delay the next job.
                        # Identity and list_devices have already used their own limits.
                        client.timeout = httpx.Timeout(3.0)
        return quota, storage.data
    except Exception:
        # A transport cleanup failure does not invalidate who_am_i or an already
        # parsed, authenticated device list. A failed list never populated it.
        if quota is not None:
            return quota, storage.data
        raise
    finally:
        if callback:
            callback.close()


# Bound the complete official query, including token exchange and request cleanup.
# A valid browser callback is receipt, not evidence that authorization was saved.
QUERY_TIMEOUT = 240

async def _bounded_query(*args, **kwargs):
    try:
        return await asyncio.wait_for(_official_query(*args, **kwargs), timeout=QUERY_TIMEOUT)
    except asyncio.TimeoutError:
        raise QuotaError("官方账号核对超时，未确认授权；请稍后重试。") from None


def _find_error(error):
    """Unwrap anyio ExceptionGroup while suppressing unsafe raw server errors."""
    if isinstance(error, QuotaError):
        return error
    for child in getattr(error, 'exceptions', ()):
        found = _find_error(child)
        if found is not None:
            return found
    return None


class QuotaManager:
    """Thread-safe, account-scoped official quota cache and serialized renewal."""
    _refresh_lock = threading.Lock()

    def __init__(self, vault=None, query=None, ttl=TTL, proxy=None, cache_path=None):
        self.vault = NativeVault() if vault is None else vault
        self.query = query
        self.ttl = ttl
        self._lock = threading.RLock()
        self._proxy = normalize_proxy(proxy)
        self._values = {}
        self._errors = {}
        self._last_attempt = {}
        self._cache_path = Path(cache_path) if cache_path else None
        self._load_cache()

    @staticmethod
    def _safe_device_snapshot(result):
        """Allowlist only account-verified device metadata, not login or session data."""
        data=result.get("device_inventory")
        fetched=result.get("device_status_fetched_at")
        if not isinstance(data,dict) or not isinstance(fetched,str) or not fetched or len(fetched)>48:
            return None
        try:datetime.fromisoformat(fetched)
        except (ValueError,TypeError):return None
        uuid_pattern=re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
        def clean(v,limit):
            return "".join(c for c in v if ord(c)>=32 and ord(c)!=127)[:limit] if isinstance(v,str) else ""
        rows={}
        for did,row in data.items():
            if not isinstance(did,str) or not uuid_pattern.fullmatch(did) or not isinstance(row,dict) or row.get("status") not in ("online","offline"):
                return None
            key=did.lower()
            if key in rows:return None
            rows[key]={"name":clean(row.get("name"),100) or "未命名设备",
                       "status":row["status"],"last_seen":clean(row.get("last_seen"),80),
                       "app_version":clean(row.get("app_version"),32)}
        return {"device_inventory":rows,"device_status":{did:row["status"] for did,row in rows.items()},
                "device_status_fetched_at":fetched}

    def _merge_device_snapshot(self, account, result):
        """An unavailable list is not a verified empty list."""
        merged=dict(result)
        for k in ("device_inventory","device_status","device_status_fetched_at","device_inventory_stale"):
            merged.pop(k,None)
        fresh=self._safe_device_snapshot(result)
        if fresh is not None:
            merged.update(fresh,device_inventory_stale=False)
        else:
            old=self._values.get(account)
            prior=self._safe_device_snapshot(old[1]) if old else None
            if prior is not None:
                merged.update(prior,device_inventory_stale=True)
            elif isinstance(result.get("device_status"),dict) and result.get("device_status_fetched_at"):
                # Compatibility for already-tested status-only snapshots.
                merged.update(device_status=dict(result["device_status"]),
                              device_status_fetched_at=result["device_status_fetched_at"])
        return merged

    @staticmethod
    def _safe_cache_entry(account, result):
        """Allowlist quota and last-confirmed device metadata. Never persist OAuth data."""
        if result.get("official_ok") is not True or canonical_email(result.get("account", "")) != account:
            raise QuotaError("缓存账号不匹配")
        pct = result.get("remaining_percent")
        if isinstance(pct, bool) or not isinstance(pct, (int, float)) or not math.isfinite(pct) or not 0 <= pct <= 100:
            raise QuotaError("缓存额度不合法")
        fetched = str(result.get("fetched_at") or "")
        datetime.fromisoformat(fetched)
        entry = {"official_ok": True, "account": account, "account_email": account,
                "remaining_percent": pct, "remaining_pct": pct, "used_pct": 100 - pct,
                "fetched_at": fetched, "source": "Desktop Commander MCP who_am_i",
                "plan": str(result.get("plan") or "")[:40],
                "resets_at": str(result.get("resets_at") or "")[:40]}
        devices=QuotaManager._safe_device_snapshot(result)
        if devices is not None:entry.update(devices,device_inventory_stale=True)
        return entry

    def _load_cache(self):
        if not self._cache_path:
            return
        try:
            raw = json.loads(self._cache_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                return
            for key, value in raw.items():
                try:
                    key = canonical_email(key)
                    entry = self._safe_cache_entry(key, value)
                    # Every recovered record is explicitly historical until freshly verified.
                    self._values[key] = (time.monotonic() - self.ttl - 1, entry)
                except (ValueError, TypeError, AttributeError, QuotaError):
                    continue
        except (OSError, ValueError):
            return

    def _save_cache(self):
        if not self._cache_path:
            return
        clean = {}
        for account, (_, result) in self._values.items():
            try:
                clean[account] = self._safe_cache_entry(account, result)
            except (ValueError, TypeError, QuotaError):
                continue
        tmp = self._cache_path.with_name(self._cache_path.name + ".tmp")
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(json.dumps(clean, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            os.replace(tmp, self._cache_path)
        except OSError:
            # Cache failure never replaces valid live data or a user's grant.
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass

    def set_proxy(self, proxy):
        """Set the HTTP client proxy for subsequent requests, not the browser."""
        value = normalize_proxy(proxy)
        with self._lock:
            if value != self._proxy:
                self._proxy = value
                self._last_attempt.clear()
        # Do not return the URL, which may contain proxy credentials.

    def snapshot(self, account):
        """Nonblocking cache read, safe for frequent UI overview calls."""
        if not account:
            return {'official_ok': False, 'reason': '请先选择账号。', 'auth_required': True}
        try:
            account = canonical_email(account)
        except QuotaError as exc:
            return {'official_ok': False, 'reason': str(exc), 'auth_required': True}
        with self._lock:
            item = self._values.get(account)
            reason, auth_required = self._errors.get(account, ('尚未读取官方额度。', False))
            if item:
                result = dict(item[1])
                if 'device_status' in result:
                    result['device_status'] = dict(result['device_status'])
                if 'device_inventory' in result:
                    result['device_inventory'] = {did: dict(row) for did, row in result['device_inventory'].items()}
                result['stale'] = time.monotonic() - item[0] >= self.ttl or account in self._errors
                if account in self._errors:
                    result.update(reason=reason, auth_required=auth_required)
                return result
            return {'official_ok': False, 'account': account, 'account_email': account, 'reason': reason, 'auth_required': auth_required}

    def due(self, account, min_interval=600):
        """Whether a background attempt is due; stop automatic retries if auth required."""
        if not account:
            return False
        try:
            key = canonical_email(account)
        except QuotaError:
            return False
        with self._lock:
            if self._errors.get(key, ('', False))[1]:
                return False
            # Prevent network polling every overview tick, even after failure.
            return (time.monotonic() - self._last_attempt.get(key, -1e10) >= min_interval
                    and (key not in self._values or time.monotonic() - self._values[key][0] >= self.ttl))

    def _commit_query_result(self, account, result, grant, write_grant=True, strict_cache=True):
        """Only official identity-matched quota and the app's own grant are stored."""
        if canonical_email(result.get("account", "")) != account or result.get("official_ok") is not True:
            raise QuotaError("未能核对官方账号，授权未保存。")
        # Existing refresh adapters may return an identity + quota without
        # fetched_at; the disk cache still independently validates those rows.
        # A newly authorized/early committed official result is always strict.
        if strict_cache:
            self._safe_cache_entry(account, result)
        if write_grant:
            self.vault.write(account, grant)
        with self._lock:
            self._last_attempt[account] = time.monotonic()
            self._values[account] = (time.monotonic(), self._merge_device_snapshot(account,result))
            self._errors.pop(account, None)
            self._save_cache()

    def _early_commit(self, expected, early, result, grant, on_verified, strict_cache=True):
        account = canonical_email(result.get("account", ""))
        if expected is not None and account != expected:
            raise AuthorizationError("系统浏览器登录了另一个账号；未保存该授权。请切换到目标账号后重试。", "wrong_identity")
        self._commit_query_result(account, result, grant, strict_cache=strict_cache)
        early.update(account=account, grant=copy.deepcopy(grant))
        if on_verified is not None:
            # A UI/readback notification is not part of the secure commit.
            # Its failure cannot undo a successfully verified and saved grant.
            try:
                on_verified(account)
            except Exception:
                pass

    def _finish_commit(self, expected, early, result, grant, on_verified, strict_cache=True):
        account = canonical_email(result.get("account", ""))
        if expected is not None and account != expected:
            raise AuthorizationError("系统浏览器登录了另一个账号；未保存该授权。请切换到目标账号后重试。", "wrong_identity")
        if not early:
            self._early_commit(expected, early, result, grant, on_verified, strict_cache=strict_cache)
        else:
            if early["account"] != account:
                raise QuotaError("官方授权账号发生变化，未保存。")
            # Normally identical: only one secure grant write. If an SDK
            # refresh already in flight completed, preserve its same-client
            # rotated grant; never adopt a different OAuth client silently.
            previous=early["grant"]
            if grant != previous and grant.get("client_info") != previous.get("client_info"):
                raise QuotaError("官方授权客户端发生变化，未保存。")
            self._commit_query_result(account, result, grant, write_grant=grant != previous, strict_cache=strict_cache)
        return account

    def refresh(self, account, interactive=False, browser="default", progress=None, on_verified=None):
        """Blocking operation; call from a GUI background worker, never main thread.

        For explicit requests, commit the verified grant/quota before optional
        device synchronization, then finish in the same official session.
        """
        try:
            account = canonical_email(account)
        except QuotaError as exc:
            return {'official_ok': False, 'reason': str(exc), 'auth_required': True}
        if not self._refresh_lock.acquire(blocking=False):
            return {**self.snapshot(account), 'busy': True}
        early = {}
        try:
            with self._lock:
                self._last_attempt[account] = time.monotonic()
                proxy = self._proxy
            try:
                stored = self.vault.read(account)
                try:
                    if self.query is None:
                        options = {"browser": browser} if browser != "default" else {}
                        if progress is not None:
                            options["progress"] = progress
                        if on_verified is not None:
                            options["on_verified"] = lambda result, grant: self._early_commit(account,early,result,grant,on_verified)
                        result, grant = asyncio.run(_bounded_query(account, stored, interactive, proxy=proxy, **options))
                    else:
                        result, grant = asyncio.run(self.query(account, stored, interactive))
                except Exception:
                    # Optional list/transport timeout after the checkpoint cannot
                    # turn an already saved matching authorization into a failure.
                    if early:
                        return self.snapshot(account)
                    raise
                self._finish_commit(account,early,result,grant,on_verified,strict_cache=on_verified is not None)
            except Exception as exc:
                safe = _find_error(exc)
                reason = str(safe) if safe else '官方额度暂时无法读取，请稍后重试或检查网络。'
                with self._lock:
                    self._errors[account] = (reason, isinstance(safe, ReauthorizationNeeded))
            return self.snapshot(account)
        finally:
            self._refresh_lock.release()

    def authorize_new(self, browser="default", expected_email=None, progress=None, on_verified=None, open_url=None, cancel=None):
        """Explicit official authorization; optionally pin the requested identity.

        open_url 可替换默认的系统浏览器打开步骤（批量自动登录用），仍沿用同一套
        PKCE、回环回调、who_am_i 身份核对与加密存储；cancel 用于手动批量授权时
        响应用户停止请求。
        """
        if not self._refresh_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有授权或刷新正在进行"}
        early = {}
        try:
            with self._lock:
                proxy = self._proxy
            expected = canonical_email(expected_email) if expected_email is not None else None
            try:
                if self.query is None:
                    options = {"browser": browser} if browser != "default" else {}
                    if open_url is not None:
                        options["open_url"] = open_url
                    if cancel is not None:
                        options["cancel"] = cancel
                    if progress is not None:
                        options["progress"] = progress
                    if on_verified is not None:
                        options["on_verified"] = lambda result, grant: self._early_commit(expected,early,result,grant,on_verified)
                    result, grant = asyncio.run(_bounded_query(expected, None, True, proxy=proxy, **options))
                else:
                    result, grant = asyncio.run(self.query(expected, None, True))
            except Exception:
                if early:
                    return {"ok": True, "email": early["account"]}
                raise
            account = self._finish_commit(expected,early,result,grant,on_verified)
            return {"ok": True, "email": account}
        except Exception as exc:
            safe = _find_error(exc)
            result = {"ok": False, "error": str(safe) if safe else "RDC 授权未完成，请重新授权"}
            code = getattr(safe, "code", "")
            if isinstance(code, str) and code:
                result["code"] = code
            return result
        finally:
            self._refresh_lock.release()

    def forget(self, account):
        """Delete only RDC Tools' own local grant, not the user's remote device."""
        account = canonical_email(account)
        if not self._refresh_lock.acquire(blocking=False):
            raise QuotaError('正在查询额度，请稍后重试。')
        try:
            self.vault.delete(account)
            with self._lock:
                self._values.pop(account, None)
                self._last_attempt.pop(account, None)
                self._errors[account] = ('已删除此应用的本地额度授权。', True)
                self._save_cache()
        finally:
            self._refresh_lock.release()
