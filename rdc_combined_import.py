"""Explicit native combined read. No browser profile, password or session access."""
from __future__ import annotations
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import threading
import time
from rdc_gpt_bridge import GPT_ACCOUNT_URL, TTL, validated_emails, validated_identity
from rdc_gpt_import import HEADER
from rdc_native_import import BASE, BROWSERS, NativeImportSession

ERRORS = {
    "tab-or-url": "请打开本次 GPT 账户页，登录目标账号后重试。",
    "login": "请先在 EgoLite 登录目标 GPT 账号，再重新读取。",
    "identity": "尚未明确识别 GPT 邮箱，请确认账户页已加载。",
    "navigation": "未能安全打开 RDC 详情页，请重试或选择备用读取方式。",
    "navigation-back": "未能返回账户页核对，请重新读取。",
    "detail-tab": "没有确认同一标签页的 RDC 详情，请重新读取。",
    "account-tab": "没有确认同一标签页的 GPT 账户，请重新读取。",
    "changed": "读取期间 GPT 账号、工作区或标签页发生变化，请重新读取。",
    "unsupported": "当前浏览器未完成原生读取，请重试或选择备用读取方式。",
    "timeout": "本次读取超时，请重试。",
    "permission": "请在 Mac 的系统设置 → 隐私与安全性 → 辅助功能中允许 RDC Tools，再返回重新读取。",
}

def flow_supported():
    if sys.platform == "darwin":
        from rdc_mac_native import supported
        return supported()
    return sys.platform == "win32" and all((BASE/"native-import"/name).is_file()
               for name in ("ReadGptFlow.exe","GptFlowOverlay.exe"))

def ego_executable():
    # Existing installed SDK only. Do not install or modify browser at runtime.
    candidate=shutil.which("ego-browser")
    return Path(candidate) if candidate and Path(candidate).is_file() else None

def available_browsers():
    from rdc_native_import import installed_browsers
    rows=[]
    for k in installed_browsers():
        if k in ("chrome","msedge"):
            rows.append({"id":k,"name":BROWSERS[k],"native":flow_supported()})
    if ego_executable():
        rows.append({"id":"ego","name":"EgoLite","native":True})
    return rows

def validated_read(payload, expected_browser):
    if not isinstance(payload,dict):raise ValueError("invalid response")
    if payload.get("ok") is not True:
        return {"ok":False,"code":payload.get("code") if payload.get("code") in ERRORS or payload.get("code")=="cancelled" else "unsupported"}
    browser=payload.get("browser")
    if browser!=expected_browser or browser not in ("chrome","msedge","ego"):
        raise ValueError("browser mismatch")
    identity=validated_identity(payload.get("identity"))
    identity_only=payload.get("identity_only") is True
    if identity_only:
        if payload.get("emails") not in ([],None):raise ValueError("unexpected emails")
        emails=[]
    else:emails=validated_emails(payload.get("emails"))
    return {"ok":True,"browser":browser,"identity":identity,"identity_only":identity_only,
            "text":HEADER+"\n"+"\n".join(emails),"count":len(emails)}

def _read(flow, cancelled, deadline, browser, phase=lambda _:None):
    if cancelled.is_set():return {"ok":False,"code":"changed"}
    if sys.platform == "darwin" and browser in ("chrome","msedge"):
        from rdc_mac_native import read
        try: return validated_read(read(flow,cancelled,deadline,browser,phase),browser)
        except (ValueError,TypeError): return {"ok":False,"code":"unsupported"}
    try:
        if browser=="ego":
            exe=ego_executable()
            script=BASE/"browser-import"/"ego-read.mjs"
            if exe is None or not script.is_file():return {"ok":False,"code":"unsupported"}
            args=[str(exe),"nodejs","-e",f"await (await import({json.dumps(script.resolve().as_uri())})).run({json.dumps(flow)})"]
        else:
            args=[str(BASE/"native-import"/"GptFlowOverlay.exe"),flow]
        with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as child:
            while not cancelled.is_set() and time.monotonic()<deadline:
                try:
                    raw,_=child.communicate(timeout=.25)
                    if len(raw)>32000 or child.returncode:return {"ok":False,"code":"unsupported"}
                    value=raw.decode("utf-8-sig")
                    if browser=="ego":
                        lines=[s[len("RDC_RESULT:"):] for s in value.splitlines() if s.startswith("RDC_RESULT:")]
                        if len(lines)!=1:raise ValueError("invalid SDK receipt")
                        value=lines[0]
                    return validated_read(json.loads(value),browser)
                except subprocess.TimeoutExpired:continue
            child.kill();child.communicate()
            return {"ok":False,"code":"changed" if cancelled.is_set() else "timeout"}
    except (OSError,ValueError,TypeError,UnicodeError):return {"ok":False,"code":"unsupported"}

class CombinedImportSession(NativeImportSession):
    def open(self,request,target="identity",browser="default"):
        if not isinstance(request,str) or not 1<=len(request)<=80 or target!="identity" or browser not in ("chrome","msedge","ego"):
            raise ValueError("请选择 Chrome、Edge 或 EgoLite 后重新读取。")
        if browser=="ego":
            if ego_executable() is None:raise ValueError("未找到 EgoLite，请选择已安装的浏览器。")
        elif not flow_supported():
            raise ValueError("当前系统不支持原生读取。")
        elif sys.platform == "darwin":
            from rdc_mac_native import permission
            if not permission(prompt=True):
                raise ValueError(ERRORS["permission"])
        self.cancel()
        previous=self.thread
        if previous and previous.is_alive():previous.join(1.0)
        signal=threading.Event();flow=secrets.token_urlsafe(18)
        with self.lock:
            self.request,self.flow,self.signal,self.result=request,flow,signal,None
            self.status,self.expires="waiting",time.monotonic()+TTL
            deadline=self.expires
        self.thread=threading.Thread(target=self._listen_combined,args=(request,flow,signal,deadline,browser),daemon=True)
        self.thread.start()
        return GPT_ACCOUNT_URL+"#rdc-tools-import="+flow
    def _listen_combined(self,request,flow,signal,deadline,browser):
        def phase(state):
            with self.lock:
                if self.request==request and not signal.is_set(): self.status=state
        result=_read(flow,signal,deadline,browser,phase)
        with self.lock:
            if self.request!=request or signal.is_set():return
            self.result=result
            self.status="done" if result.get("ok") else "failed"
    def poll(self,request):
        with self.lock:
            if self.request==request and self.status=="failed" and self.result:
                code=self.result.get("code")
                self.cancel(request)
                return {"ok":False,"error":"本次读取已取消。" if code=="cancelled" else ERRORS.get(code,ERRORS["unsupported"])}
        return super().poll(request)
