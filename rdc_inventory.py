"""Read-only device inventory and operator-confirmed physical-device group metadata."""
from __future__ import annotations
import json, math, os, re, tempfile, threading, uuid
from pathlib import Path
from rdc_connections import normalize_email

UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def route_key(email,did):
    email=normalize_email(email)
    if not isinstance(did,str) or not UUID.fullmatch(did):
        raise ValueError("设备编号不合法。")
    return email+"|"+did.lower()


def _clean(value,limit):
    return "".join(c for c in str(value or "") if ord(c)>=32 and ord(c)!=127)[:limit]


def workspaces(accounts):
    """Labels are user-supplied GPT/workspace names, not identity assertions.
    Newest import batch is the latest snapshot; absent prior entries remain history.
    """
    labels={}
    for row in accounts:
        try: email=normalize_email(row.get("email"))
        except ValueError: continue
        record=row.get("gpt_connection") or {}
        for item in record.get("imports") or []:
            if not isinstance(item,dict) or not isinstance(item.get("label"),str) or not item["label"]:
                continue
            label=item["label"][:64]
            at=_clean(item.get("checked_at"),48)
            batch=_clean(item.get("batch_id"),32)
            # Each imported workspace relationship was explicitly confirmed at
            # that import. A later unscoped manual note cannot invalidate the
            # relationship in another GPT account.
            labels.setdefault(label,[]).append({"email":email,"checked_at":at,"batch_id":batch})
    result=[]
    for label, rows in sorted(labels.items(),key=lambda x:x[0].casefold()):
        newest=max(rows,key=lambda x:(x["checked_at"],x["batch_id"]))
        latest=[x["email"] for x in rows if x["checked_at"]==newest["checked_at"] and x["batch_id"]==newest["batch_id"]]
        historical=[x["email"] for x in rows if x["email"] not in latest]
        result.append({"label":label,"checked_at":newest["checked_at"],"latest":sorted(set(latest)),
                       "historical":sorted(set(historical))})
    return result


def build_inventory(accounts, local_devices, runtime, groups=None):
    routes={}
    accounts_by={}
    for row in accounts:
        try: email=normalize_email(row.get("email"))
        except ValueError: continue
        accounts_by[email]=row
    def get_route(email,did,allow_unassigned=False):
        try: key=route_key(email,did)
        except ValueError:
            if not allow_unassigned or email or not isinstance(did,str) or not UUID.fullmatch(did):
                return None
            email="";key="@unassigned|"+did.lower()
        if key not in routes:
            routes[key]={"key":key,"email":key.split("|",1)[0] if email else "","device_id":did.lower(),"name":"未命名设备",
                         "local_credential":False,"is_current_local":False,"status":"unknown","last_seen":"",
                         "app_version":"","status_fetched_at":"","record_source":"local_metadata","token_state":"unknown"}
        return routes[key]
    for row in local_devices:
        r=get_route(row.get("email"),row.get("device_id"),allow_unassigned=True)
        if not r: continue
        r.update(name=_clean(row.get("name"),100) or "未命名设备",
                 local_credential=row.get("status")=="authorized" and row.get("token_state") in ("valid","expiring"),
                 token_state=_clean(row.get("token_state"),20),record_source="local_metadata")
    for email,row in accounts_by.items():
        q=row.get("quota") or {}
        if q.get("official_ok") is not True or str(q.get("account_email") or q.get("account") or "").casefold()!=email:
            continue
        data=q.get("device_inventory")
        if not isinstance(data,dict):
            # Compatibility: old in-memory status-only results still provide exact IDs.
            states=q.get("device_status")
            data={k:{"status":v} for k,v in states.items()} if isinstance(states,dict) else {}
        for did,info in data.items():
            if not isinstance(info,dict): continue
            r=get_route(email,did)
            if not r: continue
            state=info.get("status")
            fresh=not q.get("stale") and not q.get("device_inventory_stale") and bool(q.get("device_status_fetched_at")) and state in ("online","offline")
            r.update(name=_clean(info.get("name"),100) or r["name"],status=state if fresh else "unknown",
                     last_seen=_clean(info.get("last_seen"),80),app_version=_clean(info.get("app_version"),32),
                     status_fetched_at=_clean(q.get("device_status_fetched_at"),48),status_pending=not fresh and bool(q.get("device_status_fetched_at")),
                     record_source="official_list")
    r=get_route(runtime.get("email"),runtime.get("device_id"))
    if r:
        r["is_current_local"]=True
        r["name"]=_clean(runtime.get("device_name"),100) or r["name"]
        # Only the exact current route receives the unified local live status.
        # Other devices (including same-name records) keep official snapshots.
        state = runtime.get("state")
        if runtime.get("managed") is True or (runtime.get("running") is False and not runtime.get("external")):
            if state in ("online", "offline"):
                r.update(status=state, status_pending=False)
            elif state in ("starting", "connecting", "reconnecting"):
                r.update(status="unknown", status_pending=True)
            elif state in ("stopped", "paused"):
                r.update(status="offline", status_pending=False)
    for r in routes.values():
        q=accounts_by.get(r["email"],{}).get("quota") or {}
        pct=q.get("remaining_percent",q.get("remaining_pct"))
        if (q.get("official_ok") is True and not q.get("demo") and str(q.get("account_email") or q.get("account") or "").casefold()==r["email"]
                and not isinstance(pct,bool) and isinstance(pct,(int,float)) and math.isfinite(pct) and 0<=pct<=100):
            r["quota_percent"]=pct
            r["quota_state"]="historical" if q.get("stale") else "fresh"
        else:
            r["quota_percent"]=None;r["quota_state"]="unknown"
    used=set();devices=[]
    def assemble(gid,label,items,confirmed):
        states=[x["status"] for x in items]
        status="online" if "online" in states else "offline" if states and all(x=="offline" for x in states) else "unknown"
        return {"id":gid,"name":label,"routes":items,"status":status,"confirmed_group":confirmed,
                "is_current_local":any(x["is_current_local"] for x in items),
                "status_pending":status=="unknown" and any(x.get("status_pending") for x in items)}
    for gid,group in (groups or {}).items():
        keys=[k for k in group.get("keys",[]) if k in routes and k not in used]
        if not keys: continue
        items=[routes[k] for k in keys];used.update(keys)
        devices.append(assemble("group:"+gid,_clean(group.get("label"),80) or items[0]["name"],items,True))
    for key,r in routes.items():
        if key not in used: devices.append(assemble("route:"+key,r["name"],[r],False))
    return sorted(devices,key=lambda d:(not d["is_current_local"],d["name"].casefold(),d["id"]))


class DeviceGroups:
    """Local grouping labels only. Never merges credentials or changes remote relationships."""
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock();self.groups={}
        try:
            raw=json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw,dict):
                for gid,value in raw.items():
                    if not re.fullmatch(r"[0-9a-f]{32}",gid) or not isinstance(value,dict):continue
                    keys=[]
                    for k in value.get("keys",[]):
                        try: keys.append(route_key(*k.split("|")))
                        except (ValueError,TypeError,AttributeError): continue
                    if keys:self.groups[gid]={"label":_clean(value.get("label"),80),"keys":list(dict.fromkeys(keys))}
        except (OSError,ValueError,TypeError):pass

    def snapshot(self):
        with self.lock:return {k:{"label":v["label"],"keys":list(v["keys"])} for k,v in self.groups.items()}

    def merge(self,keys,label,known,confirmed=False):
        if confirmed is not True or not isinstance(keys,list) or not isinstance(label,str) or not 1<=len(label.strip())<=80:raise ValueError("请确认这些记录属于同一台实际电脑，并填写设备名称。")
        if any(not isinstance(k,str) or k.count("|")!=1 for k in keys):raise ValueError("设备授权记录无效。")
        normalized=list(dict.fromkeys(route_key(*k.split("|")) for k in keys))
        if len(normalized)<2 or any(k not in known for k in normalized):raise ValueError("请选择至少两条已识别的设备授权记录。")
        with self.lock:
            updated=self.snapshot()
            for gid,value in list(updated.items()):
                if set(value["keys"])&set(normalized):
                    # To avoid silently breaking another group, all existing members must be present.
                    if not set(value["keys"]).issubset(normalized):raise ValueError("请先解除原设备分组，或选中其全部记录。")
                    del updated[gid]
            gid=uuid.uuid4().hex;updated[gid]={"label":label.strip(),"keys":normalized}
            self._save(updated);self.groups=updated
            return gid

    def ungroup(self,gid):
        with self.lock:
            updated=self.snapshot()
            if gid not in updated:raise ValueError("分组不存在。")
            del updated[gid];self._save(updated);self.groups=updated

    def _save(self,groups):
        self.path.parent.mkdir(parents=True,exist_ok=True);tmp=None
        try:
            with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=self.path.parent,prefix=self.path.name+".",delete=False) as f:
                tmp=Path(f.name);json.dump(groups,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path);tmp=None
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
