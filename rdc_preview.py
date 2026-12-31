"""Isolated native WebView preview. No official device files or runtime are read."""
from __future__ import annotations
from pathlib import Path
import tempfile
from rdc_quota import QuotaManager
from rdc_connections import normalize_email

DEMO_ID = "11111111-1111-4111-8111-111111111111"

class DemoQuota:
    def snapshot(self, email):
        if email == "new-demo@example.com":
            return {"official_ok": False, "account_email": email, "auth_required": True,
                    "reason": "演示：尚未授权额度"}
        other = email == "mac-demo@example.com"
        return {"official_ok": True, "account_email":email,"remaining_percent":19 if other else 68,
                "fetched_at":"演示数据", "stale":other, "demo":True,
                "resets_at":"每月1日 08:00 (UTC+8)", "reason":"演示数据，不是官方额度"}
    def due(self, email): return False
    def refresh(self, email, interactive=False): return self.snapshot(email)
    def forget(self, email): return None
    def set_proxy(self, proxy): return None

class PreviewCore:
    def __init__(self, account=None):
        self.account=account or "demo@example.com"
        self.data_dir=Path(tempfile.mkdtemp(prefix="rdc-preview-"))
        self.config={"proxy":"","autostart_agent":False,"desired_running":False,"quota_warning_threshold":20}
        self.quota=QuotaManager() if account else DemoQuota()
        self.devices={DEMO_ID:{"status":"authorized","email":self.account}}
        self.accounts={self.account:{"devices":[DEMO_ID]}}
        self.real_quota=bool(account)
        if not account:
            other="22222222-2222-4222-8222-222222222222"
            self.devices[other]={"status":"authorized","email":"mac-demo@example.com"}
            self.accounts["mac-demo@example.com"]={"devices":[other]}
            self.accounts["new-demo@example.com"]={"devices":[]}
    def register_account(self,email):
        try:
            email=normalize_email(email)
            self.accounts.setdefault(email, {"devices":[]})
            return {"ok":True,"email":email}
        except ValueError as exc:
            return {"ok":False,"error":str(exc)}
    def current_email(self): return self.account
    def fetch_official_quota(self): return self.quota.snapshot(self.account)
    def overview(self):
        return {"runtime":{"email":self.account,"device_id":DEMO_ID,"running":True,"managed":False,"external":True,"state":"external",
          "proxy_ok":None,"proxy":self.config["proxy"],"data_dir":"独立测试数据", "detail":"测试预览：未读取真实设备凭据，不控制任何远程进程"},
          "device":{"device_id":DEMO_ID,"name":"Windows 工作电脑（演示）","status":"authorized"},
          "quota":self.fetch_official_quota(),"usage":{"by_day":{"2026-01-01":12,"2026-01-02":4}},
          "account":{"email":self.account}}
    def scan_devices(self):
        return [{"device_id":did,"name":"Windows 工作电脑（演示）" if did==DEMO_ID else "MacBook（演示）",
                 "email":v["email"],"status":v["status"],"is_active":did==DEMO_ID,
                 "is_online":False,"token_state":"valid","token_text":"演示档案"}
                for did,v in self.devices.items()]
    def scan_accounts(self):
        devices=self.scan_devices()
        return [{"email":email,"devices":[d for d in devices if d["email"]==email],
                 "bound":[d for d in devices if d["email"]==email],
                 "is_current":email==self.account} for email in self.accounts]
    def read_log_tail(self,*args): return ["[DEMO] 状态面板演示；没有启动任何远程进程。\n"]
    def log_path(self,*args): return self.data_dir/"demo.log"
    def local_usage(self): return {"by_day":{"2026-01-01":12,"2026-01-02":4}}
    def save_config(self): pass
    def _blocked(self,*args,**kwargs):return {"ok":False,"error":"独立测试预览不执行设备或账号操作"}
    start=stop=restart=activate_account=activate_device=revoke_device=logout_current=delete_account=delete_device=start_auth=_blocked
