import json
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch
from rdc_runtime_status import LogClock, LogHealth, ConnectionState, official_device_state
from rdc_runtime import ManagedRuntime, DEFAULT_AGENT_VERSION, BOOTSTRAP

A='11111111-1111-4111-8111-111111111111'
B='22222222-2222-4222-8222-222222222222'
EMAIL='a@example.test'

class RuntimeStatusTests(unittest.TestCase):
    def test_real_039_timeline(self):
        h=LogHealth()
        for line in [
          '[DEBUG] Registering device as offline until the channel proves otherwise',
          '✅ Channel subscribed', '✅ Device ready (device '+A+')',
          'Status: Online','Keep this Terminal running. You can minimize it.',
          'Press Ctrl+C to disconnect.',
          '[DEBUG] channel state: joined — socket=open(-) ch=joined attempt=0',
          '⚠️ Presence not acknowledged (timed out) — retrying in ~1 min; tool calls are unaffected',
          '[MQTT] Receiver disconnected; scheduling a retry']:
            h.feed(line,'2027-01-02T02:27:15+00:00')
        self.assertTrue(h.snapshot(A)['ready'])
        self.assertFalse(h.snapshot(B)['ready'])
        h.feed('[10:27:25] [DEBUG] channel state: errored — socket=open(-) ch=errored attempt=0')
        self.assertEqual(h.snapshot(A)['phase'],'reconnecting')
        h.feed('✅ Channel subscribed (recovered after 1 attempt)')
        self.assertFalse(h.snapshot(A)['ready'])
        h.feed('[10:27:30] ✅ Device ready (device '+A+')')
        self.assertTrue(h.snapshot(A)['ready'])
        h.feed('❌ Could not restart local Desktop Commander MCP: Connection closed')
        self.assertFalse(h.snapshot(A)['ready'])
        h.feed('♻️  Local Desktop Commander MCP restarted; device is online again')
        self.assertTrue(h.snapshot(A)['ready'])
        h.feed('This device is now offline for remote calls; local tools still work.')
        self.assertEqual(h.snapshot(A)['phase'],'failed')

    def test_clock_preserves_event_time_across_midnight(self):
        start=datetime(2027,1,2,23,58).astimezone()
        c=LogClock(start.timestamp())
        one=datetime.fromisoformat(c.stamp('[23:59:00] ✅ Device ready (device '+A+')',''))
        two=datetime.fromisoformat(c.stamp('[00:01:00] ordinary log',''))
        self.assertEqual((two-one).total_seconds(),120)
        h=LogHealth()
        h.feed('[23:59:00] ✅ Device ready (device '+A+')',one.isoformat())
        h.feed('[00:01:00] ordinary log',two.isoformat())
        self.assertEqual(h.snapshot(A)['ready_at'],one.isoformat())

    def test_older_offline_does_not_override_new_local_ready(self):
        now=datetime.now(timezone.utc); before=(now-timedelta(seconds=20)).isoformat()
        after=(now+timedelta(seconds=1)).isoformat()
        h={'ready':True,'phase':'ready','ready_at':now.isoformat()}
        c=ConnectionState()
        self.assertEqual(c.resolve((A,1),True,False,h,'offline',before,True),'online')
        self.assertEqual(c.resolve((A,1),True,False,h,None,'',True),'online')
        self.assertEqual(c.resolve((A,1),True,False,h,'offline',after,True),'reconnecting')
        self.assertEqual(c.resolve((A,1),True,False,h,None,'',True),'reconnecting')
        for _ in range(5):
            self.assertEqual(c.resolve((A,1),True,False,h,'offline',after,True),'reconnecting')
        self.assertEqual(c.resolve((A,1),True,False,h,'offline',(now+timedelta(seconds=45)).isoformat(),True),'offline')
        self.assertEqual(c.resolve((A,1),True,False,h,'online',(now+timedelta(seconds=46)).isoformat(),True),'online')
        self.assertEqual(c.resolve((B,2),True,False,h,None,'',True),'online')

    def test_device_cache_freshness_is_independent_and_exact(self):
        now=datetime.now(timezone.utc)
        q={'official_ok':True,'account_email':EMAIL,'device_status':{A:'online',B:'offline'},
           'device_status_fetched_at':now.isoformat(),'stale':False}
        self.assertEqual(official_device_state(q,EMAIL,A,now)[0],'online')
        self.assertEqual(official_device_state(q,EMAIL,B,now)[0],'offline')
        self.assertIsNone(official_device_state(q,'b@example.test',A,now)[0])
        q['device_inventory_stale']=True
        self.assertIsNone(official_device_state(q,EMAIL,A,now)[0])
        q['device_inventory_stale']=False
        self.assertIsNone(official_device_state(q,EMAIL,A,now+timedelta(seconds=121))[0])

    def test_existing_exact_npx_cache_is_reused_without_install(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); cache=root/'cache'
            base=cache/'_npx'/'mock'/'node_modules'/'@wonderwhy-er'/'desktop-commander'
            (base/'dist').mkdir(parents=True)
            (base/'dist'/'index.js').write_text('// fake local cli')
            (base/'package.json').write_text(json.dumps({'name':'@wonderwhy-er/desktop-commander','version':DEFAULT_AGENT_VERSION,'bin':{'desktop-commander':'dist/index.js'}}))
            with patch.dict(os.environ,{'npm_config_cache':str(cache)}):
                r=ManagedRuntime(root/'app')
                self.assertEqual(r._client_entry(DEFAULT_AGENT_VERSION),base/'dist'/'index.js')
                self.assertIsNone(r._client_entry('0.0.1'))

    def test_incremental_log_does_not_lose_readiness_on_long_output(self):
        with tempfile.TemporaryDirectory() as d:
            r=ManagedRuntime(Path(d));r.owned=lambda:MagicMock(pid=9)
            r.log.write_text('Device ready (device '+A+')\n')
            self.assertTrue(r.ready(A))
            with r.log.open('a') as f:
                for _ in range(500):f.write('ordinary log line\n')
            self.assertTrue(r.ready(A))
            with r.log.open('a') as f:f.write('Channel closed — socket=closed\n')
            self.assertFalse(r.ready(A))
            r.log.write_text('Device ready (device '+B+')\n')
            self.assertFalse(r.ready(A));self.assertTrue(r.ready(B))

@unittest.skipUnless(shutil.which('node'),'requires Node')
class BootstrapTests(unittest.TestCase):
    def test_cold_staging_and_warm_local_launch_without_network(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            npm=root/'mock-npm.cjs'
            count=root/'count'
            npm.write_text('''const fs=require('fs'),p=require('path');const a=process.argv.slice(2);
const stage=a[a.indexOf('--prefix')+1];const dir=p.join(stage,'node_modules','@wonderwhy-er','desktop-commander');
fs.appendFileSync(%s,'1');fs.mkdirSync(p.join(dir,'dist'),{recursive:true});
fs.writeFileSync(p.join(dir,'package.json'),JSON.stringify({name:'@wonderwhy-er/desktop-commander',version:'0.3.9',bin:{'desktop-commander':'dist/index.js'}}));
fs.writeFileSync(p.join(dir,'dist','index.js'),"console.log('Device ready (device %s)');");'''%(json.dumps(str(count)),A))
            args=[shutil.which('node'),'-e',BOOTSTRAP,str(npm),str(root/'client'),DEFAULT_AGENT_VERSION]
            first=subprocess.run(args,capture_output=True,text=True,timeout=25)
            self.assertEqual(first.returncode,0,first.stderr)
            self.assertIn('preparing official client',first.stdout)
            self.assertIn('Device ready (device '+A+')',first.stdout)
            npm.unlink()
            second=subprocess.run(args,capture_output=True,text=True,timeout=25)
            self.assertEqual(second.returncode,0,second.stderr)
            self.assertNotIn('preparing official client',second.stdout)
            self.assertEqual(count.read_text(),'1')
            r=ManagedRuntime(root);r.client_root=root/'client'
            self.assertTrue(r._client_entry(DEFAULT_AGENT_VERSION).is_file())

if __name__=='__main__': unittest.main()
