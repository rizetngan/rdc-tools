# -*- coding: utf-8 -*-
"""批量授权（B 路线自动登录 / C 路线备用）单元测试：全部使用合成页面与假数据。"""

import asyncio
import json
import threading
import time
import unittest
from unittest.mock import patch
from urllib.parse import urlencode

from rdc_batch_auth import (BatchAuthorizationRunner, parse_credentials, parse_emails,
                            quota_fresh, devices_fresh, pending_account_emails, parse_password_rows)
from rdc_password_login import PasswordLoginDriver
from rdc_quota import AuthorizationError, LoopbackCallback, QuotaManager, ReauthorizationNeeded


SYNTHETIC_URL = "https://mcp.desktopcommander.app/authorize?redirect_uri=http%3A%2F%2F127.0.0.1%3A1%2Frdc-quota%2Foauth%2Fcallback"


class PendingAccountTests(unittest.TestCase):
    def test_only_unread_and_explicit_unauthorized_no_stale_or_network_error(self):
        rows = [
            {"email":"A@Example.com","quota":{"official_ok":True,"account_email":"a@example.com","stale":True}},
            {"email":"b@example.com","quota":{"auth_required":True}},
            {"email":"B@example.com","quota":{"auth_required":True}},
            {"email":"c@example.com","quota":{"official_ok":False,"reason":"尚未读取官方额度。"}},
            {"email":"d@example.com","quota":{"official_ok":False,"reason":"官方额度暂时无法读取，请稍后重试或检查网络。"}},
            {"email":"e@example.com","quota":{"official_ok":True,"account_email":"e@example.com","auth_required":True}},
            {"email":"other@example.com","quota":{"official_ok":True,"account_email":"wrong@example.com"}},
            {"email":"bad"},
            {"email":"f@example.com","quota":{"auth_required":True}},
            {"email":"F@example.com","quota":{"official_ok":True,"account_email":"f@example.com","stale":True}},
        ]
        self.assertEqual(pending_account_emails(rows), [
            {"email":"b@example.com","state":"unauthorized"},
            {"email":"c@example.com","state":"unread"},
            {"email":"e@example.com","state":"reauthorize"},
        ])

    def test_password_rows_preserve_password_exactly_and_do_not_echo(self):
        pw = "  synthetic,|\t pass  "
        self.assertEqual(parse_password_rows([{"email":"A@Example.com","password":pw}]),
                         [{"email":"a@example.com","password":pw}])
        for rows in (
            [{"email":"bad", "password":pw}],
            [{"email":"a@example.com","password":pw},{"email":"A@example.com","password":"synthetic-other"}],
            [{"email":"a@example.com","password":""}],
        ):
            with self.assertRaises(ValueError) as ctx:
                parse_password_rows(rows)
            self.assertNotIn(pw, str(ctx.exception))


class CredentialParsingTests(unittest.TestCase):
    def test_parse_credentials_supports_common_separators_and_dedupes(self):
        text = "\n".join([
            "# 注释行",
            "",
            "A@Example.com,pass,word",
            "b@example.com\tpw2",
            "c@example.com | pw3",
            "d@example.com----pw4",
            "e@example.com pw 5",
            "a@example.com,ignored-duplicate",
        ])
        rows = parse_credentials(text)
        self.assertEqual([r["email"] for r in rows],
                         ["a@example.com", "b@example.com", "c@example.com", "d@example.com", "e@example.com"])
        self.assertEqual(rows[0]["password"], "pass,word")
        self.assertEqual(rows[1]["password"], "pw2")
        self.assertEqual(rows[2]["password"], "pw3")
        self.assertEqual(rows[3]["password"], "pw4")
        self.assertEqual(rows[4]["password"], "pw 5")

    def test_parse_credentials_errors_never_echo_password(self):
        secret = "SuperSecret!23"
        for text in (f"not-an-email,{secret}", f"a@example.com,{secret}\nbad-line-{secret}"):
            with self.assertRaises(ValueError) as ctx:
                parse_credentials(text)
            message = str(ctx.exception)
            self.assertNotIn(secret, message)
            self.assertIn("格式不对", message)

    def test_parse_credentials_validates_empty_and_limits(self):
        with self.assertRaises(ValueError):
            parse_credentials("")
        with self.assertRaises(ValueError):
            parse_credentials("a@example.com,")
        with self.assertRaises(ValueError):
            parse_credentials(123)
        many = "\n".join(f"u{i}@example.com,pw{i}" for i in range(101))
        with self.assertRaisesRegex(ValueError, "最多"):
            parse_credentials(many)

    def test_parse_emails(self):
        emails = parse_emails("A@Example.com\nb@example.com, a@example.com; c@example.com")
        self.assertEqual(emails, ["a@example.com", "b@example.com", "c@example.com"])
        with self.assertRaises(ValueError):
            parse_emails("")
        with self.assertRaises(ValueError):
            parse_emails("not-an-email")

    def test_freshness_helpers(self):
        fresh = {"official_ok": True, "account_email": "a@example.com"}
        self.assertTrue(quota_fresh(fresh, "a@example.com"))
        self.assertFalse(quota_fresh(fresh, "b@example.com"))
        self.assertFalse(quota_fresh({**fresh, "stale": True}, "a@example.com"))
        self.assertFalse(quota_fresh({**fresh, "auth_required": True}, "a@example.com"))
        populated = {**fresh, "device_inventory": {}, "device_status_fetched_at": "2027-01-01T00:00:00+00:00"}
        self.assertTrue(devices_fresh(populated))
        self.assertFalse(devices_fresh({**populated, "device_inventory_stale": True}))


class FakeQuota:
    """模拟 QuotaManager.authorize_new 的安全返回契约（不涉及真实网络）。"""

    def __init__(self, script=None, initial=None):
        self.script = dict(script or {})
        self.snapshots = {k.casefold(): dict(v) for k, v in (initial or {}).items()}
        self.calls = []

    def snapshot(self, email):
        return dict(self.snapshots.get(email.casefold(), {}))

    def authorize_new(self, browser="default", expected_email=None, progress=None, on_verified=None,
                      open_url=None, cancel=None):
        email = expected_email.casefold()
        action = dict(self.script.get(email, {}))
        self.calls.append({"email": email, "browser": browser,
                           "open_url": open_url is not None, "cancel": cancel is not None})
        if progress:
            progress("browser")
        if open_url is not None:
            # 密码模式：由注入的 open_url（批量驱动）完成页面登录与同意
            try:
                open_url(SYNTHETIC_URL)
            except AuthorizationError as exc:
                return {"ok": False, "error": str(exc), "code": exc.code}
        if action.get("result", "ok") != "ok":
            return dict(action.get("failure") or {"ok": False, "error": "授权未完成。"})
        fresh = {"official_ok": True, "account_email": email}
        if not action.get("no_devices"):
            fresh.update(device_inventory={}, device_status_fetched_at="2027-01-01T00:00:00+00:00")
        self.snapshots[email] = fresh
        if on_verified:
            on_verified(email)
        if progress:
            progress("verifying")
            progress("devices")
        return {"ok": True, "email": email}


class FakeDriver:
    def __init__(self, behavior, log):
        self.behavior = behavior
        self.log = log

    def open_and_authorize(self, url, email, password):
        self.log.append({"url": url, "email": email, "password": password})
        code = self.behavior.get(email)
        if code:
            raise AuthorizationError("合成登录失败", code)
        return True


class BatchRunnerTests(unittest.TestCase):
    def make_runner(self, quota, register=None, behavior=None, driver_log=None):
        state = {"lock": threading.Lock(), "finished": threading.Event(), "events": []}
        driver_log = driver_log if driver_log is not None else []
        behavior = behavior or {}
        state["register_calls"] = []

        def default_register(email):
            state["register_calls"].append(email)
            return {"ok": True}

        register_fn = register or default_register
        state["driver_log"] = driver_log

        def factory(browser, on_state=None, cancel_event=None):
            state["factory_browser"] = browser
            return FakeDriver(behavior, driver_log)

        state["runner"] = BatchAuthorizationRunner(
            quota, register_fn, state["lock"],
            finished=state["finished"].set, notify=state["events"].append,
            driver_factory=factory,
        )
        return state

    def start_and_wait(self, state, mode, text, browser="auto", confirmed=True):
        result = state["runner"].start(mode, text, browser, confirmed)
        self.assertTrue(result.get("ok"), result)
        self.assertTrue(state["finished"].wait(3), "批量授权未在预期时间内结束")
        return state["runner"].status(result["operation_id"])

    def test_password_batch_success_and_bad_password_continues(self):
        quota = FakeQuota()
        log = []
        state = self.make_runner(quota, behavior={"b@example.com": "bad_password"}, driver_log=log)
        snap = self.start_and_wait(state, "password",
                                   "a@example.com,Secret-A\nb@example.com,Secret-B\nc@example.com,Secret-C")
        self.assertEqual([r["state"] for r in snap["rows"]], ["done", "failed", "done"])
        self.assertEqual(snap["ok_count"], 2)
        self.assertEqual(snap["failed"], 1)
        self.assertFalse(snap["paused"])
        self.assertFalse(snap["running"])
        self.assertEqual([c["email"] for c in quota.calls], ["a@example.com", "b@example.com", "c@example.com"])
        self.assertTrue(all(c["open_url"] for c in quota.calls))
        self.assertEqual([r["email"] for r in log], ["a@example.com", "b@example.com", "c@example.com"])
        self.assertEqual(log[0]["password"], "Secret-A")
        self.assertEqual(state["factory_browser"], "auto")
        self.assertIn("a@example.com", state["register_calls"])
        self.assertIn("c@example.com", state["register_calls"])
        self.assertEqual([r["state"] for r in snap["rows"]][1], "failed")
        self.assertIn("密码", snap["rows"][1]["detail"])

    def test_password_batch_never_exposes_password_in_status_or_events(self):
        quota = FakeQuota()
        state = self.make_runner(quota)
        snap = self.start_and_wait(state, "password", "a@example.com,VerySecret!99")
        self.assertTrue(snap["ok"])
        dumped = json.dumps({"snap": snap, "events": state["events"]}, ensure_ascii=False)
        self.assertNotIn("VerySecret!99", dumped)
        for row in snap["rows"]:
            self.assertEqual(set(row.keys()), {"email", "state", "detail"})
            self.assertNotIn("password", json.dumps(row))
        self.assertTrue(all("VerySecret!99" not in json.dumps(e) for e in state["events"]))

    def test_needs_user_pauses_whole_batch_and_marks_remaining(self):
        quota = FakeQuota()
        state = self.make_runner(quota, behavior={"b@example.com": "needs_user"})
        snap = self.start_and_wait(state, "password",
                                   "a@example.com,pw-a\nb@example.com,pw-b\nc@example.com,pw-c")
        self.assertTrue(snap["paused"])
        self.assertTrue(snap["error"])
        self.assertEqual([r["state"] for r in snap["rows"]], ["done", "needs_user", "waiting"])
        self.assertEqual(snap["rows"][2]["detail"], "已暂停，未执行。")
        self.assertEqual([c["email"] for c in quota.calls], ["a@example.com", "b@example.com"])

    def test_wrong_identity_and_google_only_pause_batch(self):
        for code, expected_state in (("wrong_identity", "failed"), ("unsupported_google", "needs_user")):
            quota = FakeQuota()
            state = self.make_runner(quota, behavior={"a@example.com": code})
            snap = self.start_and_wait(state, "password", "a@example.com,pw\nb@example.com,pw")
            self.assertTrue(snap["paused"], code)
            self.assertEqual(snap["rows"][0]["state"], expected_state, code)
            self.assertEqual(snap["rows"][1]["detail"], "已暂停，未执行。", code)
            self.assertEqual([c["email"] for c in quota.calls], ["a@example.com"], code)

    def test_stop_releases_lock_and_marks_remaining_stopped(self):
        entered = threading.Event()
        state = {"lock": threading.Lock(), "finished": threading.Event()}

        def factory(browser, on_state=None, cancel_event=None):
            def open_and_authorize(url, email, password):
                entered.set()
                while not cancel_event.wait(0.01):
                    pass
                raise AuthorizationError("批量授权已停止。", "cancelled")
            return type("D", (), {"open_and_authorize": staticmethod(open_and_authorize)})()

        runner = BatchAuthorizationRunner(FakeQuota(), lambda e: {"ok": True}, state["lock"],
                                          finished=state["finished"].set, driver_factory=factory)
        result = runner.start("password", "a@example.com,pw\nb@example.com,pw", "auto", True)
        self.assertTrue(result["ok"])
        self.assertTrue(entered.wait(2))
        self.assertTrue(runner.stop()["ok"])
        self.assertTrue(state["finished"].wait(3))
        snap = runner.status(result["operation_id"])
        self.assertEqual(snap["rows"][0]["state"], "stopped")
        self.assertEqual(snap["rows"][1]["state"], "stopped")
        self.assertEqual(snap["rows"][1]["detail"], "已停止，未执行。")
        self.assertEqual(snap["stopped"], 2)
        self.assertTrue(state["lock"].acquire(blocking=False))
        state["lock"].release()

    def test_assisted_mode_skips_fresh_accounts_and_passes_cancel(self):
        quota = FakeQuota(initial={"a@example.com": {"official_ok": True, "account_email": "a@example.com"}})
        state = self.make_runner(quota)
        snap = self.start_and_wait(state, "assisted", "a@example.com\nb@example.com", browser="auto")
        self.assertEqual([r["state"] for r in snap["rows"]], ["skipped", "done"])
        self.assertEqual([c["email"] for c in quota.calls], ["b@example.com"])
        self.assertFalse(quota.calls[0]["open_url"])
        self.assertTrue(quota.calls[0]["cancel"])
        self.assertEqual(quota.calls[0]["browser"], "default")
        self.assertEqual(snap["browser"], "default")
        self.assertEqual(snap["skipped"], 1)

    def test_assisted_cancelled_result_marks_stopped(self):
        state = {"lock": threading.Lock(), "finished": threading.Event(), "runner": None}

        class CancelQuota(FakeQuota):
            def authorize_new(self, browser="default", expected_email=None, progress=None, on_verified=None,
                              open_url=None, cancel=None):
                self.calls.append({"email": expected_email, "cancel": cancel is not None})
                if cancel is None:
                    raise AssertionError("assisted mode must receive cancel callback")
                state["runner"].stop()
                return {"ok": False, "error": "授权已取消。", "code": "cancelled"}

        runner = BatchAuthorizationRunner(CancelQuota(), lambda e: {"ok": True}, state["lock"],
                                          finished=state["finished"].set)
        state["runner"] = runner
        result = runner.start("assisted", "a@example.com\nb@example.com", "auto", True)
        self.assertTrue(result["ok"])
        self.assertTrue(state["finished"].wait(3))
        snap = runner.status(result["operation_id"])
        self.assertEqual([r["state"] for r in snap["rows"]], ["stopped", "stopped"])
        self.assertEqual(snap["rows"][0]["detail"], "已停止。")
        self.assertEqual(snap["rows"][1]["detail"], "已停止，未执行。")
        self.assertEqual(snap["stopped"], 2)

    def test_start_validation_and_shared_lock(self):
        state = self.make_runner(FakeQuota())
        runner = state["runner"]
        self.assertFalse(runner.start("password", "a@example.com,pw", "auto", False)["ok"])
        self.assertFalse(runner.start("unknown", "a@example.com,pw", "auto", True)["ok"])
        self.assertFalse(runner.start("password", "", "auto", True)["ok"])
        self.assertFalse(runner.start("assisted", "bad-email", "default", True)["ok"])
        self.assertTrue(state["lock"].acquire(blocking=False))
        try:
            from pathlib import Path
            with patch("rdc_browser_cdp.resolve_browser", return_value=("chrome", Path("chrome"))):
                blocked = runner.start("password", "a@example.com,pw", "auto", True)
            self.assertFalse(blocked["ok"])
            self.assertIn("正在进行", blocked["error"])
        finally:
            state["lock"].release()
        from rdc_browser_cdp import BrowserError
        with patch("rdc_browser_cdp.resolve_browser", side_effect=BrowserError("未找到 Chrome 或 Edge，无法自动登录。")):
            failed = runner.start("password", "a@example.com,pw", "auto", True)
        self.assertFalse(failed["ok"])
        self.assertIn("Chrome", failed["error"])
        self.assertEqual(runner.status("missing")["missing"], True)

    def test_register_failure_marks_row_failed_without_pausing_others(self):
        quota = FakeQuota()

        def register(email):
            if email == "a@example.com":
                return {"ok": False, "error": "保存失败"}
            return {"ok": True}

        state = self.make_runner(quota, register=register)
        snap = self.start_and_wait(state, "password", "a@example.com,pw\nb@example.com,pw")
        self.assertEqual([r["state"] for r in snap["rows"]], ["failed", "done"])
        self.assertIn("登记账号失败", snap["rows"][0]["detail"])
        self.assertFalse(snap["paused"])


class FakeLoginSession:
    """按官方页面结构模拟的合成登录页面，仅验证驱动状态机。"""

    CALLBACK = "http://127.0.0.1:51234/rdc-quota/oauth/callback?code=synthetic&state=state"

    def __init__(self, stage="welcome", *, google_only=False, bad_password=False,
                 verification=False, rate_limited=False, stale=False, consent_needs_focus=True):
        self.stage = stage
        self.google_only = google_only
        self.bad_password = bad_password
        self.verification = verification
        self.rate_limited = rate_limited
        self.stale = stale
        self.allow_disabled = consent_needs_focus
        self.front_calls = 0
        self.navigated = None
        self.fill_js = None
        self.error = ""
        self.closed = False

    def start(self):
        pass

    def navigate(self, url):
        self.navigated = url
        if self.stage == "add_device" and "/approve?" in url:
            # 模拟官方 /approve 页在会话有效时接续授权
            self.stage = "consent"

    def close(self):
        self.closed = True

    def bring_to_front(self):
        self.front_calls += 1
        self.allow_disabled = False

    def _state(self):
        focus = True
        if self.stage == "done":
            return {"url": self.CALLBACK, "text": "", "buttons": [], "email": False, "pw": False, "focus": focus, "visible": "visible"}
        if self.stage == "welcome":
            buttons = [{"text": "Continue with Google", "disabled": False}]
            if not self.google_only:
                buttons.append({"text": "Continue with email", "disabled": False})
            return {"url": "https://auth.desktopcommander.app/?session_id=fixture", "text": "Welcome",
                    "buttons": buttons, "email": False, "pw": False, "focus": focus, "visible": "visible"}
        if self.stage == "form":
            text = "Sign in" + (("\n" + self.error) if self.error else "")
            return {"url": "https://auth.desktopcommander.app/?session_id=fixture", "text": text,
                    "buttons": [{"text": "Sign In", "disabled": False}], "email": True, "pw": True,
                    "focus": focus, "visible": "visible"}
        if self.stage == "consent":
            return {"url": "https://auth.desktopcommander.app/approve?session_id=fixture",
                    "text": "Connect an app",
                    "buttons": [{"text": "Cancel", "disabled": False},
                                {"text": "Allow", "disabled": self.allow_disabled}],
                    "email": False, "pw": False, "focus": focus, "visible": "visible"}
        if self.stage == "add_device":
            return {"url": "https://mcp.desktopcommander.app/add-device?session_id=fixture",
                    "text": "Add a device", "buttons": [{"text": "Windows", "disabled": False}],
                    "email": False, "pw": False, "focus": focus, "visible": "visible"}
        if self.stage == "stale":
            return {"url": "https://auth.desktopcommander.app/?session_id=fixture",
                    "text": "This connection request is no longer valid. Start the connection again.",
                    "buttons": [], "email": False, "pw": False, "focus": focus, "visible": "visible"}
        return {"url": "https://auth.desktopcommander.app/?session_id=fixture", "text": "Loading",
                "buttons": [], "email": False, "pw": False, "focus": focus, "visible": "visible"}

    def evaluate(self, js):
        if "document.visibilityState" in js:
            return json.dumps(self._state())
        if "mode==='exact'" in js:
            if '"Continue with email"' in js:
                if self.stage == "welcome" and not self.google_only:
                    self.stage = "form"
                    return True
                return False
            if '"Allow"' in js:
                if self.stage == "consent" and not self.allow_disabled:
                    self.stage = "done"
                    return True
                return False
            return False
        if "form.requestSubmit" in js:
            self.fill_js = js
            if self.stage != "form":
                return False
            if self.bad_password:
                self.error = "Invalid login credentials"
            elif self.verification:
                self.error = "Enter the verification code"
            elif self.rate_limited:
                self.error = "Too many attempts, try again later"
            else:
                self.stage = "consent"
            return True
        raise AssertionError("unexpected script")


class PasswordLoginDriverTests(unittest.TestCase):
    def run_driver(self, session, *, timeout=2.0, cancel_event=None):
        driver = PasswordLoginDriver("auto", session_factory=lambda: session, timeout=timeout,
                                     poll=0.001, cancel_event=cancel_event)
        return driver.open_and_authorize(SYNTHETIC_URL, "alice@example.com", "SyntheticPassw0rd")

    def test_full_email_password_and_allow_flow(self):
        session = FakeLoginSession()
        self.assertTrue(self.run_driver(session))
        self.assertTrue(session.closed)
        self.assertEqual(session.navigated, SYNTHETIC_URL)
        self.assertEqual(session.stage, "done")
        self.assertGreaterEqual(session.front_calls, 1)
        self.assertIn("alice@example.com", session.fill_js)
        self.assertIn("SyntheticPassw0rd", session.fill_js)

    def test_add_device_page_continues_through_official_approve(self):
        session = FakeLoginSession(stage="add_device")
        with patch("rdc_password_login.ADD_DEVICE_WAIT", 0.0):
            self.assertTrue(self.run_driver(session, timeout=3.0))
        self.assertIn("https://auth.desktopcommander.app/approve?session_id=fixture", session.navigated)
        self.assertEqual(session.stage, "done")
        self.assertGreaterEqual(session.front_calls, 1)

    def test_add_device_without_session_id_is_invalid(self):
        class NoSession(FakeLoginSession):
            def _state(self):
                state = super()._state()
                if self.stage == "add_device":
                    state["url"] = "https://mcp.desktopcommander.app/add-device"
                return state

        session = NoSession(stage="add_device")
        with patch("rdc_password_login.ADD_DEVICE_WAIT", 0.0):
            with self.assertRaises(AuthorizationError) as ctx:
                self.run_driver(session, timeout=3.0)
        self.assertEqual(ctx.exception.code, "session_invalid")
        self.assertTrue(session.closed)

    def test_google_only_entry_is_unsupported(self):
        session = FakeLoginSession(google_only=True)
        with self.assertRaises(AuthorizationError) as ctx:
            self.run_driver(session)
        self.assertEqual(ctx.exception.code, "unsupported_google")
        self.assertTrue(session.closed)

    def test_bad_password_code(self):
        session = FakeLoginSession(bad_password=True)
        with self.assertRaises(AuthorizationError) as ctx:
            self.run_driver(session)
        self.assertEqual(ctx.exception.code, "bad_password")
        self.assertNotIn("SyntheticPassw0rd", str(ctx.exception))

    def test_verification_requires_user(self):
        for kwargs in ({"verification": True}, {"rate_limited": True}):
            session = FakeLoginSession(**kwargs)
            with self.assertRaises(AuthorizationError) as ctx:
                self.run_driver(session)
            self.assertIn(ctx.exception.code, ("needs_user", "rate_limited"))

    def test_stale_session_is_session_invalid(self):
        session = FakeLoginSession(stage="stale")
        with self.assertRaises(AuthorizationError) as ctx:
            self.run_driver(session)
        self.assertEqual(ctx.exception.code, "session_invalid")

    def test_timeout_and_cancel(self):
        session = FakeLoginSession(stage="loading")
        with self.assertRaises(AuthorizationError) as ctx:
            self.run_driver(session, timeout=0.05)
        self.assertEqual(ctx.exception.code, "timeout")
        cancel = threading.Event()
        cancel.set()
        session = FakeLoginSession()
        with self.assertRaises(AuthorizationError) as ctx:
            self.run_driver(session, cancel_event=cancel)
        self.assertEqual(ctx.exception.code, "cancelled")
        self.assertTrue(session.closed)

    def test_transient_page_read_errors_are_retried(self):
        session = FakeLoginSession()
        original = session.evaluate
        failures = {"left": 2}

        def flaky(js):
            if "document.visibilityState" in js and failures["left"] > 0:
                failures["left"] -= 1
                raise RuntimeError("Execution context was destroyed")
            return original(js)

        session.evaluate = flaky
        self.assertTrue(self.run_driver(session))
        self.assertEqual(failures["left"], 0)

    def test_persistent_page_read_errors_become_browser_error(self):
        session = FakeLoginSession()
        original = session.evaluate

        def broken(js):
            if "document.visibilityState" in js:
                raise RuntimeError("target closed")
            return original(js)

        session.evaluate = broken
        with self.assertRaises(AuthorizationError) as ctx:
            self.run_driver(session, timeout=3.0)
        self.assertEqual(ctx.exception.code, "browser_error")
        self.assertTrue(session.closed)

    def test_browser_start_failure_and_url_validation(self):
        class BrokenSession:
            def start(self):
                raise OSError("browser missing")

        driver = PasswordLoginDriver("auto", session_factory=BrokenSession, poll=0.001)
        with self.assertRaises(AuthorizationError) as ctx:
            driver.open_and_authorize(SYNTHETIC_URL, "a@example.com", "pw")
        self.assertEqual(ctx.exception.code, "browser_error")
        for url in ("https://evil.example/authorize?redirect_uri=http%3A%2F%2F127.0.0.1%3A1%2Frdc-quota%2Foauth%2Fcallback",
                    "https://mcp.desktopcommander.app/authorize?redirect_uri=https%3A%2F%2Fevil.example%2Fcb",
                    "https://mcp.desktopcommander.app/authorize?redirect_uri=http%3A%2F%2F127.0.0.1%3A1%2Fother"):
            session = FakeLoginSession()
            driver = PasswordLoginDriver("auto", session_factory=lambda: session, poll=0.001)
            with self.assertRaises(AuthorizationError) as ctx:
                driver.open_and_authorize(url, "a@example.com", "pw")
            self.assertEqual(ctx.exception.code, "invalid_url")
            self.assertFalse(session.closed)


class CDPDispatchTests(unittest.TestCase):
    def test_client_receives_response_matching_request_id(self):
        import base64
        import hashlib
        import socket
        import struct
        from rdc_browser_cdp import CDPClient

        server = socket.socket()
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        port = server.getsockname()[1]
        seen = {}

        def serve():
            conn, _ = server.accept()
            try:
                request = b""
                while b"\r\n\r\n" not in request:
                    chunk = conn.recv(4096)
                    if not chunk:
                        return
                    request += chunk
                key = [line.split(b":", 1)[1].strip() for line in request.split(b"\r\n")
                       if line.lower().startswith(b"sec-websocket-key")][0]
                accept = base64.b64encode(hashlib.sha1(
                    key + b"258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest())
                conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                             b"Connection: Upgrade\r\nSec-WebSocket-Accept: " + accept + b"\r\n\r\n")
                head = conn.recv(2)
                length = head[1] & 0x7F
                if length == 126:
                    length = struct.unpack(">H", conn.recv(2))[0]
                elif length == 127:
                    length = struct.unpack(">Q", conn.recv(8))[0]
                mask = conn.recv(4)
                payload = b""
                while len(payload) < length:
                    chunk = conn.recv(length - len(payload))
                    if not chunk:
                        return
                    payload += chunk
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
                seen["request"] = json.loads(data.decode("utf-8"))
                reply = json.dumps({"id": seen["request"]["id"],
                                    "result": {"targetInfos": [{"type": "page"}]}}).encode()
                if len(reply) < 126:
                    header = bytes([0x81, len(reply)])
                else:
                    header = bytes([0x81, 126]) + struct.pack(">H", len(reply))
                conn.sendall(header + reply)
                time.sleep(0.3)
            finally:
                conn.close()
                server.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        client = CDPClient(f"ws://127.0.0.1:{port}/devtools/browser/test", timeout=5)
        try:
            result = client.call("Target.getTargets", timeout=2)
            self.assertEqual(result, {"targetInfos": [{"type": "page"}]})
            self.assertEqual(seen["request"], {"id": 1, "method": "Target.getTargets"})
        finally:
            client.close()
            thread.join(1)


class QuotaIntegrationTests(unittest.TestCase):
    def test_authorize_new_returns_authorization_error_code_and_releases_lock(self):
        class Vault:
            def read(self, email):
                return None

        async def query(account, data, interactive):
            raise AuthorizationError("该账号需要邮箱验证或二次验证。", "needs_user")

        manager = QuotaManager(Vault(), query=query)
        result = manager.authorize_new(expected_email="a@example.com")
        self.assertEqual(result, {"ok": False, "error": "该账号需要邮箱验证或二次验证。", "code": "needs_user"})
        self.assertTrue(QuotaManager._refresh_lock.acquire(blocking=False))
        QuotaManager._refresh_lock.release()

    def test_loopback_uses_injected_opener_and_cancel(self):
        seen = []

        def opener(url):
            seen.append(url)
            return True

        callback = LoopbackCallback(open_url=opener)
        try:
            state = "synthetic-state"
            query = urlencode({"state": state, "redirect_uri": callback.uri})
            with patch("rdc_quota.webbrowser.open", side_effect=AssertionError("must not open system browser")):
                asyncio.run(callback.open("https://mcp.desktopcommander.app/authorize?" + query))
            self.assertEqual(seen, ["https://mcp.desktopcommander.app/authorize?" + query])
            cancel = threading.Event()
            cancel.set()
            callback._cancel = cancel.is_set
            with self.assertRaises(ReauthorizationNeeded) as ctx:
                asyncio.run(callback.wait())
            self.assertIn("取消", str(ctx.exception))
        finally:
            callback.close()

    def test_loopback_propagates_authorization_error_code(self):
        def opener(url):
            raise AuthorizationError("该账号入口仅提供 Google 登录，当前不支持。", "unsupported_google")

        callback = LoopbackCallback(open_url=opener)
        try:
            query = urlencode({"state": "synthetic-state", "redirect_uri": callback.uri})
            with self.assertRaises(AuthorizationError) as ctx:
                asyncio.run(callback.open("https://mcp.desktopcommander.app/authorize?" + query))
            self.assertEqual(ctx.exception.code, "unsupported_google")
        finally:
            callback.close()


if __name__ == "__main__":
    unittest.main()
