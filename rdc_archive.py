"""Reversible, local-only removal of account, device and GPT association records."""
from __future__ import annotations
import json, os, tempfile, threading
from pathlib import Path
from rdc_connections import normalize_email
from rdc_inventory import route_key

KINDS={"account","device","workspace","relation"}

def record_id(kind,key,workspace=""):
    if kind not in KINDS or not isinstance(key,str):raise ValueError("记录无效")
    if kind=="account":key=normalize_email(key)
    elif kind=="device":
        if key.startswith("@unassigned|"):
            key="@unassigned|"+route_key("unknown@example.test",key.split("|",1)[1]).split("|",1)[1]
        else:key=route_key(*key.split("|",1))
    elif kind=="relation":
        key=normalize_email(key)
        if not isinstance(workspace,str) or not 1<=len(workspace)<=64:raise ValueError("GPT 记录无效")
    elif not 1<=len(key)<=64:raise ValueError("GPT 记录无效")
    return json.dumps([kind,key,workspace if kind=="relation" else ""],ensure_ascii=False,separators=(",",":"))

def _entry(kind,key,label,protected=False,workspace=""):
    return {"id":record_id(kind,key,workspace),"kind":kind,"key":key,"label":str(label)[:360],
            "protected":bool(protected),"workspace":workspace}

def catalog(accounts,inventory,workspaces,current_email="",current_id=""):
    current_email=str(current_email or "").casefold()
    current_id=str(current_id or "").lower()
    result=[]
    for a in accounts:
        email=a.get("email","")
        if email:
            result.append(_entry("account",email,email,email.casefold()==current_email or a.get("is_current")))
    for d in inventory:
        for r in d.get("routes",[]):
            key=r.get("key","")
            if not key:continue
            result.append(_entry("device",key,f"{r.get('name') or d.get('name')} · {r.get('email') or '未关联账号'} · {r.get('device_id')}",r.get("is_current_local") or (bool(current_id) and str(r.get("device_id")).lower()==current_id)))
    for w in workspaces:
        label=w.get("label")
        if not label:continue
        result.append(_entry("workspace",label,label))
        for email in dict.fromkeys(w.get("latest",[])+w.get("historical",[])):
            result.append(_entry("relation",email,f"{label} / {email}",workspace=label))
    return list({r["id"]:r for r in result}.values())

class RecordArchive:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.records={}
        try:
            raw=json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw,dict):
                for ident,r in raw.items():
                    if isinstance(r,dict) and ident==record_id(r["kind"],r["key"],r.get("workspace","")):
                        self.records[ident]=_entry(r["kind"],r["key"],r.get("label",""),workspace=r.get("workspace",""))
        except (ValueError,OSError,TypeError,KeyError):pass

    def snapshot(self):
        with self.lock:return {k:dict(v) for k,v in self.records.items()}

    def archive(self,ids,known):
        if not isinstance(ids,list) or not ids or len(ids)>500 or any(not isinstance(i,str) for i in ids):raise ValueError("请选择要移除的记录")
        by_id={r["id"]:r for r in known}
        if any(i not in by_id or by_id[i]["protected"] for i in ids):raise ValueError("选择中含正在使用或已变化的记录，请刷新后重试")
        with self.lock:
            out=self.snapshot()
            for i in ids:out[i]=by_id[i]
            self._save(out);self.records=out

    def restore(self,ids):
        if not isinstance(ids,list) or not ids or len(ids)>500 or any(not isinstance(i,str) for i in ids):raise ValueError("请选择要恢复的记录")
        with self.lock:
            out=self.snapshot()
            if any(i not in out for i in ids):raise ValueError("记录已变化，请刷新后重试")
            for i in ids:out.pop(i)
            self._save(out);self.records=out

    def reinstate(self,ids):
        """Explicit re-import or registration brings back the selected metadata only."""
        with self.lock:
            out=self.snapshot()
            for i in ids:out.pop(i,None)
            if out!=self.records:self._save(out);self.records=out

    def _save(self,out):
        self.path.parent.mkdir(parents=True,exist_ok=True);tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.path.parent,prefix=self.path.name+".",suffix=".tmp",delete=False) as f:
                tmp=Path(f.name);json.dump(out,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)

def visible_snapshot(accounts,local,inventory,workspaces,archive,current_email="",current_id=""):
    """Hide display records, never change remote authorization or promote history to latest."""
    archived=set(archive)
    current_email=str(current_email or "").casefold();current_id=str(current_id or "").lower()
    def account_hidden(email):
        try:return email.casefold()!=current_email and record_id("account",email) in archived
        except (ValueError,AttributeError):return False
    def route_hidden(email,did,active=False):
        if active or (current_id and str(did).lower()==current_id):return False
        if account_hidden(email):return True
        try:key=route_key(email,did) if email else "@unassigned|"+str(did).lower();return record_id("device",key) in archived
        except (ValueError,TypeError):return False
    def local_visible(d):return not route_hidden(d.get("email",""),d.get("device_id"),d.get("is_active"))
    rows=[]
    for a in accounts:
        if account_hidden(a.get("email","")) and not a.get("is_current"):continue
        def row_visible(d):return not route_hidden(a.get("email",""),d.get("device_id"),d.get("is_active"))
        bound=[d for d in a.get("bound",[]) if row_visible(d)]
        row={**a,"devices":[d for d in a.get("devices",[]) if row_visible(d)],"bound":bound}
        hidden=len(a.get("bound",[]))-len(bound)
        if hidden:row["removed_local_authorizations"]=hidden
        rows.append(row)
    inv=[]
    for d in inventory:
        routes=[r for r in d.get("routes",[]) if not route_hidden(r.get("email",""),r.get("device_id"),r.get("is_current_local"))]
        if not routes:continue
        states=[r.get("status") for r in routes]
        state="online" if "online" in states else "offline" if all(s=="offline" for s in states) else "unknown"
        inv.append({**d,"routes":routes,"status":state,"is_current_local":any(r.get("is_current_local") for r in routes)})
    scopes=[]
    for w in workspaces:
        label=w["label"]
        if record_id("workspace",label) in archived:continue
        def visible(email):return not account_hidden(email) and record_id("relation",email,label) not in archived
        scopes.append({**w,"latest":[e for e in w.get("latest",[]) if visible(e)],"historical":[e for e in w.get("historical",[]) if visible(e)]})
    return rows,[d for d in local if local_visible(d)],inv,scopes
