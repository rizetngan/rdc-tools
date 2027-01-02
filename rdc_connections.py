"""Human-verified ChatGPT connection records, not reverse OAuth introspection."""
from __future__ import annotations
from datetime import datetime, timezone
import json, os, re, tempfile, threading, uuid
from pathlib import Path

VALID_STATES = {"unknown", "verified_manual", "not_connected"}


def _imports(record):
    value = record.get("imports", [])
    if not isinstance(value, list):
        return []
    return [{"label": x["label"][:64], "checked_at": str(x.get("checked_at", ""))[:48],
             **({"batch_id": x["batch_id"]} if isinstance(x.get("batch_id"), str) and re.fullmatch(r"[0-9a-f]{32}", x["batch_id"]) else {})}
            for x in value[:20] if isinstance(x, dict) and isinstance(x.get("label"), str) and x["label"]]


def normalize_email(value):
    if not isinstance(value, str):
        raise ValueError("请输入账号邮箱。")
    value = value.strip().casefold()
    if len(value) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("请输入有效的账号邮箱。")
    return value


class ConnectionRecords:
    """Only user-confirmed metadata; never accesses ChatGPT sessions or tokens."""
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.records = {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for email, record in data.items():
                    try:
                        key = normalize_email(email)
                        if isinstance(record, dict) and record.get("state") in VALID_STATES:
                            self.records[key] = {"state": record["state"], "label": str(record.get("label", ""))[:64],
                                                 "checked_at": str(record.get("checked_at", ""))[:48], "imports": _imports(record)}
                    except (TypeError, ValueError):
                        continue
        except (OSError, ValueError):
            pass

    def snapshot(self, email):
        try:
            key = normalize_email(email)
        except ValueError:
            return {"state": "unknown", "label": "", "checked_at": ""}
        with self.lock:
            record = self.records.get(key, {"state": "unknown", "label": "", "checked_at": ""})
            return {**record, "imports": _imports(record)}

    def set(self, email, state, label="", confirmed=False):
        key = normalize_email(email)
        if not isinstance(state, str) or state not in VALID_STATES or not isinstance(label, str) or len(label) > 64:
            raise ValueError("连接记录无效。")
        if state == "verified_manual" and confirmed is not True:
            raise ValueError("请先在 GPT 端实际核对对应账号。")
        clean = {"state": state, "label": label.strip(),
                 "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds") if state != "unknown" else ""}
        with self.lock:
            updated = dict(self.records)
            clean["imports"] = _imports(updated.get(key, {}))
            updated[key] = clean
            self._save(updated)
            self.records = updated
        return dict(clean)

    def import_confirmed(self, emails, label, confirmed=False):
        if confirmed is not True or not isinstance(label, str) or not 1 <= len(label.strip()) <= 64:
            raise ValueError("请确认导入来源。")
        keys = [normalize_email(email) for email in emails]
        checked_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        batch_id = uuid.uuid4().hex
        with self.lock:
            updated = dict(self.records)
            for key in keys:
                prior = updated.get(key, {})
                imports = [x for x in _imports(prior) if x["label"] != label]
                imports.insert(0, {"label": label, "checked_at": checked_at, "batch_id": batch_id})
                updated[key] = {"state": "verified_manual", "label": prior.get("label", ""),
                                "checked_at": checked_at, "imports": imports[:20]}
            self._save(updated)
            self.records = updated

    def forget(self, email):
        key = normalize_email(email)
        with self.lock:
            if key not in self.records:
                return
            updated = dict(self.records)
            updated.pop(key)
            self._save(updated)
            self.records = updated

    def _save(self, records):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.path.parent,
                                             prefix=self.path.name + ".", suffix=".tmp", delete=False) as f:
                tmp = Path(f.name)
                json.dump(records, f, ensure_ascii=False, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            tmp = None
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
