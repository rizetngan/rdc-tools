import asyncio
import json
import threading
import time
import unittest
from types import SimpleNamespace
from urllib.parse import urlencode
from urllib.request import urlopen
from urllib.error import HTTPError
from unittest.mock import patch

from rdc_batch_auth import BatchQuotaAuthorization, batch_emails
from rdc_quota import LoopbackCallback, QuotaManager, QuotaError, ReauthorizationNeeded, parse_who_am_i, _bounded_query
from rdc_quota_ops import QuotaOperation, BatchRefreshOperation


def verified(email):
    r = SimpleNamespace(isError=False, structuredContent={"email": email, "remote_calls_left_pct": 41})
    result = parse_who_am_i(r, email)
    result.update(device_inventory={}, device_status={}, device_status_fetched_at=result["fetched_at"])
    return result


class Vault:
    def __init__(self):
        self.rows, self.writes = {}, []

    def read(self, email):
        return self.rows.get(email)

    def write(self, email, grant):
        self.rows[email] = grant
        self.writes.append(email)


def wait_done(batch):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        status = batch.status()
        if not status["running"]:
            return status["rows"]
        time.sleep(.01)
    raise AssertionError("batch did not finish")


class BatchAuthorizationTests(unittest.TestCase):
    def test_only_mailboxes_dedup_and_bound(self):
        self.assertEqual(batch_emails(["A@example.com","a@example.com","b+test@example.com"]),["a@example.com","b+test@example.com"])
        for bad in ([], "a@example.com", ["a@example.com,password"], ["a@example.com:password"],
                    ["a@example.com password"], ["a@example.com\nb@example.com"], ["a@"], ["bad@host"], ["a@example.com"]*51):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                batch_emails(bad)

    def test_grant_reuse_and_new_account_are_sequential(self):
        vault = Vault()
        vault.rows["existing@example.com"] = {"synthetic": "existing grant"}
        calls, registered = [], []
        async def query(email, grant, interactive):
            calls.append((email, interactive))
            if not interactive and not grant:
                raise ReauthorizationNeeded("not granted")
            return verified(email), {"synthetic": email}
        batch = BatchQuotaAuthorization(QuotaManager(vault,query),
                    lambda e: registered.append(e) or {"ok":True}, threading.Lock())
        self.assertFalse(batch.start(["existing@example.com"],confirmed=False)["ok"])
        self.assertTrue(batch.start(["existing@example.com","NEW@example.com","new@example.com"], confirmed=True)["ok"])
        rows = wait_done(batch)
        self.assertEqual([r["state"] for r in rows],["done","done"])
        self.assertEqual(calls,[("existing@example.com",False),("new@example.com",False),("new@example.com",True)])
        self.assertEqual(registered,["existing@example.com","new@example.com"])
        self.assertEqual(vault.writes,registered)

    def test_wrong_login_never_stores_or_continues(self):
        vault, called, registered = Vault(), [], []
        async def query(email, grant, interactive):
            called.append(email)
            if not interactive:
                raise ReauthorizationNeeded("need browser")
            return verified("wrong@example.com"), {"synthetic": "wrong"}
        manager=QuotaManager(vault,query)
        batch=BatchQuotaAuthorization(manager,lambda e: registered.append(e) or {"ok":True},threading.Lock())
        self.assertTrue(batch.start(["target@example.com","later@example.com"],confirmed=True)["ok"])
        rows=wait_done(batch)
        self.assertEqual([r["state"] for r in rows],["failed","waiting"])
        self.assertIn("未保存", rows[0]["detail"])
        self.assertEqual(vault.writes,[])
        self.assertEqual(registered,[])
        self.assertEqual(called,["target@example.com","target@example.com"])

    def test_stop_after_current_and_lock(self):
        gate, entered = threading.Event(), threading.Event()
        calls = []
        class Q:
            def refresh(self,email,interactive=False):
                calls.append(email);entered.set();gate.wait(2)
                return verified(email)
        shared=threading.Lock()
        batch=BatchQuotaAuthorization(Q(),lambda e:{"ok":True},shared)
        self.assertTrue(batch.start(["a@example.com","b@example.com"],confirmed=True)["ok"])
        self.assertTrue(entered.wait(1))
        self.assertFalse(batch.start(["c@example.com"],confirmed=True)["ok"])
        self.assertTrue(batch.stop()["ok"])
        gate.set()
        rows=wait_done(batch)
        self.assertEqual([r["state"] for r in rows],["done","waiting"])
        self.assertEqual(calls,["a@example.com"])

    def test_missing_devices_not_reported_fresh(self):
        class Q:
            def refresh(self,email,interactive=False):
                result=verified(email)
                result["device_inventory_stale"]=True
                return result
        batch=BatchQuotaAuthorization(Q(),lambda e:{"ok":True},threading.Lock())
        self.assertTrue(batch.start(["a@example.com"],confirmed=True)["ok"])
        self.assertEqual(wait_done(batch)[0]["state"],"partial")


class ReadbackTests(unittest.TestCase):
    def test_terminal_result_readable_without_event_and_wrong_id(self):
        op=QuotaOperation()
        one=op.begin("new")
        op.phase(one,"browser")
        self.assertEqual(op.status(one)["phase"],"browser")
        op.phase(one,"verifying")
        self.assertTrue(op.status(one)["running"])
        op.finish(one,False,error="verification failed")
        op.phase(one,"browser")
        self.assertFalse(op.status(one)["running"])
        self.assertEqual(op.status(one)["phase"],"failed")
        self.assertEqual(op.status(one)["error"],"verification failed")
        two=op.begin("refresh","a@example.com")
        op.finish(one,True,email="wrong@example.com")
        self.assertTrue(op.status(one)["missing"])
        self.assertTrue(op.status(two)["running"])
        op.finish(two,True,email="a@example.com")
        self.assertEqual(op.status(two)["email"],"a@example.com")
        self.assertEqual(op.status(two)["phase"],"done")

    def test_batch_progress_readback_without_event(self):
        op=BatchRefreshOperation()
        one=op.begin(2)
        data=dict(total=2,done=2,ok=1,skipped=1,failed=0,finished=True)
        op.update(one,data)
        self.assertTrue(op.status(one)["finished"])
        self.assertEqual(op.status(one)["done"], 2)
        self.assertTrue(op.status("another")["missing"])

    def test_callback_receipt_is_verifying_not_completed(self):
        phases=[]
        callback=LoopbackCallback(progress=phases.append)
        try:
            state="synthetic-state"
            query=urlencode({"state":state,"redirect_uri":callback.uri})
            with patch("rdc_quota.webbrowser.open",return_value=True):
                asyncio.run(callback.open("https://mcp.desktopcommander.app/authorize?"+query))
            self.assertEqual(phases,["browser"])
            with urlopen(callback.uri+"?"+urlencode({"state":state,"code":"synthetic-code"})) as r:
                self.assertIn(b"received",r.read())
            self.assertEqual(asyncio.run(callback.wait()),("synthetic-code",state))
            self.assertEqual(phases,["browser","verifying"])
            with self.assertRaises(HTTPError) as replay:
                urlopen(callback.uri+"?"+urlencode({"state":state,"code":"synthetic-replay"}))
            self.assertEqual(replay.exception.code,409)
            with self.assertRaises(ReauthorizationNeeded):
                asyncio.run(callback.open("https://mcp.desktopcommander.app/authorize?"+urlencode({"state":"second","redirect_uri":callback.uri})))
            self.assertEqual(callback.state,state)
        finally:
            callback.close()

    def test_verification_has_bounded_total_time(self):
        async def hanging(*args, **kwargs):
            await asyncio.sleep(10)
        with patch("rdc_quota.QUERY_TIMEOUT",.02), patch("rdc_quota._official_query",side_effect=hanging):
            with self.assertRaisesRegex(QuotaError,"超时"):
                asyncio.run(_bounded_query("a@example.com",None,True))
