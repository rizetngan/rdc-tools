import asyncio
import json
import secrets
import threading
import tempfile
from pathlib import Path
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from urllib.error import HTTPError
from urllib.request import urlopen
from urllib.parse import urlencode

from rdc_quota import (LoopbackCallback, QuotaError, QuotaManager, ReauthorizationNeeded,
                       StagedStorage, normalize_proxy, parse_device_status, parse_who_am_i)


def response(email='a@example.com', pct=19):
    body = {'email': email, 'remote_calls_left_pct': pct, 'id': 'test-id'}
    return SimpleNamespace(isError=False, content=[SimpleNamespace(type='text', text=json.dumps(body))])


class FakeVault:
    def __init__(self):
        self.items = {}
        self.writes = []

    def read(self, account):
        return self.items.get(account)

    def write(self, account, data):
        self.writes.append(account)
        self.items[account] = data

    def delete(self, account):
        self.items.pop(account, None)


class QuotaTests(unittest.TestCase):
    def test_remaining_and_used(self):
        q = parse_who_am_i(response(pct=19), 'A@example.com')
        self.assertEqual(q['remaining_pct'], 19)
        self.assertEqual(q['used_pct'], 81)
        self.assertEqual(q['pct'], 81)
        self.assertEqual(q['plan'], '')
        self.assertEqual(q['resets_at'], '')

    def test_zero_and_full(self):
        for p in [0, 100]:
            self.assertEqual(parse_who_am_i(response(pct=p), 'a@example.com')['remaining_pct'], p)

    def test_invalid_percent_fail_closed(self):
        for p in ['19', -1, 101, None, True, float('nan')]:
            with self.subTest(p=p), self.assertRaises(QuotaError):
                parse_who_am_i(response(pct=p), 'a@example.com')

    def test_wrong_account(self):
        with self.assertRaises(QuotaError):
            parse_who_am_i(response('b@example.com'), 'a@example.com')

    def test_discover_uses_verified_official_identity_without_placeholder(self):
        vault=FakeVault()
        async def mock(email, stored, interactive):
            self.assertIsNone(email);self.assertIsNone(stored);self.assertTrue(interactive)
            return parse_who_am_i(response('Actual@example.com'), None), {'mock':True}
        manager=QuotaManager(vault,mock)
        self.assertEqual(manager.authorize_new(),{"ok":True,"email":"actual@example.com"})
        self.assertEqual(vault.writes,["actual@example.com"])
        self.assertTrue(manager.snapshot("actual@example.com")["official_ok"])

    def test_discover_rejects_unverified_identity(self):
        vault=FakeVault()
        async def mock(email, stored, interactive):
            return {"account":"a@example.com","official_ok":False}, {"mock":True}
        self.assertFalse(QuotaManager(vault,mock).authorize_new()["ok"])
        self.assertEqual(vault.writes,[])

    def test_nonmatching_grant_not_persisted(self):
        vault = FakeVault()
        async def mock(email, stored, interactive):
            return parse_who_am_i(response('b@example.com'), email), {'token': 'mock'}
        manager = QuotaManager(vault, mock)
        r = manager.refresh('a@example.com', interactive=True)
        self.assertFalse(r['official_ok'])
        self.assertEqual(vault.writes, [])

    def test_cached_account_isolated_and_fail_stale(self):
        vault = FakeVault()
        failing = False
        async def mock(email, stored, interactive):
            if failing:
                raise RuntimeError('fake_secret_from_remote')
            return parse_who_am_i(response(email, 0), email), {'mock': True}
        manager = QuotaManager(vault, mock)
        self.assertTrue(manager.refresh('a@example.com', interactive=True)['official_ok'])
        self.assertFalse(manager.snapshot('b@example.com')['official_ok'])
        failing = True
        r = manager.refresh('a@example.com')
        self.assertTrue(r['official_ok'])
        self.assertTrue(r['stale'])
        self.assertNotIn('fake_secret', str(r))
        self.assertEqual(r['remaining_pct'], 0)

    def test_browser_only_interactive_and_auth_required_stops_background(self):
        calls = []
        async def mock(email, stored, interactive):
            calls.append(interactive)
            if not interactive:
                raise ReauthorizationNeeded('需要授权')
            return parse_who_am_i(response(email), email), {'mock': True}
        manager = QuotaManager(FakeVault(), mock)
        self.assertTrue(manager.due('a@example.com'))
        self.assertTrue(manager.refresh('a@example.com')['auth_required'])
        self.assertFalse(manager.due('a@example.com'))
        self.assertTrue(manager.refresh('a@example.com', interactive=True)['official_ok'])
        self.assertEqual(calls, [False, True])

    def test_refresh_uses_same_account_grant_and_replaces_grant(self):
        vault = FakeVault()
        observed = []
        async def mock(email, stored, interactive):
            observed.append(stored)
            return parse_who_am_i(response(email), email), {'version': len(observed)}
        manager = QuotaManager(vault, mock)
        manager.refresh('a@example.com', interactive=True)
        manager.refresh('a@example.com', interactive=False)
        manager.refresh('b@example.com', interactive=True)
        self.assertEqual(observed, [None, {'version': 1}, None])
        self.assertEqual(vault.items['a@example.com'], {'version': 2})
        self.assertEqual(vault.items['b@example.com'], {'version': 3})
        manager.forget('a@example.com')
        self.assertNotIn('a@example.com', vault.items)
        self.assertIn('b@example.com', vault.items)
        self.assertTrue(manager.snapshot('a@example.com')['auth_required'])

    def test_persistent_cache_is_historical_isolated_and_has_no_grant(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "quota-cache.json"
            vault = FakeVault()
            async def mock(email, stored, interactive):
                q = parse_who_am_i(response(email, 0 if email == "a@example.com" else 61), email)
                q["some_secret"] = "never persist"
                return q, {"access_token": "mock-private"}
            m = QuotaManager(vault, mock, cache_path=path)
            m.refresh("a@example.com", interactive=True)
            m.refresh("b@example.com", interactive=True)
            self.assertNotIn("mock-private", path.read_text())
            self.assertNotIn("never persist", path.read_text())
            m2 = QuotaManager(vault, mock, cache_path=path)
            self.assertTrue(m2.snapshot("a@example.com")["stale"])
            self.assertEqual(m2.snapshot("a@example.com")["remaining_percent"], 0)
            self.assertEqual(m2.snapshot("b@example.com")["remaining_percent"], 61)
            self.assertFalse(m2.snapshot("unseen@example.com")["official_ok"])
            m2.forget("a@example.com")
            self.assertNotIn("a@example.com", path.read_text())
            self.assertIn("b@example.com", path.read_text())

    def test_remote_device_inventory_survives_failed_refresh_and_restart(self):
        a="11111111-1111-4111-8111-111111111111"
        b="22222222-2222-4222-8222-222222222222"
        mode="full"
        async def query(email,stored,interactive):
            q=parse_who_am_i(response(email,51),email)
            if mode=="full":
                q.update(device_inventory={a:{"name":"Online PC","status":"online","last_seen":"1s ago","app_version":"0.3.9"},
                                           b:{"name":"Offline PC","status":"offline","last_seen":"2 days ago","private":"not stored"}},
                         device_status_fetched_at="2027-01-01T07:00:00+00:00")
            elif mode=="empty":
                q.update(device_inventory={},device_status_fetched_at="2027-01-01T07:10:00+00:00")
            return q,{"access_token":"mock-private"}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"quota-cache.json"
            manager=QuotaManager(FakeVault(),query,cache_path=path)
            result=manager.refresh("a@example.com")
            self.assertEqual(set(result["device_inventory"]),{a,b})
            self.assertFalse(result["device_inventory_stale"])
            self.assertEqual(result["device_inventory"][b]["app_version"],"")
            self.assertEqual(result["device_inventory"][b]["last_seen"],"2 days ago")
            mode="failure"
            result=manager.refresh("a@example.com")
            self.assertEqual(set(result["device_inventory"]),{a,b})
            self.assertTrue(result["device_inventory_stale"])
            self.assertFalse(result["stale"]) # quota is fresh, device list is not
            self.assertNotIn("mock-private",path.read_text())
            self.assertNotIn("not stored",path.read_text())
            other=manager.refresh("b@example.com")
            self.assertNotIn("device_inventory",other)
            recovered=QuotaManager(FakeVault(),query,cache_path=path)
            self.assertTrue(recovered.snapshot("a@example.com")["stale"])
            self.assertEqual(set(recovered.snapshot("a@example.com")["device_inventory"]),{a,b})
            self.assertTrue(recovered.snapshot("a@example.com")["device_inventory_stale"])
            mode="empty"
            result=recovered.refresh("a@example.com")
            self.assertEqual(result["device_inventory"],{})
            self.assertFalse(result["device_inventory_stale"])

    def test_global_refresh_lock(self):
        entered, release = threading.Event(), threading.Event()
        async def mock(email, stored, interactive):
            entered.set()
            await asyncio.to_thread(release.wait, 5)
            return parse_who_am_i(response(email), email), {'mock': True}
        m = QuotaManager(FakeVault(), mock)
        t = threading.Thread(target=m.refresh, args=('a@example.com',))
        t.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertTrue(m.refresh('b@example.com')['busy'])
        finally:
            release.set()
            t.join(3)
            self.assertFalse(t.is_alive())

    def test_refresh_token_retained_when_omitted(self):
        from mcp.shared.auth import OAuthToken
        s = StagedStorage({'tokens': {'access_token': 'old', 'refresh_token': 'fake-refresh', 'token_type': 'Bearer'}})
        asyncio.run(s.set_tokens(OAuthToken(access_token='new', token_type='Bearer', expires_in=3600)))
        self.assertEqual(s.data['tokens']['refresh_token'], 'fake-refresh')
        self.assertTrue(s.data['expires_at'] > time.time())

    def test_live_sdk_refresh_transport_against_mock_official_server(self):
        import httpx
        from rdc_quota import _official_query
        calls = []
        tool_calls = []
        device_id = '11111111-1111-4111-8111-111111111111'
        device_error = False
        wrong_account = False
        def handler(request):
            calls.append((request.method, request.url.path))
            if request.url.path == '/token':
                self.assertIn(b'grant_type=refresh_token', request.content)
                return httpx.Response(200, json={'access_token': 'mock-new', 'token_type': 'Bearer',
                                                  'refresh_token': 'mock-rotated', 'expires_in': 3600})
            self.assertEqual(request.url.path, '/mcp')
            self.assertEqual(request.headers['authorization'], 'Bearer mock-new')
            if request.method != 'POST':
                return httpx.Response(405)
            msg = json.loads(request.content)
            if msg['method'] == 'initialize':
                return httpx.Response(200, json={'jsonrpc': '2.0', 'id': msg['id'], 'result': {
                    'protocolVersion': '2025-03-26', 'capabilities': {},
                    'serverInfo': {'name': 'Mock RDC', 'version': '0.0'}}})
            if msg['method'] == 'notifications/initialized':
                return httpx.Response(202)
            if msg['method'] == 'tools/list':
                return httpx.Response(200, json={'jsonrpc': '2.0', 'id': msg['id'], 'result': {'tools': [
                    {'name': 'who_am_i', 'inputSchema': {'type': 'object', 'properties': {}}},
                    {'name': 'list_devices', 'inputSchema': {'type': 'object', 'properties': {}}}]}})
            if msg['method'] == 'tools/call':
                tool = msg['params']['name']
                tool_calls.append(tool)
                if tool == 'who_am_i':
                    return httpx.Response(200, json={'jsonrpc': '2.0', 'id': msg['id'], 'result': {
                        'content': [{'type': 'text', 'text': json.dumps({'email': 'b@example.com' if wrong_account else 'a@example.com',
                                                                       'remote_calls_left_pct': 0})}]}})
                self.assertEqual(tool, 'list_devices')
                return httpx.Response(200, json={'jsonrpc': '2.0', 'id': msg['id'], 'result': {
                    'isError': device_error, 'content': [{'type': 'text', 'text':
                        'Desktop Commander devices\n\n1. DEMO\n   Status: Online\n   ID: ' + device_id + '\n   Last seen: 34s ago\n   App version: 0.3.9'}]}})
            raise AssertionError(msg['method'])
        client = httpx.AsyncClient
        def client_factory(**kwargs):
            self.assertEqual(kwargs.pop('proxy'), 'http://127.0.0.1:8123')
            self.assertFalse(kwargs['trust_env'])
            return client(transport=httpx.MockTransport(handler), **kwargs)
        data = {'tokens': {'access_token': 'mock-old', 'refresh_token': 'mock-refresh', 'token_type': 'Bearer'},
                'expires_at': time.time() - 3600,
                'client_info': {'client_id': 'mock-app', 'redirect_uris': ['http://127.0.0.1:3000/rdc-quota/oauth/callback'],
                                'token_endpoint_auth_method': 'none'}}
        with patch('httpx.AsyncClient', side_effect=client_factory):
            result, grant = asyncio.run(_official_query('a@example.com', data, False, proxy='http://127.0.0.1:8123'))
        self.assertEqual(result['remaining_pct'], 0)
        self.assertEqual(grant['tokens']['refresh_token'], 'mock-rotated')
        self.assertEqual(sum(path == '/token' for _, path in calls), 1)
        self.assertEqual(tool_calls, ['who_am_i', 'list_devices'])
        self.assertEqual(result['device_status'], {device_id: 'online'})
        self.assertIn('device_status_fetched_at', result)
        device_error = True
        tool_calls.clear()
        with patch('httpx.AsyncClient', side_effect=client_factory):
            result, _ = asyncio.run(_official_query('a@example.com', data, False, proxy='http://127.0.0.1:8123'))
        self.assertEqual(result['remaining_pct'], 0)
        self.assertNotIn('device_status', result)
        self.assertEqual(tool_calls, ['who_am_i', 'list_devices'])
        wrong_account = True
        tool_calls.clear()
        with patch('httpx.AsyncClient', side_effect=client_factory):
            with self.assertRaises(Exception):
                asyncio.run(_official_query('a@example.com', data, False, proxy='http://127.0.0.1:8123'))
        self.assertEqual(tool_calls, ['who_am_i'])

    def test_device_status_parser_strict(self):
        a = '11111111-1111-4111-8111-111111111111'
        b = '22222222-2222-4222-8222-222222222222'
        def result(text):
            return SimpleNamespace(isError=False, content=[SimpleNamespace(type='text', text=text)])
        text = f'Desktop Commander devices\n\n1. SAME-NAME\n   Status: Online\n   ID: {a}\n   Last seen: 34s ago\n   App version: 0.3.9\n\n2. SAME-NAME\n   Status: Offline\n   ID: {b}\n   Last seen: 10m ago'
        self.assertEqual(parse_device_status(result(text)), {a:'online', b:'offline'})
        for invalid in (text.replace(b, a), text.replace(b, 'not-a-uuid'),
                        text.replace('Status: Offline', 'Status: Unknown'),
                        text.replace(f'ID: {b}', 'No ID')):
            self.assertIsNone(parse_device_status(result(invalid)))
        self.assertIsNone(parse_device_status(result('No devices found')))

    def test_proxy_validation_and_propagation(self):
        requests = []
        async def mock(email, stored, interactive, proxy=None):
            requests.append(proxy)
            return parse_who_am_i(response(email), email), {'mock': True}
        manager = QuotaManager(FakeVault(), proxy='http://127.0.0.1:10808')
        with patch('rdc_quota._official_query', side_effect=mock):
            manager.refresh('a@example.com')
            manager.set_proxy('https://proxy.example.com:8443')
            manager.refresh('a@example.com')
            manager.set_proxy('')
            manager.refresh('a@example.com')
            with self.assertRaises(QuotaError):
                manager.set_proxy('socks5://localhost:1080')
            manager.refresh('a@example.com')
        self.assertEqual(requests, ['http://127.0.0.1:10808', 'https://proxy.example.com:8443', None, None])
        for bad in ['http://', 'http://proxy:99999', 'http://proxy:0', 'http://proxy/path', 'http://proxy?q=1', 'file:///tmp/x']:
            with self.subTest(bad=bad), self.assertRaises(QuotaError):
                normalize_proxy(bad)

    def test_browser_prompt_only_once(self):
        callback = LoopbackCallback()
        try:
            url = 'https://mcp.desktopcommander.app/authorize?' + urlencode({'state': 'first', 'redirect_uri': callback.uri})
            with patch('rdc_quota.webbrowser.open', return_value=True) as opener:
                asyncio.run(callback.open(url))
                with self.assertRaises(ReauthorizationNeeded):
                    asyncio.run(callback.open(url))
                self.assertEqual(opener.call_count, 1)
        finally:
            callback.close()

    def test_loopback_callback_state_and_path(self):
        callback = LoopbackCallback()
        try:
            callback.state = secrets.token_urlsafe()
            with self.assertRaises(HTTPError) as exc:
                urlopen(callback.uri + '?code=fake&state=wrong')
            self.assertEqual(exc.exception.code, 400)
            with urlopen(callback.uri + '?code=fake&state=' + callback.state) as res:
                self.assertEqual(res.status, 200)
            self.assertEqual(asyncio.run(callback.wait()), ('fake', callback.state))
        finally:
            callback.close()


if __name__ == '__main__':
    unittest.main()
