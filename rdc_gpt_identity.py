"""User-confirmed GPT identity metadata, keyed by existing association record.
Does not read browser sessions or guess GPT email from an RDC account.
"""
from __future__ import annotations
import json, os, tempfile, threading, hashlib
from datetime import datetime, timezone
from pathlib import Path
from rdc_connections import normalize_email

def normalize_identity(email, workspace=""):
    email=normalize_email(email)
    if not isinstance(workspace,str) or len(workspace.strip())>64 or any(ord(c)<32 for c in workspace):
        raise ValueError("工作区名称无效")
    return email,workspace.strip()

def identity_label(email,workspace=""):
    email,workspace=normalize_identity(email,workspace)
    key=email+(" / "+workspace if workspace else "")
    return key if len(key)<=64 else "GPT-"+hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]

class GPTIdentityStore:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.records={}
        try:
            raw=json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw,dict):
                for label,v in raw.items():
                    if not isinstance(label,str) or not 1<=len(label)<=64 or not isinstance(v,dict):continue
                    try:
                        email,workspace=normalize_identity(v.get("email"),v.get("workspace",""))
                        if v.get("confirmed") is True:self.records[label]={"email":email,"workspace":workspace,"confirmed":True,"confirmed_at":str(v.get("confirmed_at",""))[:48],"source":"browser_visible" if v.get("source")=="browser_visible" else "legacy_manual","workspace_visible":v.get("workspace_visible") is True}
                    except ValueError:continue
        except (OSError,ValueError,TypeError):pass

    def snapshot(self,label):
        with self.lock:return dict(self.records.get(label,{}))

    def validate(self,label,email,workspace="",confirmed=False):
        if not isinstance(label,str) or not 1<=len(label)<=64:raise ValueError("请选择已有 GPT 关联记录")
        if confirmed is not True:raise ValueError("请核对 GPT 邮箱后确认")
        email,workspace=normalize_identity(email,workspace)
        with self.lock:
            for k,v in self.records.items():
                if k!=label and v["email"]==email and v["workspace"].casefold()==workspace.casefold():
                    raise ValueError("此 GPT 邮箱与工作区已有记录，请选择该记录")
            return email,workspace

    def confirm(self,label,email,workspace="",confirmed=False,source="legacy_manual",workspace_visible=False):
        with self.lock:
            email,workspace=self.validate(label,email,workspace,confirmed)
            obj={"email":email,"workspace":workspace,"confirmed":True,"confirmed_at":datetime.now(timezone.utc).isoformat(),"source":"browser_visible" if source=="browser_visible" else "legacy_manual","workspace_visible":workspace_visible is True}
            updated=dict(self.records);updated[label]=obj
            self._save(updated);self.records=updated
            return dict(obj)

    def enrich(self, rows):
        out=[]
        rows=list(rows)
        known={row["label"] for row in rows}
        with self.lock:
            for label,value in self.records.items():
                if label not in known and value.get("source")=="browser_visible":
                    rows.append({"label":label,"checked_at":"","latest":[],"historical":[],"association_unread":True})
        for row in rows:
            label=row["label"];identity=self.snapshot(label)
            display=identity.get("email","")
            if display and identity.get("workspace"):display+=" / "+identity["workspace"]
            out.append({**row,"identity":identity,"display":display or "身份待确认（"+label+"）"})
        return out

    def _save(self,out):
        self.path.parent.mkdir(parents=True,exist_ok=True);tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.path.parent,prefix=self.path.name+".",suffix=".tmp",delete=False) as f:
                tmp=Path(f.name);json.dump(out,f,ensure_ascii=False,separators=(",",":"));f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
