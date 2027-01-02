"""Explicit macOS accessibility reader for the marked, foreground GPT tab.

The app requests normal macOS Accessibility consent. It reads only bounded
visible labels in the selected browser window, never cookies, profiles,
passwords, page scripts, network APIs, clipboard, or other tabs.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
import sys
import time
from urllib.parse import urlsplit

from rdc_gpt_bridge import GPT_ACCOUNT_URL, GPT_URL, validated_identity, validated_emails

BUNDLE_IDS = {"chrome": "com.google.Chrome", "msedge": "com.microsoft.edgemac"}
ACCOUNT_PATH = urlsplit(GPT_ACCOUNT_URL).path
DETAIL_PATH = urlsplit(GPT_URL).path
EMAIL = re.compile(r"^[A-Za-z0-9.!#$%&'*+?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")
MARKER = re.compile(r"^[A-Za-z0-9_-]{24}$")
ACCOUNT = {"account", "账户", "帐户", "账号", "帳戶", "帳號"}
EMAIL_LABELS = {"email", "email address", "电子邮件", "电子邮箱", "邮箱", "电子邮件地址", "電郵", "電子郵件", "電子郵件地址", "電子信箱"}
EMAIL_DESCRIPTIONS = {"the email address associated with your account", "the email address linked to your account", "与你的账户关联的电子邮箱地址", "你的账号关联的电子邮件地址", "與你的帳戶連結的電子郵件地址"}
WORKSPACE = {"current workspace", "当前工作区", "目前工作區", "當前工作區"}
START = {"connected accounts", "已连接的账户", "已连接的帐户", "已连接的账号", "已连接账户", "已连接帐户", "已连接账号", "已連結的帳戶", "已連接的帳戶"}
END = {"connect another account", "连接另一个账户", "连接另一个帐户", "连接另一个账号", "連結其他帳戶", "連接另一個帳戶"}
ADDRESS = {"address and search bar", "address and search field", "search or enter address", "search or enter website name", "search or enter url", "地址和搜索栏", "地址栏和搜索栏", "地址和搜索框", "地址栏", "搜索或输入网址", "搜索或输入地址", "搜尋或輸入網址", "網址和搜尋列", "網址列"}
ADDRESS_IDS = {"omnibox", "addresseditbox", "urlbar-input", "urlbar", "address_bar"}
READ_ROLES = {"AXStaticText", "AXHeading", "AXButton", "AXLink", "AXGroup", "AXListItem", "AXRow"}
VALUE_ROLES = {"AXStaticText", "AXHeading", "AXButton", "AXLink"}
SKIP_ROLES = {"AXTextField", "AXTextArea", "AXSecureTextField", "AXComboBox", "AXSearchField", "AXMenu", "AXMenuBar", "AXMenuItem", "AXPopover", "AXLandmarkNavigation", "AXNavigation"}


def supported():
    if sys.platform != "darwin":
        return False
    try:
        import ApplicationServices as ax
        import AppKit
        import Quartz
        return all(hasattr(ax, name) for name in (
            "AXIsProcessTrusted", "AXIsProcessTrustedWithOptions",
            "AXUIElementCreateApplication", "AXUIElementCopyAttributeValue",
            "AXUIElementSetAttributeValue", "AXUIElementPerformAction",
            "AXUIElementSetMessagingTimeout"))
    except ImportError:
        return False


def permission(prompt=False):
    if not supported():
        return False
    import ApplicationServices as ax
    try:
        if prompt:
            return bool(ax.AXIsProcessTrustedWithOptions({ax.kAXTrustedCheckOptionPrompt: True}))
        return bool(ax.AXIsProcessTrusted())
    except Exception:
        return False


def installed():
    """LaunchServices registration; not browser profile inspection."""
    if sys.platform != "darwin":
        return {}
    from pathlib import Path
    try:
        from AppKit import NSWorkspace
        ws = NSWorkspace.sharedWorkspace()
        out = {}
        for key, bid in BUNDLE_IDS.items():
            url = ws.URLForApplicationWithBundleIdentifier_(bid)
            if url:
                p = Path(str(url.path()))
                if p.is_dir():
                    out[key] = p
        return out
    except Exception:
        return {}


def marker_url(path, flow):
    if path not in (ACCOUNT_PATH, DETAIL_PATH) or not MARKER.fullmatch(flow):
        raise ValueError("invalid page")
    return "https://chatgpt.com" + path + "#rdc-tools-import=" + flow


def expected_url(value, path, flow):
    if not isinstance(value, str) or len(value) > 4096 or not MARKER.fullmatch(flow):
        return False
    if value.startswith("chatgpt.com/"):
        value = "https://" + value
    try:
        u = urlsplit(value)
        return (u.scheme == "https" and u.hostname == "chatgpt.com"
                and u.port in (None, 443) and u.username is None and u.password is None
                and u.path.rstrip("/") == path and not u.query
                and u.fragment == "rdc-tools-import=" + flow)
    except ValueError:
        return False


@dataclass(frozen=True)
class Label:
    text: str
    atomic: bool = True


def normalize(s):
    return " ".join(s.split()).strip()


def rows(labels, atomic_only=False):
    out = []
    for label in labels:
        if atomic_only and not label.atomic:
            continue
        value = normalize(label.text)
        if not value or len(value) > 1024:
            continue
        if out and out[-1].text.casefold() == value.casefold():
            if label.atomic and not out[-1].atomic:
                out[-1] = Label(value, True)
            continue
        out.append(Label(value, label.atomic))
    return out


def parse_identity(labels):
    values = [row.text for row in rows(labels, atomic_only=True)]
    folded = [v.casefold() for v in values]
    emails = [i for i, v in enumerate(folded) if v in EMAIL_LABELS]
    if len(emails) != 1 or not any(v in ACCOUNT for v in folded[:emails[0]]):
        return None
    at = emails[0] + 1
    if at < len(values) and folded[at] in EMAIL_DESCRIPTIONS:
        at += 1
    if at >= len(values) or len(values[at]) > 254 or not EMAIL.fullmatch(values[at]):
        return None
    # Reject two distinct consecutive email values (ambiguous row).
    if at + 1 < len(values) and EMAIL.fullmatch(values[at+1]) and values[at+1].casefold() != folded[at]:
        return None
    scopes = [i for i, v in enumerate(folded) if v in WORKSPACE]
    if len(scopes) > 1:
        return None
    workspace = ""
    if scopes:
        j = scopes[0] + 1
        if j >= len(values) or not at < scopes[0] or len(values[j]) > 64 or EMAIL.fullmatch(values[j]) or folded[j] in WORKSPACE | EMAIL_LABELS:
            return None
        workspace = values[j]
    try:
        return validated_identity({"email": values[at], "workspace": workspace, "workspace_visible": bool(workspace)})
    except ValueError:
        return None


def parse_accounts(labels):
    values = rows(labels)
    folded = [v.text.casefold() for v in values]
    begins = [i for i, v in enumerate(folded) if v in START]
    ends = [i for i, v in enumerate(folded) if v in END]
    if len(begins) != 1 or len(ends) != 1 or begins[0] >= ends[0] or "remote desktop commander" not in folded[:begins[0]]:
        return None
    emails, hints = [], []
    for row in values[begins[0]+1:ends[0]]:
        value = row.text.casefold()
        if "@" not in value:
            continue
        if row.atomic and len(value) <= 254 and EMAIL.fullmatch(value) and not re.search(r"[a-z0-9](?:Primary|Personal)$", row.text):
            # Preserve original email boundaries; do not split aggregate labels.
            if value not in emails:
                emails.append(value)
        else:
            hints.append(value)
        if len(emails) > 100 or len(hints) > 300:
            return None
    if not emails:
        return None
    for hint in hints:
        if not any(re.search(r"(?<![a-z0-9.!#$%&'*+?^_{|}~-])" + re.escape(e) +
                             r"(?=$|[^a-z0-9.-]|primary|personal)", hint) for e in emails):
            return None
    try:
        return validated_emails(emails)
    except ValueError:
        return None


class ReadError(Exception):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


@dataclass
class Target:
    pid: int
    window: object
    tab: object
    address: object
    document: object


class AXDriver:
    """Only the selected marked tab is traversed. All operations are bounded."""
    def __init__(self, browser, cancelled, deadline):
        import ApplicationServices as ax
        import AppKit
        import Quartz
        import CoreFoundation
        self.ax, self.appkit, self.quartz, self.cf = ax, AppKit, Quartz, CoreFoundation
        self.browser, self.cancelled, self.deadline = browser, cancelled, deadline
        self.app = None
        self.enhanced = None
        self.enhanced_app = None
        self.ax.AXUIElementSetMessagingTimeout(self.ax.AXUIElementCreateSystemWide(), .5)

    def close(self):
        try:
            if self.enhanced is not None and self.app is not None:
                self.ax.AXUIElementSetAttributeValue(self.enhanced_app, "AXEnhancedUserInterface", self.enhanced)
        finally:
            self.ax.AXUIElementSetMessagingTimeout(self.ax.AXUIElementCreateSystemWide(), 0)

    def check(self):
        if self.cancelled.is_set():
            raise ReadError("cancelled")
        if time.monotonic() >= self.deadline:
            raise ReadError("timeout")

    def get(self, node, attr):
        self.check()
        try:
            err, value = self.ax.AXUIElementCopyAttributeValue(node, attr, None)
            return value if err == 0 else None
        except (TypeError, ValueError):
            return None

    def string(self, node, attr):
        v = self.get(node, attr)
        if isinstance(v, str):
            return v
        if v is not None and hasattr(v, "absoluteString"):
            return str(v.absoluteString())
        return ""

    def children(self, node):
        return list(self.get(node, "AXChildren") or ())

    def eq(self, a, b):
        return a is not None and b is not None and bool(self.cf.CFEqual(a, b))

    def front(self):
        self.check()
        app = self.appkit.NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None or str(app.bundleIdentifier()) != BUNDLE_IDS[self.browser]:
            return None
        return int(app.processIdentifier())

    def same(self, a, b):
        return a.pid == b.pid and self.eq(a.window, b.window) and self.eq(a.tab, b.tab)

    def target(self, path, flow, identity=None):
        pid = self.front()
        if not pid:
            if identity is not None: raise ReadError("changed")
            return None
        if identity is not None and pid != identity.pid: raise ReadError("changed")
        app = self.ax.AXUIElementCreateApplication(pid)
        self.app = app
        window = self.get(app, "AXFocusedWindow")
        if window is None:
            return None
        if identity is not None and not self.eq(window, identity.window): raise ReadError("changed")
        stack = [(window, False)]
        addresses, docs, tabs = [], [], []
        seen = 0
        while stack:
            node, in_tabs = stack.pop()
            seen += 1
            if seen > 900:
                return None
            role = self.string(node, "AXRole")
            if self.get(node, "AXHidden") == True:
                continue
            if role == "AXWebArea":
                # Chromium exposes the address autocomplete as a distinct
                # browser-owned web area. It is not a tab document. Never
                # traverse it, and reject any other extra document.
                if self.string(node, "AXURL") not in (
                    "chrome://omnibox-popup.top-chrome/", "edge://omnibox-popup.top-chrome/"):
                    docs.append(node)
                continue
            if role in SKIP_ROLES and role != "AXTextField":
                continue
            if role == "AXTabGroup":
                in_tabs = True
                tabs.extend(t for t in (self.get(node, "AXSelectedChildren") or ()) if self.string(t,"AXRole") in {"AXRadioButton","AXTab","AXButton"})
            if role in {"AXRadioButton", "AXTab", "AXButton"}:
                is_tab = in_tabs or self.string(node, "AXSubrole") == "AXTabButton" or self.string(node, "AXRoleDescription").casefold() in {"tab", "标签页", "分頁"}
                if is_tab and (self.get(node, "AXSelected") == True or self.get(node, "AXValue") in (1, "1")):
                    tabs.append(node)
            if role == "AXTextField":
                ident = self.string(node, "AXIdentifier").casefold()
                names = {self.string(node, a).casefold() for a in ("AXTitle", "AXDescription", "AXHelp")}
                if ident in ADDRESS_IDS or names & ADDRESS:
                    if expected_url(self.string(node, "AXValue"), path, flow):
                        addresses.append(node)
                continue
            if len(stack) > 900:
                return None
            stack.extend((child, in_tabs) for child in reversed(self.children(node)))
        unique_tabs = []
        for tab in tabs:
            if not any(self.eq(tab, old) for old in unique_tabs):
                unique_tabs.append(tab)
        if identity is not None and len(unique_tabs)==1 and not self.eq(unique_tabs[0],identity.tab): raise ReadError("changed")
        if len(addresses) != 1 or len(unique_tabs) != 1 or len(docs) != 1:
            # Chromium can lazily expose the web accessibility tree. Enable
            # the application's accessibility interface only for this request,
            # and only once the explicit marked address is proved.
            if len(addresses) == 1 and not docs and self.enhanced is None:
                old = self.get(app, "AXEnhancedUserInterface")
                if old is not None and not bool(old):
                    if self.ax.AXUIElementSetAttributeValue(app, "AXEnhancedUserInterface", True) == 0:
                        self.enhanced = old
                        self.enhanced_app = app
            return None
        doc = docs[0]
        doc_url = self.string(doc, "AXURL")
        if doc_url and not expected_url(doc_url, path, flow):
            # Chromium may expose the document URL without the fragment. The
            # explicitly selected address must still contain the exact marker;
            # the document must prove the same official origin and path.
            base = marker_url(path,flow).split("#",1)[0]
            if doc_url not in (base, base+"/"):
                return None
        target = Target(pid, window, unique_tabs[0], addresses[0], doc)
        if identity is not None and not self.same(target, identity):
            return None
        return target if self.front() == pid else None

    def labels(self, target, path, flow):
        fresh = self.target(path, flow, target)
        if fresh is None:
            return None
        stack = [fresh.document]
        out, seen = [], 0
        while stack:
            node = stack.pop()
            seen += 1
            if seen > 6000 or len(stack) > 6000:
                return None
            role = self.string(node, "AXRole")
            if role in SKIP_ROLES or role == "AXWebArea" and not self.eq(node, fresh.document):
                continue
            if self.get(node, "AXHidden") == True:
                continue
            children = self.children(node)
            if role in READ_ROLES:
                atomic = not children and role in VALUE_ROLES
                # AXStaticText's Value represents visible text, not an edit.
                attrs = ("AXValue", "AXTitle", "AXDescription") if role == "AXStaticText" else ("AXTitle", "AXDescription")
                label = next((v for attr in attrs if (v := self.string(node, attr))), "")
                if label:
                    out.append(Label(label, atomic))
            stack.extend(reversed(children))
        return out if self.target(path, flow, target) is not None else None

    def navigate(self, target, src, dst, flow):
        fresh = self.target(src, flow, target)
        if fresh is None or self.front() != target.pid:
            return False
        addr = fresh.address
        new_url = marker_url(dst, flow)
        if self.ax.AXUIElementSetAttributeValue(addr, "AXFocused", True) != 0:
            return False
        if self.front() != target.pid or not self.eq(self.get(self.app, "AXFocusedUIElement"), addr):
            return False
        if self.ax.AXUIElementSetAttributeValue(addr, "AXValue", new_url) != 0:
            return False
        if self.front() != target.pid or not self.eq(self.get(self.app, "AXFocusedUIElement"), addr) or self.string(addr, "AXValue") != new_url:
            return False
        self.check()
        # Chromium's AXConfirm can report success yet leave the omnibox
        # autocomplete open and never commit navigation (confirmed on both
        # hosted Mac architectures). A Return directed to the proven browser
        # PID commits the edited address without global key injection.
        if self.front() != target.pid or not self.eq(self.get(self.app, "AXFocusedWindow"), target.window) or not self.eq(self.get(self.app, "AXFocusedUIElement"), addr) or self.string(addr, "AXValue") != new_url:
            return False
        self.check()
        for down in (True, False):
            event = self.quartz.CGEventCreateKeyboardEvent(None, 36, down)
            if event is None:
                return False
            self.quartz.CGEventPostToPid(target.pid, event)
        return True


def run_flow(driver, flow, cancelled, deadline, browser, *, phase=lambda _: None, now=time.monotonic, sleep=time.sleep):
    """Platform-independent protocol: two stable snapshots, same tab, identity recheck."""
    def check():
        if cancelled.is_set():
            raise ReadError("cancelled")
        if now() >= deadline:
            raise ReadError("timeout")

    def wait(path, identity=None, seconds=20):
        end = min(deadline, now()+seconds)
        while now() < end:
            check()
            candidate = driver.target(path, flow, identity)
            if candidate is not None:
                return candidate
            sleep(.25)
        return None

    def stable(target, path, parser, seconds=12):
        end = min(deadline, now()+seconds)
        prior = None
        while now() < end:
            check()
            labels = driver.labels(target, path, flow)
            value = parser(labels) if labels is not None else None
            if value is not None and prior == value:
                return value
            prior = value
            sleep(.30)
        return None

    try:
        phase("waiting")
        target = wait(ACCOUNT_PATH)
        if target is None:
            raise ReadError("tab-or-url")
        phase("reading")
        before = stable(target, ACCOUNT_PATH, parse_identity)
        if before is None:
            raise ReadError("identity")
        check()
        if not driver.navigate(target, ACCOUNT_PATH, DETAIL_PATH, flow):
            raise ReadError("navigation")
        detail = wait(DETAIL_PATH, target)
        if detail is None:
            raise ReadError("detail-tab")
        accounts = stable(target, DETAIL_PATH, parse_accounts)
        check()
        if not driver.navigate(target, DETAIL_PATH, ACCOUNT_PATH, flow):
            raise ReadError("navigation-back")
        if wait(ACCOUNT_PATH, target) is None:
            raise ReadError("account-tab")
        after = stable(target, ACCOUNT_PATH, parse_identity)
        if before != after or driver.target(ACCOUNT_PATH, flow, target) is None:
            raise ReadError("changed")
        return {"ok": True, "browser": browser, "identity": after, "emails": accounts or [], "identity_only": accounts is None}
    except ReadError as exc:
        return {"ok": False, "code": exc.code}


def read(flow, cancelled, deadline, browser, phase=lambda _: None):
    if not supported() or browser not in BUNDLE_IDS:
        return {"ok": False, "code": "unsupported"}
    if not permission():
        return {"ok": False, "code": "permission"}
    driver = None
    try:
        import objc
        with objc.autorelease_pool():
            driver = AXDriver(browser, cancelled, min(deadline, time.monotonic()+100))
            try:
                return run_flow(driver, flow, cancelled, driver.deadline, browser, phase=phase)
            finally:
                try: driver.close()
                except Exception: pass
    except Exception:
        return {"ok": False, "code": "unsupported"}
