# -*- coding: utf-8 -*-
"""邮箱+密码自动登录并完成官方 OAuth 授权（B 路线）。

只支持使用邮箱和密码登录的 RDC 账号：遇到 Google 登录、验证码、邮箱验证或
二次验证时立即停止并返回明确错误码，交由调用方暂停整批或改用手动授权。

安全约束：
- 密码只存在于本次调用的内存参数里，不写入任何文件、日志、状态或错误文本；
- 每个账号使用全新的临时浏览器配置，结束后删除，不触碰用户日常浏览器；
- 只允许官方 Desktop Commander 域名和本工具的本地回环回调地址。
"""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qs, quote, urlsplit

from rdc_quota import AuthorizationError

CALLBACK_PATH = "/rdc-quota/oauth/callback"
APPROVE_URL = "https://auth.desktopcommander.app/approve"
DEFAULT_TIMEOUT = 120.0
POLL_INTERVAL = 0.4
SUBMIT_TIMEOUT = 30.0
CONSENT_FOCUS_TIMEOUT = 15.0
# 登录后页面可能先跳到 /add-device：给页面一点时间自行完成（有在线设备时会自动跳回），
# 之后仍停留则改走同一 OAuth 会话的 /approve 页完成授权。
ADD_DEVICE_WAIT = 3.0
OFFICIAL_HOSTS = {"mcp.desktopcommander.app", "auth.desktopcommander.app", "desktopcommander.app"}

# 读取当前页面状态：只返回结构化的少量文本与控件信息，不包含输入框的值。
PAGE_STATE_JS = r"""(function(){
  function shown(el){
    try{
      var style=window.getComputedStyle(el);
      if(style && (style.display==='none'||style.visibility==='hidden'||style.opacity==='0')) return false;
      var r=el.getBoundingClientRect();
      return r.width>0&&r.height>0;
    }catch(e){ return true; }
  }
  var text='';
  try { text = document.body ? (document.body.innerText || '') : ''; } catch(e) {}
  var buttons=[];
  try {
    var nodes = document.querySelectorAll('button,[role="button"],a[role="button"],input[type="submit"]');
    for (var i=0;i<nodes.length && i<40;i++){
      var el=nodes[i];
      if (!shown(el)) continue;
      var label=((el.innerText||el.value||'')+'').trim().slice(0,80);
      if (!label) continue;
      var disabled = !!el.disabled || el.getAttribute('aria-disabled')==='true';
      buttons.push({text:label, disabled:disabled});
    }
  } catch(e) {}
  var hasEmail=false, hasPassword=false;
  try {
    var ee=document.querySelector('input[type="email"],input[autocomplete="username"]');
    var pe=document.querySelector('input[type="password"]');
    hasEmail=!!(ee&&shown(ee));
    hasPassword=!!(pe&&shown(pe));
  } catch(e) {}
  return JSON.stringify({
    url: String(location.href||''),
    text: text.slice(0, 4000),
    buttons: buttons,
    email: hasEmail,
    pw: hasPassword,
    focus: !!document.hasFocus(),
    visible: document.visibilityState
  });
})()"""

CLICK_JS = r"""(function(label, mode){
  function shown(el){
    try{
      var style=window.getComputedStyle(el);
      if(style && (style.display==='none'||style.visibility==='hidden'||style.opacity==='0')) return false;
      var r=el.getBoundingClientRect();
      return r.width>0&&r.height>0;
    }catch(e){ return true; }
  }
  label=String(label).toLowerCase();
  var nodes=document.querySelectorAll('button,[role="button"],a[role="button"],input[type="submit"]');
  for (var i=0;i<nodes.length;i++){
    var el=nodes[i];
    if (!shown(el)) continue;
    var text=((el.innerText||el.value||'')+'').trim().toLowerCase();
    if (!text) continue;
    if (el.disabled || el.getAttribute('aria-disabled')==='true') continue;
    var hit = mode==='exact' ? text===label : mode==='prefix' ? text.indexOf(label)===0 : text.indexOf(label)>=0;
    if (hit) { el.click(); return true; }
  }
  return false;
})(%s, %s)"""

FILL_SUBMIT_JS = r"""(function(email,password){
  var e=document.querySelector('input[type="email"],input[autocomplete="username"]');
  var p=document.querySelector('input[type="password"]');
  if (!e || !p) return false;
  if (e.offsetParent===null && getComputedStyle(e).position!=='fixed') return false;
  function set(el,v){
    try {
      var proto = el.tagName==='TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
      var d = Object.getOwnPropertyDescriptor(proto,'value');
      if (d && d.set) d.set.call(el,v); else el.value=v;
    } catch(err) { el.value=v; }
    el.dispatchEvent(new Event('input',{bubbles:true}));
    el.dispatchEvent(new Event('change',{bubbles:true}));
  }
  set(e,email); set(p,password);
  var form=e.form || document.querySelector('form');
  var btn=form ? form.querySelector('button[type="submit"],input[type="submit"]') : null;
  if (!btn){
    var all=document.querySelectorAll('button');
    for (var i=0;i<all.length;i++){
      var t=(all[i].innerText||'').trim().toLowerCase();
      if (t==='sign in'||t==='log in'||t==='sign in with password'){ btn=all[i]; break; }
    }
  }
  if (btn && !btn.disabled){ btn.click(); return true; }
  if (form && form.requestSubmit){ form.requestSubmit(); return true; }
  return false;
})(%s, %s)"""


def _js(value) -> str:
    return json.dumps(value, ensure_ascii=True)


class PasswordLoginDriver:
    """用独立临时浏览器打开授权 URL，完成邮箱密码登录与授权同意。

    只返回成功或抛出 ``AuthorizationError``（带安全错误码）。不持有任何
    跨次调用的密码；浏览器实例在每次授权结束后关闭并清理。
    """

    def __init__(self, browser: str = "auto", session_factory=None,
                 timeout: float = DEFAULT_TIMEOUT, poll: float = POLL_INTERVAL,
                 on_state=None, cancel_event=None):
        self.browser = browser
        self._factory = session_factory
        self.timeout = timeout
        self.poll = poll
        self.on_state = on_state
        self.cancel_event = cancel_event

    # ------------------------------------------------------------ 对外入口

    def open_and_authorize(self, authorization_url: str, email: str, password: str) -> bool:
        if not self._official_authorization_url(authorization_url):
            raise AuthorizationError("授权地址异常，已停止。", "invalid_url")
        if not isinstance(email, str) or not email.strip() or not isinstance(password, str) or not password:
            raise AuthorizationError("账号或密码为空。", "bad_input")
        session = self._new_session()
        try:
            try:
                session.start()
            except Exception:
                raise AuthorizationError("无法启动自动登录浏览器，请确认已安装 Chrome 或 Edge。", "browser_error") from None
            try:
                session.navigate(authorization_url)
            except Exception:
                raise AuthorizationError("无法打开官方授权页面。", "browser_error") from None
            self._state("opening")
            self._loop(session, email, password)
            return True
        finally:
            try:
                session.close()
            except Exception:
                pass

    # ------------------------------------------------------------ 内部实现

    def _new_session(self):
        if self._factory is not None:
            return self._factory()
        from rdc_browser_cdp import BrowserSession
        return BrowserSession(self.browser)

    def _state(self, phase: str) -> None:
        if self.on_state is not None:
            try:
                self.on_state(phase)
            except Exception:
                pass

    @staticmethod
    def _official_authorization_url(url: str) -> bool:
        try:
            parsed = urlsplit(url)
        except ValueError:
            return False
        if parsed.scheme != "https" or parsed.hostname != "mcp.desktopcommander.app" or parsed.path != "/authorize":
            return False
        if not parsed.query:
            return False
        # 回调必须是本机回环地址，不把授权码带往外部主机。
        from urllib.parse import parse_qs
        values = parse_qs(parsed.query)
        redirect = (values.get("redirect_uri") or [""])[0]
        try:
            target = urlsplit(redirect)
        except ValueError:
            return False
        return target.scheme == "http" and target.hostname in ("127.0.0.1", "localhost") and target.path == CALLBACK_PATH

    @staticmethod
    def _is_callback(url: str) -> bool:
        try:
            parsed = urlsplit(url)
        except ValueError:
            return False
        return (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")
                and parsed.path == CALLBACK_PATH)

    @staticmethod
    def _official_session_id(url: str) -> str:
        """从官方页面地址中读取 OAuth 会话标识；非官方域名一律忽略。"""
        try:
            parsed = urlsplit(url)
        except ValueError:
            return ""
        if parsed.scheme != "https" or parsed.hostname not in OFFICIAL_HOSTS:
            return ""
        values = parse_qs(parsed.query).get("session_id") or [""]
        sid = values[0]
        if 1 <= len(sid) <= 128 and all(c.isalnum() or c in "-_" for c in sid):
            return sid
        return ""

    @staticmethod
    def _is_add_device(url: str) -> bool:
        try:
            parsed = urlsplit(url)
        except ValueError:
            return False
        return (parsed.scheme == "https" and parsed.hostname in OFFICIAL_HOSTS
                and parsed.path.rstrip("/") == "/add-device")

    @staticmethod
    def _read_state(session) -> dict:
        raw = session.evaluate(PAGE_STATE_JS)
        if isinstance(raw, str):
            data = json.loads(raw)
        elif isinstance(raw, dict):
            data = raw
        else:
            raise ValueError("invalid page state")
        if not isinstance(data, dict) or not isinstance(data.get("url"), str):
            raise ValueError("invalid page state")
        return data

    @staticmethod
    def _button(buttons, exact=None, prefix=None, contains=None, include_disabled=False):
        for item in buttons or []:
            text = str((item or {}).get("text") or "").strip().lower()
            if not text:
                continue
            if exact is not None and text != exact:
                continue
            if prefix is not None and not text.startswith(prefix):
                continue
            if contains is not None and contains not in text:
                continue
            if not include_disabled and (item or {}).get("disabled"):
                continue
            return item
        return None

    @staticmethod
    def _find_button(buttons, label: str, include_disabled=False):
        """优先完全匹配按钮文案，找不到再按前缀匹配，容忍按钮附带箭头等后缀。"""
        item = PasswordLoginDriver._button(buttons, exact=label, include_disabled=include_disabled)
        if item is None:
            item = PasswordLoginDriver._button(buttons, prefix=label, include_disabled=include_disabled)
        return item

    def _click(self, session, label: str, mode: str = "exact") -> bool:
        expression = CLICK_JS % (_js(label), _js(mode))
        try:
            return bool(session.evaluate(expression))
        except Exception:
            return False

    def _fill_and_submit(self, session, email: str, password: str) -> bool:
        expression = FILL_SUBMIT_JS % (_js(email), _js(password))
        try:
            return bool(session.evaluate(expression))
        except Exception:
            return False

    @staticmethod
    def _looks_like_bad_password(low: str) -> bool:
        return any(marker in low for marker in (
            "invalid login credentials", "invalid credentials", "incorrect password", "wrong password",
            "invalid email or password", "email or password is incorrect", "failed to sign in",
            "invalid_grant", "user not found", "authentication failed",
        ))

    @staticmethod
    def _looks_like_verification(low: str) -> bool:
        return any(marker in low for marker in (
            "captcha", "verify you are human", "verification code", "two-factor", "two factor",
            "2fa", "authenticator", "confirm your email", "email not confirmed", "check your email",
            "verify your email", "one-time code", "security code", "enter the code",
            "verify your identity", "additional verification",
        ))

    @staticmethod
    def _looks_like_rate_limited(low: str) -> bool:
        return any(marker in low for marker in (
            "too many requests", "rate limit", "too many attempts", "try again later",
        ))

    @staticmethod
    def _looks_like_session_error(low: str) -> bool:
        return any(marker in low for marker in (
            "can't complete this connection", "cannot complete this connection",
            "this connection request is no longer valid", "start the connection again",
            "approval link is missing its session",
        ))

    def _loop(self, session, email: str, password: str) -> None:
        deadline = time.monotonic() + self.timeout
        submit_time: float | None = None
        consent_wait_start: float | None = None
        add_device_since: float | None = None
        add_device_redirected = False
        read_failures = 0
        while time.monotonic() < deadline:
            if self.cancel_event is not None and self.cancel_event.is_set():
                raise AuthorizationError("批量授权已停止。", "cancelled")
            try:
                state = self._read_state(session)
                read_failures = 0
            except Exception:
                # 页面跳转或刷新的一瞬间执行上下文会短暂失效，允许连续重试几次。
                read_failures += 1
                if read_failures >= 10:
                    raise AuthorizationError("浏览器页面暂时无法读取。", "browser_error") from None
                time.sleep(self.poll)
                continue
            url = state["url"]
            if self._is_callback(url):
                self._state("done")
                return
            low = str(state.get("text") or "").lower()
            buttons = state.get("buttons") or []

            # 1) 只提供 Google 登录的入口：明确不支持
            if (not state.get("pw")
                    and self._find_button(buttons, "continue with google", include_disabled=True)
                    and not self._find_button(buttons, "continue with email", include_disabled=True)):
                raise AuthorizationError("该账号入口仅提供 Google 登录，当前不支持。", "unsupported_google")

            # 2) 欢迎页 → 选择邮箱登录
            if not state.get("pw") and self._find_button(buttons, "continue with email"):
                if (self._click(session, "Continue with email")
                        or self._click(session, "Continue with email", "prefix")):
                    self._state("logging_in")
                    time.sleep(self.poll)
                    continue

            # 3) 邮箱 + 密码表单
            if state.get("email") and state.get("pw"):
                if submit_time is None:
                    if self._fill_and_submit(session, email, password):
                        submit_time = time.monotonic()
                        self._state("logging_in")
                    time.sleep(self.poll)
                    continue
                if self._looks_like_verification(low):
                    raise AuthorizationError("该账号需要邮箱验证或二次验证，请改用备用手动授权。", "needs_user")
                if self._looks_like_bad_password(low):
                    raise AuthorizationError("账号或密码不正确，未完成授权。", "bad_password")
                if self._looks_like_rate_limited(low):
                    raise AuthorizationError("登录尝试过于频繁，已暂停；请稍后再试。", "rate_limited")
                if time.monotonic() - submit_time > SUBMIT_TIMEOUT:
                    if any(m in low for m in ("invalid", "incorrect", "not found", "credentials", "mismatch", "failed")):
                        raise AuthorizationError("账号或密码不正确，未完成授权。", "bad_password")
                    raise AuthorizationError("登录未完成，请检查账号密码或稍后重试。", "timeout")
                time.sleep(self.poll)
                continue

            # 3.5) 登录后官方可能先跳到“添加设备”引导页（MCP 接入流程）：
            #      账号有在线设备时页面会自行完成授权并跳回回调；没有在线设备时
            #      页面会停在安装步骤。此时带着同一 session_id 转到官方 /approve
            #      页面（桌面流程等使用的授权完成入口）即可继续，无需安装设备。
            if self._is_add_device(url):
                if add_device_since is None:
                    add_device_since = time.monotonic()
                if time.monotonic() - add_device_since < ADD_DEVICE_WAIT:
                    time.sleep(self.poll)
                    continue
                if add_device_redirected:
                    raise AuthorizationError("授权流程未能从“添加设备”页继续，请重新发起。", "session_invalid")
                sid = self._official_session_id(url)
                if not sid:
                    raise AuthorizationError("授权会话已失效，请重新发起批量授权。", "session_invalid")
                add_device_redirected = True
                self._state("consenting")
                try:
                    session.navigate(APPROVE_URL + "?session_id=" + quote(sid, safe=""))
                except Exception:
                    raise AuthorizationError("无法打开官方授权确认页。", "browser_error") from None
                time.sleep(self.poll)
                continue
            add_device_since = None

            # 4) 授权同意页（Connect an app / Allow）
            allow = self._find_button(buttons, "allow", include_disabled=True)
            if allow is not None:
                if not allow.get("disabled"):
                    if self._click(session, "Allow") or self._click(session, "Allow", "prefix"):
                        consent_wait_start = None
                        self._state("consenting")
                        time.sleep(self.poll)
                        continue
                # 官方页要求窗口可见且有焦点后 Allow 才可点：主动把窗口置前并重试
                if consent_wait_start is None:
                    consent_wait_start = time.monotonic()
                try:
                    session.bring_to_front()
                except Exception:
                    pass
                if time.monotonic() - consent_wait_start > CONSENT_FOCUS_TIMEOUT:
                    raise AuthorizationError("同意授权页需要浏览器处于前台，未能自动点击 Allow，请改用备用手动授权。", "needs_user")
                time.sleep(self.poll)
                continue
            consent_wait_start = None

            # 5) 新账号欢迎页 “Continue to …”（不勾选营销邮件）
            if self._button(buttons, prefix="continue to "):
                if self._click(session, "continue to ", "prefix"):
                    time.sleep(self.poll)
                    continue

            # 6) 明确的异常/需要人工状态
            if self._looks_like_verification(low):
                raise AuthorizationError("该账号需要验证码、邮箱验证或二次验证，请改用备用手动授权。", "needs_user")
            if self._looks_like_rate_limited(low):
                raise AuthorizationError("官方站点限制了尝试频率，已暂停；请稍后再试。", "rate_limited")
            if self._looks_like_session_error(low):
                raise AuthorizationError("授权会话已失效，请重新发起批量授权。", "session_invalid")

            # 7) 仍在加载或跳转中
            time.sleep(self.poll)
        raise AuthorizationError("等待浏览器完成授权超时。", "timeout")
