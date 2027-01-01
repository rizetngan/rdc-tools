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
        op.verified(one,"a@example.com")
        self.assertTrue(op.status(one)["verified"])
        self.assertTrue(op.status(one)["running"])
        self.assertEqual(op.status(one)["email"],"a@example.com")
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


class EarlyCommitTests(unittest.TestCase):
    def test_new_grant_already_saved_during_slow_optional_query(self):
        vault=Vault()
        manager=QuotaManager(vault)
        entered, release, notified = threading.Event(), threading.Event(), threading.Event()
        result_box={}
        marks={}
        async def slow_query(account, data, interactive, *, on_verified=None, **options):
            self.assertTrue(interactive)
            quota=verified("new@example.com")
            # Receipt/identity stage explicitly has no device list yet.
            quota={k:v for k,v in quota.items() if not k.startswith("device_")}
            on_verified(quota,{"tokens":{"access_token":"synthetic-only"}})
            entered.set()
            await asyncio.to_thread(release.wait,3)
            # Simulate optional read/cleanup timeout after the user is verified.
            raise QuotaError("synthetic optional timeout")
        def notice(email):
            self.assertEqual(email, "new@example.com")
            marks["verified"]=time.monotonic()
            notified.set()
        def work():
            result_box["result"]=manager.authorize_new(expected_email="new@example.com",on_verified=notice)
            marks["done"]=time.monotonic()
        with patch("rdc_quota._official_query",side_effect=slow_query):
            worker=threading.Thread(target=work)
            worker.start()
            try:
                self.assertTrue(entered.wait(2))
                self.assertTrue(notified.is_set())
                self.assertTrue(worker.is_alive())
                self.assertEqual(vault.writes,["new@example.com"])
                self.assertTrue(manager.snapshot("new@example.com")["official_ok"])
                self.assertNotIn("device_inventory", manager.snapshot("new@example.com"))
                time.sleep(.20)
            finally:
                marks["release"]=time.monotonic()
                release.set()
                worker.join(4)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result_box["result"],{"ok":True,"email":"new@example.com"})
        self.assertLess(marks["verified"],marks["release"])
        self.assertLessEqual(marks["release"],marks["done"])
        self.assertEqual(vault.writes,["new@example.com"])

    def test_real_sdk_mock_transport_verified_before_device_list_and_no_duplicate_query(self):
        import httpx
        vault=Vault()
        account="a@example.com"
        vault.rows[account] = {
            "tokens":{"access_token":"mock-old","refresh_token":"mock-refresh","token_type":"Bearer"},
            "expires_at":time.time()-3600,
            "client_info":{"client_id":"mock-app","redirect_uris":["http://127.0.0.1:3000/rdc-quota/oauth/callback"],
                           "token_endpoint_auth_method":"none"}}
        manager=QuotaManager(vault)
        # Preserve previously confirmed offline inventory if optional list fails.
        old=verified(account)
        old_id="11111111-1111-4111-8111-111111111111"
        old.update(device_inventory={old_id:{"name":"Old offline","status":"offline","last_seen":"Yesterday","app_version":""}},
                   device_status={old_id:"offline"})
        manager._commit_query_result(account,old,vault.rows[account],write_grant=False)
        started, release, notified=threading.Event(),threading.Event(),threading.Event()
        calls, tool_calls, marks, result_box=[],[],{},{}
        device_id="22222222-2222-4222-8222-222222222222"
        async def handler(request):
            calls.append((request.method,request.url.path))
            if request.url.path=="/token":
                return httpx.Response(200,json={"access_token":"mock-new","refresh_token":"mock-rotated","token_type":"Bearer","expires_in":3600})
            self.assertEqual(request.url.path,"/mcp")
            self.assertEqual(request.headers["authorization"],"Bearer mock-new")
            if request.method!="POST":
                return httpx.Response(405)
            msg=json.loads(request.content)
            method=msg["method"]
            if method=="initialize":
                return httpx.Response(200,json={"jsonrpc":"2.0","id":msg["id"],"result":{"protocolVersion":"2025-03-26","capabilities":{},"serverInfo":{"name":"Mock RDC","version":"0.0"}}})
            if method=="notifications/initialized":
                return httpx.Response(202)
            if method=="tools/list":
                return httpx.Response(200,json={"jsonrpc":"2.0","id":msg["id"],"result":{"tools":[{"name":n,"inputSchema":{"type":"object","properties":{}}} for n in ("who_am_i","list_devices")]}})
            self.assertEqual(method,"tools/call")
            tool=msg["params"]["name"];tool_calls.append(tool)
            if tool=="who_am_i":
                content=json.dumps({"email":account,"remote_calls_left_pct":23})
            else:
                self.assertEqual(tool,"list_devices")
                marks["list_started"]=time.monotonic()
                started.set()
                await asyncio.to_thread(release.wait,3)
                content="Desktop Commander devices\n\n1. Current\n   Status: Online\n   ID: "+device_id
            return httpx.Response(200,json={"jsonrpc":"2.0","id":msg["id"],"result":{"content":[{"type":"text","text":content}]}})
        client=httpx.AsyncClient
        def factory(**kwargs):
            kwargs.pop("proxy",None)
            return client(transport=httpx.MockTransport(handler),**kwargs)
        def notice(email):
            marks["verified"]=time.monotonic();notified.set()
        def work():
            result_box["result"]=manager.refresh(account,on_verified=notice)
            marks["done"]=time.monotonic()
        with patch("httpx.AsyncClient",side_effect=factory):
            worker=threading.Thread(target=work)
            worker.start()
            try:
                self.assertTrue(started.wait(4))
                self.assertTrue(notified.is_set())
                self.assertTrue(worker.is_alive())
                self.assertEqual(vault.rows[account]["tokens"]["refresh_token"],"mock-rotated")
                self.assertEqual(vault.writes,[account])
                live=manager.snapshot(account)
                self.assertEqual(live["remaining_percent"],23)
                self.assertEqual(live["device_inventory"][old_id]["status"],"offline")
                self.assertTrue(live["device_inventory_stale"])
                time.sleep(.20)
            finally:
                marks["release"]=time.monotonic()
                release.set()
                worker.join(5)
        self.assertFalse(worker.is_alive())
        final=result_box["result"]
        self.assertEqual(final["device_inventory"][device_id]["status"],"online")
        self.assertNotIn(old_id,final["device_inventory"])
        self.assertFalse(final["device_inventory_stale"])
        self.assertEqual(tool_calls,["who_am_i","list_devices"])
        self.assertEqual(sum(path=="/token" for _,path in calls),1)
        self.assertEqual(vault.writes,[account])
        self.assertLessEqual(marks["verified"],marks["list_started"])
        self.assertLess(marks["verified"],marks["release"])
        self.assertLessEqual(marks["release"],marks["done"])

    def test_no_early_success_if_secure_store_fails(self):
        class FailingVault(Vault):
            def write(self,email,grant):
                raise QuotaError("synthetic vault failure")
        notified=[]
        async def fake_query(account,data,interactive,*,on_verified=None,**options):
            on_verified(verified("a@example.com"),{"tokens":{"access_token":"synthetic"}})
            raise AssertionError("unreachable")
        manager=QuotaManager(FailingVault())
        with patch("rdc_quota._official_query",side_effect=fake_query):
            result=manager.authorize_new(expected_email="a@example.com",on_verified=notified.append)
        self.assertFalse(result["ok"])
        self.assertEqual(notified,[])
        self.assertFalse(manager.snapshot("a@example.com")["official_ok"])
