"""Regression with isolated fake credentials and process adapter; never starts real CLI."""
import base64
import json
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch, MagicMock

import rdc_core
from rdc_core import RDCore, atomic_write_json
from rdc_runtime import ManagedRuntime


def fake_credential(device_id, email):
    payload = base64.urlsafe_b64encode(json.dumps({"email":email,"sub":"test","exp":time.time()+3600}).encode()).decode().rstrip("=")
    return {"deviceId":device_id,"session":{"access_token":"x."+payload+".x","refresh_token":"fake"}}

class FakeRuntime:
    def __init__(self, core):
        self.core=core
        self.running=True
        self.ext=False
        self.stop_count=0
        self.starts=[]
        self.fail_device=None
    def owned(self): return MagicMock(pid=123) if self.running else None
    def external(self): return [MagicMock(pid=876)] if self.ext else []
    def stop(self):
        self.stop_count+=1
        self.running=False
        return {"ok":True}
    def start(self, proxy="",version=None):
        self.starts.append((proxy,version))
        self.running=True
        return {"ok":True}
    def ready(self, device):
        return self.running and device != self.fail_device and self.core.current_credential().get("deviceId")==device

class CoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.device=self.root/"official"/"device.json"
        self.old=str(uuid.uuid4());self.new=str(uuid.uuid4())
        self.patchers=[patch.object(rdc_core,"DEVICE_JSON",self.device),patch.object(rdc_core,"DEVICE_DIR",self.device.parent),patch.object(rdc_core,"MQTT_DIR",self.device.parent/".mqtt")]
        for p in self.patchers:p.start();self.addCleanup(p.stop)
        atomic_write_json(self.device,fake_credential(self.old,"old@example.com"))
        self.core=RDCore(self.root/"app",start_background=False)
        self.core._upsert_credential(fake_credential(self.old,"old@example.com"),"浏览器授权")
        self.core._upsert_credential(fake_credential(self.new,"new@example.com"),"浏览器授权")
        self.runtime=FakeRuntime(self.core);self.core.runtime=self.runtime
        self.core.wait_ready=lambda timeout,expect_device: {"ok": self.runtime.ready(expect_device)}
    def tearDown(self):self.tmp.cleanup()
    def test_expired_local_record_explicit_delete_protection(self):
        self.assertFalse(self.core.delete_device(self.old,allow_expired=True)["ok"])
        self.assertFalse(self.core.delete_device(self.new,allow_expired=True)["ok"])
        cred=fake_credential(self.new,"new@example.com")
        payload=base64.urlsafe_b64encode(json.dumps({"email":"new@example.com","exp":time.time()-100}).encode()).decode().rstrip("=")
        cred["session"]["access_token"]="x."+payload+".x"
        atomic_write_json(self.core.data_dir/"profiles"/f"{self.new}.json",cred)
        self.assertFalse(self.core.delete_device(self.new)["ok"])
        self.assertTrue(self.core.delete_device(self.new,allow_expired=True)["ok"])
        self.assertNotIn(self.new,self.core.devices)
        self.assertEqual(self.core.current_credential()["deviceId"],self.old)
        self.assertEqual(self.runtime.stop_count,0)

    def test_current_account_cannot_delete_even_if_index_unbound(self):
        self.core.accounts["old@example.com"]["devices"]=[]
        self.assertFalse(self.core.delete_account("old@example.com")["ok"])
        self.assertIn("old@example.com",self.core.accounts)

    def test_external_cannot_switch(self):
        self.runtime.ext=True
        self.assertFalse(self.core.activate_device(self.new)["ok"])
        self.assertEqual(self.runtime.stop_count,0)
        self.assertEqual(self.core.current_credential()["deviceId"],self.old)
    def test_register_account_without_authorization(self):
        result=self.core.register_account("New-Quota@example.com")
        self.assertTrue(result["ok"])
        self.assertEqual(self.core.accounts["new-quota@example.com"]["devices"], [])
        self.assertFalse(self.core.activate_account("new-quota@example.com")["ok"])
        self.assertEqual(self.runtime.stop_count,0)
        self.assertEqual(self.core.current_credential()["deviceId"],self.old)

    def test_account_device_mismatch_and_external_blocked(self):
        self.assertFalse(self.core.activate_account("new@example.com", self.old)["ok"])
        self.runtime.ext=True
        self.assertFalse(self.core.activate_account("new@example.com", self.new)["ok"])
        self.assertEqual(self.runtime.stop_count,0)

    def test_account_switch_rejects_mismatching_profile_identity(self):
        atomic_write_json(self.core.data_dir/"profiles"/f"{self.new}.json",fake_credential(self.new,"another@example.com"))
        result=self.core.activate_account("new@example.com",self.new)
        self.assertFalse(result["ok"])
        self.assertEqual(self.runtime.stop_count,0)

    def test_account_switch_uses_existing_rollback(self):
        self.runtime.fail_device=self.new
        result=self.core.activate_account("new@example.com")
        self.assertFalse(result["ok"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(self.core.current_credential()["deviceId"],self.old)
        self.runtime.fail_device=None
        self.assertTrue(self.core.activate_account("new@example.com")["ok"])
        self.assertEqual(self.core.current_credential()["deviceId"],self.new)

    def test_multiple_devices_require_explicit_selection(self):
        another=str(uuid.uuid4())
        self.core._upsert_credential(fake_credential(another,"new@example.com"),"浏览器授权")
        result=self.core.activate_account("new@example.com")
        self.assertFalse(result["ok"])
        self.assertTrue(result["select_device"])
        self.assertEqual(self.runtime.stop_count,0)
        self.assertTrue(self.core.activate_account("new@example.com", self.new)["ok"])

    def test_failed_switch_rolls_back(self):
        self.runtime.fail_device=self.new
        r=self.core.activate_device(self.new)
        self.assertFalse(r["ok"]);self.assertTrue(r["rolled_back"])
        self.assertEqual(self.core.current_credential()["deviceId"],self.old)
        self.assertEqual(len(self.runtime.starts),2)
    def test_switch_success(self):
        r=self.core.activate_device(self.new)
        self.assertTrue(r["ok"])
        self.assertEqual(self.core.current_credential()["deviceId"],self.new)
    def test_stop_is_persisted(self):
        self.core.clear_suppress(); self.core.stop()
        self.assertTrue(self.core.is_suppressed())
        self.assertFalse(json.loads(self.core.config_path.read_text())["desired_running"])
    def test_watchdog_never_restarts_live_or_explicitly_stopped(self):
        self.core.config.update(desired_running=True,autostart_agent=True)
        self.core._watchdog_tick({"running":True, "state":"offline"})
        self.assertFalse(self.runtime.starts)
        self.runtime.running=False
        self.core.config["autostart_agent"]=False
        self.core._watchdog_tick({"running":False, "state":"offline"})
        self.assertFalse(self.runtime.starts)
        self.core.config["autostart_agent"]=True
        self.core.config["desired_running"]=False
        self.core._watchdog_tick({"running":False, "state":"offline"})
        self.assertFalse(self.runtime.starts)
        self.core.config["desired_running"]=True
        self.core._watchdog_tick({"running":False, "state":"offline"})
        self.assertEqual(len(self.runtime.starts),1)
        self.runtime.running=False
        self.core._watchdog_tick({"running":False, "state":"offline"})
        self.assertEqual(len(self.runtime.starts),1)
    def test_windows_gate_requires_all_signals_and_manual_start_is_independent(self):
        self.runtime.running=False
        self.core.config.update(autostart_agent=True,desired_running=True,startup_wait_network=True)
        gate=self.core._network_gate
        gate.local_ready=lambda:(False,"tun")
        with patch.object(rdc_core,"is_windows",return_value=True), patch.object(self.core,"_network_gate_probe",return_value=200) as remote:
            self.core._watchdog_tick({"running":False,"state":"offline"})
            self.assertFalse(self.runtime.starts)
            self.assertEqual(self.core.runtime_status()["state"],"waiting_network")
            remote.assert_not_called()
            gate.local_ready=lambda:(True,"")
            gate.next_check=0
            remote.return_value=503
            self.core._watchdog_tick({"running":False,"state":"waiting_network"})
            self.assertFalse(self.runtime.starts)
            gate.next_check=0
            remote.return_value=200
            self.core._watchdog_tick({"running":False,"state":"waiting_network"})
            self.assertEqual(len(self.runtime.starts),1)
            self.runtime.running=False
            gate.local_ready=lambda:(False,"tun")
            self.assertTrue(self.core.start()["ok"])
            self.assertEqual(len(self.runtime.starts),2)
    def test_restart_rejected_while_starting(self):
        self.runtime.fail_device=self.old
        self.runtime.running=True
        self.assertFalse(self.core.restart()["ok"])
        self.assertEqual(self.runtime.stop_count,0)
    def test_proxy_passed(self):
        self.core.config["proxy"]="http://localhost:9999"
        self.core.start();self.assertEqual(self.runtime.starts[-1][0],"http://localhost:9999")
    def test_revoked_not_reimported(self):
        self.core.devices[self.old]["status"]="revoked";self.core._save_indices()
        self.assertIsNone(self.core._upsert_credential(fake_credential(self.old,"old@example.com"),"旧备份"))
        self.assertEqual(self.core.devices[self.old]["status"],"revoked")
    def test_malformed_device_id_rejected(self):
        self.assertIsNone(self.core._upsert_credential(fake_credential("../x","test@example.com"),"浏览器授权"))
    def test_reassign_old_relation(self):
        self.core._upsert_credential(fake_credential(self.old,"fresh@example.com"),"浏览器授权")
        self.assertNotIn(self.old,self.core.accounts["old@example.com"]["devices"])
    def test_revoke_active_external_is_blocked(self):
        self.runtime.ext=True
        self.assertFalse(self.core.revoke_device(self.old)["ok"])
    def test_second_mutation_is_blocked(self):
        import threading
        self.core._operation_lock.acquire()
        try:
            out=[]
            t=threading.Thread(target=lambda:out.append(self.core.start()))
            t.start();t.join()
            self.assertFalse(out[0]["ok"])
        finally:self.core._operation_lock.release()

class RuntimeTests(unittest.TestCase):
    def test_no_owned_external_no_kill(self):
        with tempfile.TemporaryDirectory() as d:
            r=ManagedRuntime(Path(d))
            r.owned=lambda:None;r.external=lambda:[MagicMock(pid=100)]
            self.assertFalse(r.stop()["ok"])
            self.assertFalse(r.start()["ok"])
    def test_stale_log_no_ready(self):
        with tempfile.TemporaryDirectory() as d:
            r=ManagedRuntime(Path(d));r.owned=lambda:MagicMock()
            r.log.write_text("Device ready (device old)\n")
            self.assertFalse(r.ready("new"))
            self.assertTrue(r.ready("old"))
            r.log.write_text("Device ready (device old)\nDisconnected\n")
            self.assertFalse(r.ready("old"))


class RealProcessIsolationTests(unittest.TestCase):
    def test_managed_stop_preserves_external_process(self):
        import subprocess
        import sys
        import psutil
        with tempfile.TemporaryDirectory() as d:
            r=ManagedRuntime(Path(d))
            args=[sys.executable,"-c","import time;time.sleep(30)","desktop-commander","remote"]
            managed=subprocess.Popen(args);external=subprocess.Popen(args)
            try:
                r.record.write_text(json.dumps({"pid":managed.pid,"created":psutil.Process(managed.pid).create_time()}))
                self.assertEqual(r.owned().pid,managed.pid)
                self.assertIn(external.pid,[p.pid for p in r.external()])
                self.assertTrue(r.stop()["ok"])
                managed.wait(timeout=3)
                self.assertIsNone(external.poll())
                self.assertFalse(r.stop()["ok"])
                self.assertIsNone(external.poll())
            finally:
                for proc in (managed,external):
                    if proc.poll() is None:proc.terminate()
                    proc.wait(timeout=5)

if __name__=="__main__": unittest.main()
