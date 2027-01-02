# -*- coding: utf-8 -*-
"""RDC Tools 管理面板：pywebview 跨平台界面 + 官方额度适配器 + 系统托盘。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
import urllib.parse
from pathlib import Path

import pystray
import webview
from PIL import Image, ImageDraw

from rdc_update import UpdateChecker
from rdc_update_install import AppUpdater
from rdc_quota_ops import QuotaOperation, BatchRefreshOperation, devices_fresh
from rdc_batch_auth import BatchAuthorizationRunner, pending_account_emails
from rdc_core import AUTH_ORIGIN, RDCore, default_data_dir, is_macos, is_windows
from rdc_instance import InstanceLock
from rdc_startup import configure_login, hide_on_login
from rdc_connections import ConnectionRecords
from rdc_gpt_identity import GPTIdentityStore, identity_label, normalize_identity
from rdc_gpt_import import apply_connection_list, preview_connection_list
from rdc_gpt_bridge import BridgeSession, register_native_host, GPT_URL
from rdc_inventory import DeviceGroups, build_inventory, workspaces
from rdc_archive import RecordArchive, catalog, visible_snapshot, record_id
from rdc_gpt_import import parse_connection_list
from rdc_focus import bring_back, should_return, minimize_to_dock, install_macos_reopen, request_macos_quit
from rdc_window_theme import effective_theme, native_hwnd, apply_frame_theme, apply_window_icon
from rdc_combined_import import CombinedImportSession, available_browsers, flow_supported
from rdc_native_import import (NativeImportSession, supported as native_import_supported,
                               installed_browsers, launch_browser, BROWSERS, PRIVATE_FLAGS)

def quota_browser_valid(browser):
    if not isinstance(browser, str):
        return False
    if browser == "default":
        return True
    installed = installed_browsers()
    return browser in installed or (isinstance(browser, str) and browser.startswith("private:")
                                    and browser[8:] in installed and browser[8:] in PRIVATE_FLAGS)

BASE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
WEB_INDEX = BASE_DIR / "web" / "index.html"
try:
    APP_VERSION = (BASE_DIR / "version.txt").read_text(encoding="utf-8").strip()
except OSError:
    APP_VERSION = "源码运行"


def make_icon() -> Image.Image:
    """One shared vector-derived icon for the GUI, tray and native bundle."""
    with Image.open(BASE_DIR / "web" / "assets" / "rdc-icon.png") as im:
        return im.convert("RGBA").resize((64,64),Image.Resampling.LANCZOS)


class Api:
    """暴露给前端 JavaScript 的桥接对象，方法一律小写下划线。"""

    def __init__(self, app: "RDCApp"):
        # pywebview 会递归暴露非下划线属性，内部引用必须私有化
        self._app = app
        self._core = app.core
        self._updates = UpdateChecker(APP_VERSION, proxy_getter=lambda: self._core.config.get('proxy'))
        self._updater = AppUpdater(self._updates, self._core.data_dir, BASE_DIR / 'native-import' / 'UpdateWorker.exe', proxy_getter=self._updates.proxy)

    # ---------------------------------------------------------- 读取

    def get_overview(self):
        return self._core.overview()

    def get_accounts(self):
        return {"accounts": self._app.quota_accounts()}

    def set_theme(self, theme):
        if theme not in ("system", "light", "dark"):
            return {"ok": False, "error": "主题设置无效"}
        self._core.config["theme"] = theme
        self._core.save_config()
        return {"ok": True, "theme": theme}

    def sync_window_theme(self, mode):
        # The UI supplies the effective rendered light/dark mode, including
        # changes to prefers-color-scheme when following the OS.
        if mode not in ("light", "dark"):
            return {"ok": False, "error": "主题设置无效"}
        return self._app.sync_window_frame(mode)

    def check_for_update(self, force=False):
        result = self._updates.check(force is True)
        result["can_install"] = not self._app.preview and self._updater.available() and (not is_macos() or result.get("signed_update") is True)
        return result

    def update_progress(self):
        return self._updater.status()

    def prepare_app_update(self, version, confirmed=False):
        if self._app.preview or confirmed is not True:
            return {"ok": False, "error": "请确认更新版本后再继续"}
        return self._updater.prepare(version)

    def apply_app_update(self):
        if self._app.preview:
            return {"ok": False, "error": "预览不能安装更新"}
        if not self._app._quota_thread_lock.acquire(blocking=False):
            return {"ok": False, "error": "账号授权或同步尚未完成，请稍后再更新。"}
        handed_off=False
        try:
            result=self._updater.apply()
            if result.get("ok"):
                timer=threading.Timer(0.8,self._app.quit)
                timer.daemon=True
                timer.start()
                handed_off=True
            return result
        finally:
            if not handed_off:
                self._app._quota_thread_lock.release()

    def open_update_page(self):
        webbrowser.open(self._updates.page())
        return {"ok": True}

    def get_devices(self):
        return {"devices": self._app.visible_records()[1]}

    def get_inventory(self):
        return self._app.inventory_snapshot()

    def get_relationship_snapshot(self):
        """One read of the local metadata for both directions of the relation."""
        rows, devices, inventory, workspaces = self._app.visible_records()
        return {"ok": True, "accounts": rows, "devices": devices,
                "inventory": inventory, "workspaces": workspaces}

    def get_record_catalog(self):
        return {"ok": True, **self._app.record_catalog()}

    def archive_records(self, ids):
        try:
            self._app.archive.archive(ids, self._app.record_catalog()["records"])
            return {"ok": True}
        except (ValueError, OSError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}

    def restore_records(self, ids):
        try:
            self._app.archive.restore(ids)
            return {"ok": True}
        except (ValueError, OSError, TypeError) as exc:
            return {"ok": False, "error": str(exc)}

    def group_inventory(self, keys, label, confirmed=False):
        try:
            report = self._app.inventory_snapshot()
            known = {r["key"] for d in report["inventory"] for r in d["routes"]}
            gid = self._app.device_groups.merge(keys, label, known, confirmed)
            return {"ok": True, "group_id": "group:" + gid}
        except (OSError, ValueError, TypeError):
            return {"ok": False, "error": "无法保存分组。请选中已识别的授权记录；已有分组需先解除或完整选中。"}

    def ungroup_inventory(self, group_id):
        try:
            if not isinstance(group_id, str) or not group_id.startswith("group:"):
                raise ValueError("incorrect group")
            self._app.device_groups.ungroup(group_id.split(":", 1)[1])
            return {"ok": True}
        except (OSError, ValueError):
            return {"ok": False, "error": "无法解除本地分组。"}

    def open_gpt_page(self):
        return self.open_binding_page("gpt", "default")

    def browser_choices(self):
        installed = installed_browsers()
        return {"ok": True, "browsers": [{"id": b, "name": BROWSERS[b]} for b in installed],
                "private": [{"id": "private:" + b, "name": BROWSERS[b] + " 独立授权窗口"} for b in installed if is_windows() and b in PRIVATE_FLAGS]}

    def open_binding_page(self, target, browser="default"):
        # Only the official login/connection pages, never a supplied URL.
        pages = {"rdc": "https://mcp.desktopcommander.app/", "gpt": GPT_URL, "chat": "https://chatgpt.com/"}
        if target not in pages or (browser != "default" and browser not in installed_browsers()):
            return {"ok": False, "error": "请选择有效浏览器和官方页面"}
        try:
            if not launch_browser(pages[target], browser):
                raise ValueError("浏览器未打开")
            return {"ok": True}
        except (OSError, ValueError):
            return {"ok": False, "error": "无法打开浏览器，请选择其他浏览器"}

    def get_logs(self, lines: int = 120, day_offset: int = 0):
        return {
            "file": self._core.log_path(day_offset).name,
            "lines": self._core.read_log_tail(max(20, min(600, int(lines))), max(0, min(6, int(day_offset)))),
        }

    def get_usage(self):
        return {"local": self._core.local_usage(), "quota": self._core.fetch_official_quota()}

    def update_restart_ready(self):
        marker=getattr(self._app,"update_restart_marker",None)
        if marker is not None:
            try:
                with marker.open("x",encoding="utf-8") as f: f.write(APP_VERSION)
                self._app.update_restart_marker=None
            except OSError:
                pass
        return {"ok": True}

    def get_config(self):
        return {"config": self._core.config, "version": APP_VERSION, "startup_network_gate_supported": is_windows()}

    def set_proxy(self, proxy: str):
        proxy = (proxy or "").strip()
        if proxy:
            try:
                parsed = urllib.parse.urlsplit(proxy)
                if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
                    raise ValueError("unsupported")
                _ = parsed.port
            except ValueError:
                return {"ok": False, "error": "请输入有效的 HTTP(S) 代理地址（不含账号密码）"}
        self._core.quota.set_proxy(proxy)
        self._core.config["proxy"] = proxy
        self._core.save_config()
        return {"ok": True, "proxy": proxy}

    def set_keepalive(self, enabled: bool):
        if not self._app.preview:
            try:
                configure_login(bool(enabled))
            except OSError as exc:
                return {"ok": False, "error": f"无法设置系统登录自启：{exc}"}
        self._core.config["autostart_agent"] = bool(enabled)
        self._core.save_config()
        return {"ok": True, "enabled": bool(enabled)}

    def set_startup_wait_network(self, enabled):
        if not is_windows() or not isinstance(enabled, bool):
            return {"ok": False, "error": "此选项仅支持 Windows。"}
        old = self._core.config.get("startup_wait_network", False)
        self._core.config["startup_wait_network"] = enabled
        try:
            self._core.save_config()
        except OSError:
            self._core.config["startup_wait_network"] = old
            return {"ok": False, "error": "无法保存启动网络设置，请重试。"}
        return {"ok": True, "enabled": enabled}

    def set_startup_minimized(self, enabled):
        if not isinstance(enabled, bool):
            return {"ok": False, "error": "启动显示选项无效"}
        old = self._core.config.get("startup_minimized", True)
        self._core.config["startup_minimized"] = enabled
        try:
            self._core.save_config()
        except OSError:
            self._core.config["startup_minimized"] = old
            return {"ok": False, "error": "无法保存启动显示选项，请重试。"}
        return {"ok": True, "enabled": enabled}

    # ---------------------------------------------------------- 运行控制

    def start(self):
        return self._core.start()

    def stop(self):
        return self._core.stop()

    def restart(self):
        return self._core.restart()

    def activate_device(self, device_id: str):
        return self._core.activate_device(device_id)

    def activate_account(self, email: str, device_id=None):
        return self._core.activate_account(email, device_id)

    def register_account(self, email: str):
        result = self._core.register_account(email)
        if result.get("ok"):
            try:self._app.archive.reinstate([record_id("account",result["email"])])
            except (OSError, ValueError):return {"ok":False,"error":"账号已登记，恢复显示失败，请在已移除记录中恢复"}
        return result

    def set_gpt_connection(self, email: str, state: str, label="", confirmed=False):
        if not email:
            return {"ok": False, "error": "请选择账号。"}
        email = self._app.allowed_quota_account(email)
        if not email:
            return {"ok": False, "error": "账号不在本地档案。"}
        try:
            record = self._app.connections.set(email, state, label, confirmed)
            return {"ok": True, "record": record}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {"ok": False, "error": "无法保存本地 GPT 连接记录。"}

    def native_import_available(self):
        rows=available_browsers()
        info={"ok": True, "available": any(row["native"] for row in rows), "browsers":rows, "platform":sys.platform}
        if sys.platform=="darwin":
            from rdc_mac_native import permission
            info["native_permission"]=permission()
        return info

    def begin_native_gpt_import(self, request_id, target="detail", browser="default"):
        if self._app.preview:
            return {"ok": False, "error": "预览不读取用户浏览器。"}
        try:
            self._app.gpt_bridge.cancel()
            self._app.last_visible_import = None
            url = self._app.native_import.open(request_id, target, browser)
            if browser!="ego" and not launch_browser(url, browser):
                raise OSError("browser not opened")
            return {"ok": True, "expires_in": 600}
        except ValueError as exc:
            self._app.native_import.cancel(request_id)
            return {"ok": False, "error": str(exc)}
        except OSError:
            self._app.native_import.cancel(request_id)
            return {"ok": False, "error": "浏览器未打开，请检查系统默认浏览器。"}

    def poll_native_gpt_import(self, request_id):
        result = self._app.native_import.poll(request_id)
        if result.get("ok") and result.get("pending") is False:
            self._app.last_visible_import = None
            if result.get("identity"):
                self._app.last_visible_import={"identity":dict(result["identity"]),"text":result["text"],"identity_only":result.get("identity_only") is True,"expires":time.monotonic()+600}
            if not self._app._quitting:bring_back(self._app.window)
        return result

    def cancel_native_gpt_import(self, request_id):
        self._app.native_import.cancel(request_id)
        return {"ok": True}

    def begin_gpt_bridge(self, request_id, target="identity", browser="default"):
        if self._app.preview:
            return {"ok": False, "error": "独立预览不注册浏览器桥接。"}
        try:
            host = Path(sys.executable).resolve().parent / ("RDC GPT Bridge.exe" if is_windows() else "RDC GPT Bridge")
            if not isinstance(request_id, str) or not 1 <= len(request_id) <= 80:
                raise ValueError("invalid bridge request")
            self._app.native_import.cancel()
            self._app.last_visible_import = None
            register_native_host(host)
            result = self._app.gpt_bridge.open(request_id)
            if not launch_browser(self._app.gpt_bridge.url(request_id, target), browser):
                self._app.gpt_bridge.cancel(request_id)
                return {"ok": False, "error": "浏览器未打开，请检查系统默认浏览器。"}
            return result
        except (OSError, ValueError):
            self._app.gpt_bridge.cancel(request_id)
            return {"ok": False, "error": "无法启动浏览器桥接；请确认完整安装包及浏览器权限。请重新打开账户页。"}

    def reopen_gpt_bridge(self, request_id, target="detail", browser="default"):
        if self._app.preview:
            return {"ok": False, "error": "预览不打开浏览器。"}
        try:
            if not webbrowser.open(self._app.gpt_bridge.url(request_id, target)):
                raise OSError("浏览器未打开")
            return {"ok": True}
        except (OSError, ValueError):
            return {"ok": False, "error": "当前连接已过期或浏览器未打开，请重新连接。"}

    def open_gpt_helper(self):
        if self._app.preview:
            return {"ok": False, "error": "预览不打开本地文件夹。"}
        try:
            folder = BASE_DIR / "browser-import"
            if not (folder / "manifest.json").is_file():
                raise OSError("missing helper")
            if is_windows():
                os.startfile(str(folder))
            elif is_macos():
                subprocess.Popen(["open", str(folder)])
            else:
                raise OSError("unsupported")
            return {"ok": True, "path": str(folder)}
        except OSError:
            return {"ok": False, "error": "找不到配套浏览器助手，请从发布页下载。"}

    def poll_gpt_bridge(self, request_id):
        try:
            result = self._app.gpt_bridge.poll(request_id)
            if result.get("ok") and result.get("pending") is False:
                self._app.last_visible_import = None
                if result.get("identity"):
                    self._app.last_visible_import = {"identity":dict(result["identity"]),"text":result["text"],"identity_only":result.get("identity_only") is True,"expires":time.monotonic()+600}
                if not self._app._quitting: bring_back(self._app.window)
            return result
        except (OSError, ValueError):
            return {"ok": False, "error": "读取回传失败，请重新连接 GPT。"}

    def cancel_gpt_bridge(self, request_id):
        try:
            self._app.gpt_bridge.cancel(request_id)
        except OSError:
            pass
        return {"ok": True}

    def preview_gpt_import(self, text):
        try:
            known = [row.get("email") for row in self._app.all_quota_accounts()]
            return {"ok": True, "rows": preview_connection_list(text, known, self._app.connections)}
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}

    def confirm_gpt_identity(self, label, email, workspace="", confirmed=False):
        try:
            known = {w["label"] for w in self._app.inventory_snapshot()["workspaces"]}
            if label not in known:
                raise ValueError("该 GPT 关联记录不存在")
            result = self._app.gpt_identities.confirm(label,email,workspace,confirmed)
            return {"ok":True,"identity":result}
        except (ValueError,OSError,TypeError) as exc:
            return {"ok":False,"error":str(exc)}

    def import_visible_gpt_connections(self, text, label, confirmed=False):
        """Only a fresh browser-verified identity and list can update official associations."""
        try:
            receipt = getattr(self._app,"last_visible_import",None)
            if not receipt or receipt["expires"]<=time.monotonic() or receipt["text"]!=text:
                raise ValueError("读取记录已过期或发生变化，请重新读取 GPT。")
            if confirmed is not True:
                raise ValueError("请确认当前 GPT 登录和关联信息。")
            identity=receipt["identity"]
            # The UI derives a matching existing record; reject a selected mismatched account.
            if not identity["workspace_visible"]:
                scopes=[w for w in self._app.inventory_snapshot()["workspaces"] if w.get("identity",{}).get("email")==identity["email"]]
                if any(w.get("identity",{}).get("workspace") for w in scopes):
                    raise ValueError("该 GPT 有工作区记录，但浏览器本次未显示工作区。请重新读取，避免关联到其他工作区。")
            if receipt.get("identity_only"):
                label=label.strip() or identity_label(identity["email"],identity["workspace"])
                old=self._app.gpt_identities.snapshot(label)
                if old and (old["email"]!=identity["email"] or old["workspace"].casefold()!=identity["workspace"].casefold()):
                    raise ValueError("该记录属于其他 GPT 身份，请重新读取。")
                self._app.gpt_identities.confirm(label,identity["email"],identity["workspace"],True,"browser_visible",identity["workspace_visible"])
                self._app.archive.reinstate([record_id("workspace",label)])
                self._app.last_visible_import=None
                return {"ok":True,"label":label,"count":0,"identity_only":True}
            result=self.import_gpt_connections(text,label,True,identity["email"],identity["workspace"],"browser_visible",identity["workspace_visible"])
            if result.get("ok"):
                self._app.last_visible_import=None
            return result
        except (ValueError,TypeError) as exc:
            return {"ok":False,"error":str(exc)}

    def import_gpt_connections(self, text, label, confirmed=False, identity_email="", workspace="", source="legacy_manual", workspace_visible=False):
        try:
            if identity_email:
                identity_email,workspace=normalize_identity(identity_email,workspace)
                label=label.strip() or identity_label(identity_email,workspace)
                # Verify any already-known label points to this exact identity.
                old=self._app.gpt_identities.snapshot(label)
                if old and (old["email"]!=identity_email or old["workspace"].casefold()!=workspace.casefold()):
                    raise ValueError("该记录属于另一个 GPT 邮箱或工作区，请选择正确记录")
                self._app.gpt_identities.validate(label,identity_email,workspace,confirmed)
            known = [row.get("email") for row in self._app.all_quota_accounts()]
            result = apply_connection_list(text, known, self._core.register_account,
                                           self._app.connections, label, confirmed)
            if identity_email:
                self._app.gpt_identities.confirm(label.strip(),identity_email,workspace,confirmed,source,workspace_visible)
            result["label"]=label.strip()
            emails = parse_connection_list(text)
            self._app.archive.reinstate([record_id("workspace",label.strip())]+
                 [record_id("account",e) for e in emails]+[record_id("relation",e,label.strip()) for e in emails])
            return result
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except OSError:
            return {"ok": False, "error": "保存未全部完成；请刷新本地账号列表后重试。"}

    def set_quota_threshold(self, threshold):
        if isinstance(threshold, bool) or not isinstance(threshold, int) or not 1 <= threshold <= 100:
            return {"ok": False, "error": "提醒阈值须为 1–100 的整数。"}
        self._core.config["quota_warning_threshold"] = threshold
        self._core.save_config()
        return {"ok": True, "threshold": threshold}

    def revoke_device(self, device_id: str):
        return self._core.revoke_device(device_id)

    def logout_current(self):
        return self._core.logout_current()

    def delete_account(self, email: str):
        result = self._core.delete_account(email)
        if result.get("ok"):
            warnings=[]
            try:self._app.connections.forget(email)
            except (ValueError, OSError):warnings.append("GPT 关联记录清理失败")
            try:self._core.quota.forget(email)
            except Exception:warnings.append("额度授权清理失败")
            if warnings:return {**result,"warning":"本地账号已删除；"+"、".join(warnings)}
        return result

    def delete_device(self, device_id: str, expired=False):
        # This deletes only the locally stored record. Keep the official inventory
        # hidden if it still contains the old device, without implying revocation.
        rows=self._core.scan_devices()
        row=next((r for r in rows if r.get("device_id")==device_id),None)
        if not row:return {"ok":False,"error":"设备记录不存在"}
        result=self._core.delete_device(device_id, allow_expired=True) if expired is True else self._core.delete_device(device_id)
        if result.get("ok"):
            try:
                known=self._app.record_catalog()["records"]
                key=(row.get("email") or "@unassigned").casefold()+"|"+device_id.lower()
                target=next((r for r in known if r["kind"]=="device" and r["key"]==key and not r["protected"]),None)
                if target:self._app.archive.archive([target["id"]],known)
            except (ValueError,OSError):
                return {**result,"warning":"本地记录已删除；官方记录仍可能显示，可手动移除显示"}
        return result

    # ---------------------------------------------------------- 授权

    def begin_auth(self, device_id: str = "", account_email: str = ""):
        if not account_email:
            return {"ok": False, "error": "请先明确选择本次要授权本机的 RDC 账号。未登记的邮箱请先添加 RDC 账号。"}
        did = device_id or None
        rows = self._core.scan_devices()
        selected = next((d for d in rows if d.get("device_id") == did),None)
        wanted = str(account_email).casefold()
        if did and selected is None:
            return {"ok":False,"error":"设备记录不存在，请刷新"}
        if selected and selected.get("status") == "authorized":
            if (selected.get("email","").casefold()!=wanted or selected.get("token_state")!="expired" or selected.get("is_active")):
                return {"ok":False,"error":"请选择同一账号下未使用的过期设备进行重新授权"}
        bound = [d for d in rows if d.get("email","").casefold()==wanted and d.get("status")=="authorized"]
        if bound and not (selected and selected in bound and selected.get("token_state")=="expired" and not selected.get("is_active") and
                          all(d.get("token_state")=="expired" and not d.get("is_active") for d in bound)):
            return {"ok":False,"error":"此账号已有本机授权，请使用现有授权或解除后再试"}
        res = self._core.start_auth(did, account_email or None)
        if res.get("ok"):
            self._app.launch_auth_poller(res["auth_id"], did, account_email or None)
        return res

    def get_auth_status(self):
        with self._app.auth_state_lock:
            return dict(self._app.auth_state)

    def clear_auth_status(self):
        with self._app.auth_state_lock:
            self._app.auth_state = {"state": "idle"}
        return {"ok": True}

    def cancel_auth(self):
        auth_id = self._app.auth_state.get("auth_id")
        if auth_id:
            self._core.cancel_auth(auth_id)
        with self._app.auth_state_lock:
            self._app.auth_state = {"state": "idle"}
        return {"ok": True}

    def open_browser(self, url: str):
        try:
            parsed = urllib.parse.urlsplit(url)
            if parsed.scheme != "https" or parsed.hostname not in ("mcp.desktopcommander.app", "auth.desktopcommander.app", "desktopcommander.app"):
                return {"ok": False, "error": "只允许打开官方 Desktop Commander 页面"}
            webbrowser.open(url)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # ---------------------------------------------------------- 额度

    def open_quota_login(self, email=None, browser="default"):
        return self._app.launch_quota_refresh(interactive=True, email=email, browser=browser)

    def authorize_rdc_account(self, browser="default"):
        if self._app.preview:
            return {"ok": False, "error": "预览模式不执行真实授权"}
        if not quota_browser_valid(browser):
            return {"ok": False, "error": "请选择已安装的浏览器"}
        if not self._app._quota_thread_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有额度刷新或授权正在进行"}
        operation_id = self._app.quota_operation.begin("new")
        def work():
            result = {"ok": False, "error": "授权未完成"}
            registered = {}
            device_synced = False
            def verified(email):
                nonlocal registered
                registered = self.register_account(email)
                if registered.get("ok"):
                    self._app.quota_operation.verified(operation_id, email)
                    if not self._app._quitting and self._app.window:
                        t = threading.Timer(0, bring_back, args=(self._app.window,))
                        t.daemon = True
                        t.start()
            try:
                result = self._core.quota.authorize_new(
                    browser, progress=lambda phase: self._app.quota_operation.phase(operation_id, phase),
                    on_verified=verified)
                if result.get("ok"):
                    result = registered if registered.get("ok") else self.register_account(result["email"])
                    if result.get("ok"):
                        device_synced = devices_fresh(self._core.quota.snapshot(result["email"]))
            except Exception:
                result = {"ok": False, "error": "账号读取失败，请重新授权"}
            finally:
                result = result if isinstance(result, dict) else {}
                self._app.quota_operation.finish(operation_id, result.get("ok"), result.get("email", ""), result.get("error", ""), device_synced)
                self._app._quota_thread_lock.release()
                self._app._notify_js("window.__rdcOnNewAccount && window.__rdcOnNewAccount(" +
                                     json.dumps(result, ensure_ascii=True) + ")")
                if result.get("ok") and not registered.get("ok") and not self._app._quitting:
                    bring_back(self._app.window)
        try:
            threading.Thread(target=work, daemon=True, name="rdc-new-account").start()
        except RuntimeError:
            self._app.quota_operation.finish(operation_id, False, error="未能开始账号授权。")
            self._app._quota_thread_lock.release()
            return {"ok": False, "error": "未能开始账号授权。"}
        return {"ok": True, "pending": True, "operation_id": operation_id}

    def quota_authorization_status(self, operation_id):
        return self._app.quota_operation.status(operation_id)

    def batch_pending_accounts(self):
        return {"ok": True, "accounts": pending_account_emails(self._app.quota_accounts())}

    def batch_auth_browsers(self):
        from rdc_browser_cdp import available_auto_browsers
        return {"ok": True, "browsers": [{"id": key, "name": name}
                                         for key, name in available_auto_browsers().items()]}

    def begin_batch_rdc_authorization(self, mode="password", text="", browser="auto", confirmed=False):
        if self._app.preview:
            return {"ok": False, "error": "预览模式不执行真实授权"}
        if self._app.auth_state.get("state") == "pending":
            return {"ok": False, "error": "已有本机授权正在进行，请稍候。"}
        if mode == "assisted":
            if browser in ("", "auto", None):
                browser = "default"
            if not quota_browser_valid(browser):
                return {"ok": False, "error": "请选择已安装的浏览器"}
        return self._app.batch_auth.start(mode, text, browser, confirmed)

    def batch_rdc_authorization_status(self, operation_id=None):
        return self._app.batch_auth.status(operation_id)

    def stop_batch_rdc_authorization(self):
        return self._app.batch_auth.stop()

    def get_quota(self):
        return self._core.fetch_official_quota()

    def refresh_quota(self, email=None):
        return self._app.launch_quota_refresh(interactive=False, email=email)

    def refresh_all_quotas(self, emails=None):
        return self._app.launch_all_quotas(emails)

    def quota_batch_refresh_status(self, operation_id):
        return self._app.batch_refresh_operation.status(operation_id)

    def forget_quota(self, email=None):
        email = self._app.allowed_quota_account(email)
        if not email:
            return {"ok": False, "error": "目标账号不在本地档案内"}
        try:
            self._core.quota.forget(email)
            return {"ok": True}
        except Exception:
            return {"ok": False, "error": "未能移除本工具的额度授权"}

    # ---------------------------------------------------------- 杂项

    def open_full_log(self, day_offset: int = 0):
        p = self._core.log_path(max(0, min(6, int(day_offset))))
        try:
            if is_windows():
                os.startfile(str(p))
            elif is_macos():
                subprocess.Popen(["open", str(p)])
            else:
                subprocess.Popen(["xdg-open", str(p)])
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def quit_app(self):
        threading.Timer(0.2, self._app.quit).start()
        return {"ok": True}


class RDCApp:
    def __init__(self, core=None, instance=None):
        self.core = core if core is not None else RDCore()
        self.preview = core is not None
        self.gpt_bridge = BridgeSession()
        self.native_import = CombinedImportSession()
        self.instance = instance
        self._tray_ready = False
        self.connections = ConnectionRecords(self.core.data_dir / "gpt-connections.json")
        self.gpt_identities = GPTIdentityStore(self.core.data_dir / "gpt-identities.json")
        if self.preview and not getattr(self.core, "real_quota", False):
            # Synthetic preview only: one RDC can be linked to multiple GPTs.
            for gpt, rdcs in (
                ("gpt-a@example.com", ["demo@example.com", "mac-demo@example.com"]),
                ("gpt-b@example.com", ["mac-demo@example.com"]),
            ):
                label = identity_label(gpt)
                self.connections.import_confirmed(rdcs, label, True)
                self.gpt_identities.confirm(label, gpt, "", True, "browser_visible")
        self.device_groups = DeviceGroups(self.core.data_dir / "device-groups.json")
        self.archive = RecordArchive(self.core.data_dir / "removed-records.json")
        self.api = Api(self)
        self.window: webview.Window | None = None
        self.tray: pystray.Icon | None = None
        self._quitting = False
        self.auth_state_lock = threading.Lock()
        self.auth_state: dict = {"state": "idle"}
        self._quota_thread_lock = threading.Lock()
        self.quota_operation = QuotaOperation()
        self.batch_refresh_operation = BatchRefreshOperation()
        self.batch_auth = BatchAuthorizationRunner(
            self.core.quota, self.api.register_account, self._quota_thread_lock,
            finished=self._batch_auth_finished, quitting=lambda: self._quitting,
            notify=self._notify_batch_auth,
        )
        threading.Thread(target=self._quota_loop, daemon=True, name="quota-poll").start()

    # ---------------------------------------------------------- 授权轮询

    def launch_auth_poller(self, auth_id: str, device_id: str | None, account_email: str | None):
        with self.auth_state_lock:
            self.auth_state = {"state": "pending", "auth_id": auth_id, "device_id": device_id or ""}
        t = threading.Thread(
            target=self._auth_worker, args=(auth_id,), daemon=True, name="auth-poller"
        )
        t.start()

    def _auth_worker(self, auth_id: str):
        try:
            result = self.core.poll_auth(auth_id)
            if not isinstance(result, dict):
                raise ValueError("invalid result")
        except Exception:
            result = {"ok": False, "error": "本机授权未完成，请重新发起。"}
        with self.auth_state_lock:
            if self.auth_state.get("auth_id") != auth_id:
                return
            self.auth_state = {"state": "success" if result.get("ok") else "error", **result}
        self._notify_js("window.__rdcOnAuthUpdate && window.__rdcOnAuthUpdate()")
        if result.get("ok") and not self._quitting:
            bring_back(self.window)

    def _notify_js(self, js: str):
        try:
            if self.window:
                self.window.evaluate_js(js)
        except Exception:
            pass

    def _notify_batch_auth(self, snapshot):
        """批量授权进度推送：快照只含邮箱与状态，不包含密码。"""
        if not isinstance(snapshot, dict):
            return
        self._notify_js("window.__rdcOnBatchAuthUpdate && window.__rdcOnBatchAuthUpdate(" +
                        json.dumps(snapshot, ensure_ascii=True) + ")")

    def _batch_auth_finished(self):
        if not self._quitting and self.window:
            t = threading.Timer(0, bring_back, args=(self.window,))
            t.daemon = True
            t.start()

    # ---------------------------------------------------------- 官方 MCP OAuth quota
    def all_quota_accounts(self):
        """Return registered account metadata plus safe cached values, including external current account."""
        rows = [dict(a) for a in self.core.scan_accounts()]
        current = self.core.current_email()
        if current and not any(a.get("email", "").casefold() == current.casefold() for a in rows):
            rows.insert(0, {"email": current, "devices": [], "bound": [], "is_current": True,
                            "external_current": True})
        for row in rows:
            email = row.get("email", "")
            row["quota"] = self.core.quota.snapshot(email)
            row["gpt_connection"] = self.connections.snapshot(email)
            row["is_current"] = bool(current and email.casefold() == current.casefold())
        return rows

    def _unfiltered_records(self):
        rows = self.all_quota_accounts()
        local = self.core.scan_devices()
        runtime_fn = getattr(self.core, "runtime_status", None)
        if callable(runtime_fn):
            runtime = dict(runtime_fn())
            runtime["device_name"] = self.core.devices.get(runtime.get("device_id"),{}).get("name","")
        else:
            overview = self.core.overview()
            runtime = dict(overview.get("runtime", {}))
            runtime["device_name"] = (overview.get("device") or {}).get("name", "")
        # A fresh active local record is stronger than a lagging runtime snapshot.
        active = next((d for d in local if d.get("is_active")),None)
        current_email = self.core.current_email() or runtime.get("email","")
        # Never apply a stale runtime state to a different account/device after
        # a switch; invalidate the state before using the fresh identity.
        if (current_email.casefold() != str(runtime.get("email","")).casefold() or
                (active and active["device_id"] != runtime.get("device_id"))):
            runtime.update(state="connecting", ready=False, official_state=None)
        runtime["email"] = current_email
        if active:runtime["device_id"] = active["device_id"]
        inv = build_inventory(rows, local, runtime, self.device_groups.snapshot())
        return rows, local, inv, self.gpt_identities.enrich(workspaces(rows)), runtime

    def visible_records(self):
        rows, local, inv, ws, runtime = self._unfiltered_records()
        return visible_snapshot(rows, local, inv, ws, self.archive.snapshot(),
                                runtime.get("email"), runtime.get("device_id"))

    def quota_accounts(self):
        return self.visible_records()[0]

    def inventory_snapshot(self):
        _, _, inv, ws = self.visible_records()
        return {"ok": True, "inventory": inv, "workspaces": ws}

    def record_catalog(self):
        rows, _, inv, ws, runtime = self._unfiltered_records()
        records = catalog(rows, inv, ws, runtime.get("email"), runtime.get("device_id"))
        archived = self.archive.snapshot()
        def shown(r):
            if r["protected"]:return True
            if r["id"] in archived:return False
            if r["kind"]=="relation":
                if record_id("workspace",r["workspace"]) in archived or record_id("account",r["key"]) in archived:return False
            elif r["kind"]=="device":
                email=r["key"].split("|",1)[0]
                if email!="@unassigned" and record_id("account",email) in archived:return False
            return True
        return {"records": [r for r in records if shown(r)],
                "removed": list(archived.values())}

    def allowed_quota_account(self, email=None):
        target = email or self.core.current_email()
        if not isinstance(target, str) or not target:
            return None
        return next((row["email"] for row in self.quota_accounts()
                     if row.get("email", "").casefold() == target.strip().casefold()), None)

    def launch_quota_refresh(self, interactive=False, email=None, browser="default", manual=True):
        email = self.allowed_quota_account(email)
        if not email:
            return {"ok": False, "error": "目标账号不在本地档案内"}
        if browser != "default" and (not interactive or not quota_browser_valid(browser)):
            return {"ok": False, "error": "请选择已安装的浏览器"}
        if not self._quota_thread_lock.acquire(blocking=False):
            return {"ok": False, "error": "正在刷新或授权，请稍候"}
        operation_id = self.quota_operation.begin("refresh", email) if manual else None
        def work():
            result = {}
            try:
                options = {"browser": browser} if browser != "default" else {}
                if operation_id and not self.preview:
                    options["progress"] = lambda phase: self.quota_operation.phase(operation_id, phase)
                    def verified(target):
                        self.quota_operation.verified(operation_id, target)
                        if interactive and not self._quitting and self.window:
                            t = threading.Timer(0, bring_back, args=(self.window,))
                            t.daemon = True
                            t.start()
                    options["on_verified"] = verified
                result = self.core.quota.refresh(email, interactive=interactive, **options)
            except Exception:
                pass
            finally:
                result = result if isinstance(result, dict) else {}
                fresh = bool(result.get("official_ok") and not result.get("stale")
                             and not result.get("busy") and str(result.get("account_email") or result.get("account") or "").casefold() == email.casefold())
                if operation_id:
                    self.quota_operation.finish(operation_id, fresh, email, result.get("reason") or ("" if fresh else "未核实目标账号的新额度。"), devices_fresh(result))
                self._quota_thread_lock.release()
                self._notify_js("window.__rdcOnQuotaUpdate && window.__rdcOnQuotaUpdate(" +
                                json.dumps(email, ensure_ascii=True) + "," + json.dumps(fresh) + ")")
                # Only a user's own explicitly authorized, matching official result may return focus.
                if fresh and should_return(interactive, result) and not self._quitting and (not operation_id or not self.quota_operation.status(operation_id).get("verified")):
                    bring_back(self.window)
        try:
            threading.Thread(target=work, daemon=True, name="quota-refresh").start()
        except RuntimeError:
            if operation_id:
                self.quota_operation.finish(operation_id, False, email, "未能开始额度查询。")
            self._quota_thread_lock.release()
            return {"ok": False, "error": "未能开始额度查询。"}
        return {"ok": True, "pending": True, "account_email": email, "operation_id": operation_id}

    def launch_all_quotas(self, emails=None):
        if not self._quota_thread_lock.acquire(blocking=False):
            return {"ok": False, "error": "已有额度刷新或授权正在进行。"}
        try:
            targets = list(dict.fromkeys(row.get("email", "") for row in self.quota_accounts() if row.get("email")))
            if emails is not None:
                if not isinstance(emails,list) or any(not isinstance(e,str) for e in emails):
                    raise ValueError("选择的账号无效")
                wanted={e.casefold() for e in emails}
                targets=[e for e in targets if e.casefold() in wanted]
        except Exception:
            self._quota_thread_lock.release()
            return {"ok": False, "error": "账号档案暂不可读。"}
        if not targets:
            self._quota_thread_lock.release()
            return {"ok": False, "error": "没有已登记账号。"}
        operation_id = self.batch_refresh_operation.begin(len(targets))
        def work():
            progress = {"total": len(targets), "done": 0, "ok": 0, "skipped": 0, "failed": 0, "device_pending": 0, "finished": False}
            def notify():
                self.batch_refresh_operation.update(operation_id, progress)
                self._notify_js("window.__rdcOnQuotaBatchUpdate && window.__rdcOnQuotaBatchUpdate(" +
                                json.dumps(progress, ensure_ascii=True) + ")")
            try:
                for email in targets:
                    if self._quitting:
                        break
                    try:
                        snapshot = self.core.quota.snapshot(email)
                        if snapshot.get("auth_required"):
                            progress["skipped"] += 1
                        else:
                            result = self.core.quota.refresh(email, interactive=False)
                            if (result.get("official_ok") and not result.get("stale") and not result.get("busy")
                                    and str(result.get("account_email") or result.get("account") or "").casefold() == email.casefold()):
                                progress["ok"] += 1
                                if not devices_fresh(result):
                                    progress["device_pending"] += 1
                            elif result.get("auth_required"):
                                progress["skipped"] += 1
                            else:
                                progress["failed"] += 1
                    except Exception:
                        progress["failed"] += 1
                    progress["done"] += 1
                    notify()
            finally:
                progress["finished"] = True
                self.batch_refresh_operation.update(operation_id, progress)
                self._quota_thread_lock.release()
                self._notify_js("window.__rdcOnQuotaBatchUpdate && window.__rdcOnQuotaBatchUpdate(" +
                                json.dumps(progress, ensure_ascii=True) + ")")
        try:
            threading.Thread(target=work, daemon=True, name="quota-batch").start()
        except RuntimeError:
            self.batch_refresh_operation.update(operation_id, {"total": len(targets), "done": 0, "ok": 0, "skipped": 0, "failed": len(targets), "finished": True})
            self._quota_thread_lock.release()
            return {"ok": False, "error": "未能开始批量刷新。"}
        return {"ok": True, "pending": True, "total": len(targets), "operation_id": operation_id}

    def _quota_loop(self):
        while not self._quitting:
            try:
                # One serialized background refresh at a time, never opens a browser.
                if not self._quota_thread_lock.locked():
                    active = getattr(self.core, "connection_refresh_due", lambda: None)()
                    if active and not self.core.quota.snapshot(active).get("auth_required"):
                        self.launch_quota_refresh(interactive=False, email=active, manual=False)
                        time.sleep(15)
                        continue
                    for row in self.quota_accounts():
                        email = row.get("email")
                        if email and self.core.quota.due(email):
                            self.launch_quota_refresh(interactive=False, email=email, manual=False)
                            break
            except Exception:
                pass
            time.sleep(15)

    # ---------------------------------------------------------- 托盘与生命周期

    def build_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem("显示主界面", self._tray_show, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("启动远程代理", self._tray_start),
            pystray.MenuItem("停止远程代理", self._tray_stop),
            pystray.MenuItem("打开日志", self._tray_log),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出", self._tray_quit),
        )
        try:
            kwargs = {}
            if is_macos():
                from AppKit import NSApplication
                kwargs["darwin_nsapplication"] = NSApplication.sharedApplication()
            self.tray = pystray.Icon("rdc_tools", make_icon(), "RDC Tools 管理面板", menu, **kwargs)
            if is_macos():
                # pystray invokes its setup callback on a worker thread.
                # AppKit status item updates must run on the main thread.
                from PyObjCTools import AppHelper
                def setup(icon):
                    def visible():
                        if not self._quitting:
                            try:
                                icon.visible = True
                            except Exception:
                                self._tray_ready = False
                    AppHelper.callAfter(visible)
                self.tray.run_detached(setup=setup)
            else:
                threading.Thread(target=self.tray.run, daemon=True, name="tray").start()
            self._tray_ready = True
        except Exception:
            self.tray = None
            self._tray_ready = False

    def _show_main_window(self):
        if self._quitting or self.window is None:
            return
        if is_macos():
            bring_back(self.window, platform="darwin")
        else:
            self.window.show()
            self.window.restore()

    def _tray_show(self, icon=None, item=None):
        self._show_main_window()

    def _tray_start(self, icon=None, item=None):
        self.core.start()

    def _tray_stop(self, icon=None, item=None):
        self.core.stop()

    def _tray_log(self, icon=None, item=None):
        self.api.open_full_log(0)

    def _tray_quit(self, icon=None, item=None):
        self.quit()

    def _on_closing(self):
        if self._quitting:
            return True
        if is_macos():
            # The red button should minimize to the Dock rather than order
            # the window out. Even if the menu-bar icon is unavailable, the
            # running panel can still be restored without launching an agent.
            minimize_to_dock(self.window)
            return False
        if not self._tray_ready:
            return True
        try:
            self.window.hide()
        except Exception:
            pass
        return False

    def _begin_quit(self):
        if self._quitting:
            return False
        self._quitting = True
        try:
            self.gpt_bridge.cancel()
            self.native_import.cancel()
        except OSError:
            pass
        try:
            self.batch_auth.stop()
        except Exception:
            pass
        return True

    def quit(self):
        if not self._begin_quit():
            return
        if is_macos():
            # Explicit quit from JS/menubar/update uses Cocoa's main loop.
            # Do not stop the loop before its native termination callback.
            request_macos_quit()
            return
        try:
            if self.tray:
                self.tray.stop()
        except Exception:
            pass
        try:
            if self.window:
                self.window.destroy()
        except Exception:
            pass
        sys.exit(0)

    def sync_window_frame(self, mode):
        hwnd = getattr(self, "_frame_hwnd", 0)
        if not hwnd and self.window is not None and is_windows():
            hwnd = native_hwnd(self.window)
            self._frame_hwnd = hwnd
        return apply_frame_theme(hwnd, mode)

    def _prepare_window_frame(self):
        if is_windows():
            self._frame_hwnd = native_hwnd(self.window)
            self._brand_icon_handles = apply_window_icon(self._frame_hwnd, BASE_DIR / "web" / "assets" / "rdc-icon.ico")
            self.sync_window_frame(effective_theme(self.core.config.get("theme", "system")))

    def run(self, background=False):
        start_hidden = hide_on_login(background, self.core.config)
        self.window = webview.create_window(
            "RDC Tools · 独立测试预览" if self.preview else "RDC Tools · 账号与设备管理",
            str(WEB_INDEX),
            js_api=self.api,
            width=1180,
            height=820,
            min_size=(880, 620),
            hidden=start_hidden,
            background_color="#15191d" if effective_theme(self.core.config.get("theme", "system")) == "dark" else "#f1f3f5",
            text_select=True,
        )
        self.window.events.closing += self._on_closing
        if is_windows():
            self.window.events.before_show += self._prepare_window_frame
        if is_macos():
            install_macos_reopen(self._show_main_window, lambda: self._quitting, self._begin_quit)
        self.build_tray()
        def on_ready():
            if start_hidden:
                deadline = time.monotonic() + 3
                while self._tray_ready and self.tray and not self.tray.visible and time.monotonic() < deadline and not self._quitting:
                    time.sleep(0.1)
                if not self._quitting and not (self._tray_ready and self.tray and self.tray.visible):
                    self._show_main_window()
            while not self._quitting and self.instance:
                if self.instance.poll_show():
                    self._show_main_window()
                time.sleep(1)
        webview.start(on_ready, gui="edgechromium" if is_windows() else None, private_mode=True, storage_path=str(self.core.data_dir / "webview-data"))


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--smoke-test":
        import rdc_runtime, rdc_quota, rdc_dpapi, rdc_connections, rdc_focus
        from mcp import ClientSession
        from mcp.client.auth import OAuthClientProvider
        from mcp.client.streamable_http import streamable_http_client
        from mcp.shared.auth import OAuthClientMetadata, OAuthToken, OAuthClientInformationFull
        if sys.platform == "win32":
            from keyring.backends.Windows import WinVaultKeyring
            # Exercise the shipped native encrypted record implementation, not just imports.
            import tempfile
            with tempfile.TemporaryDirectory(prefix="rdc-dpapi-smoke-") as directory:
                vault = rdc_dpapi.WindowsDPAPIVault(directory)
                account = "package-smoke@example.test"
                value = {"tokens": {"access_token": "synthetic-" + "x" * 12000}}
                vault.write(account, value)
                assert rdc_dpapi.WindowsDPAPIVault(directory).read(account) == value
                vault.delete(account)
                assert vault.read(account) is None
        elif sys.platform == "darwin":
            from keyring.backends.macOS import Keyring
        with Image.open(BASE_DIR / "web" / "assets" / "rdc-icon.png") as brand:
            assert brand.size == (512,512)
        from rdc_update import tls_context
        ca_roots = tls_context().cert_store_stats().get("x509_ca",0)
        report = {"ok": WEB_INDEX.is_file() and ca_roots > 0, "update_tls_roots": ca_roots, "brand_icon": "rdc-icon", "platform": sys.platform, "resource": WEB_INDEX.name,
                  "candidate": True, "entrypoint": "rdc_gui.pyw", "version": APP_VERSION,
                  "vault_smoke": "DPAPI synthetic roundtrip" if sys.platform == "win32" else "import only",
                  "update_worker": (Path(sys.executable).parent/"RDC Mac Update Worker").is_file() if is_macos() else (BASE_DIR / "native-import" / "UpdateWorker.exe").is_file(),
                  "native_reader": native_import_supported(), "native_flow": flow_supported(), "helper_version": json.loads((BASE_DIR / "browser-import" / "manifest.json").read_text(encoding="utf-8"))["version"]}
        from rdc_node import smoke_managed_runtime
        report.update(smoke_managed_runtime())
        Path(sys.argv[2]).write_text(json.dumps(report), encoding="utf-8")
        if not report["ok"]:
            raise SystemExit(1)
        return
    if is_windows():
        from rdc_webview import ensure_webview2
        if not ensure_webview2():
            return
    if len(sys.argv) >= 2 and sys.argv[1] == "--qa-preview":
        import argparse
        from rdc_preview import PreviewCore
        parser = argparse.ArgumentParser()
        parser.add_argument("--qa-preview", action="store_true")
        parser.add_argument("account", nargs="?")
        parser.add_argument("--page", choices=("Overview", "Devices", "Accounts", "Relations", "Diagnostics", "Settings"), default="Overview")
        parser.add_argument("--theme", choices=("system", "light", "dark"), default="system")
        parser.add_argument("--background", action="store_true")
        parser.add_argument("--startup-visible", action="store_true")
        args = parser.parse_args()
        preview = PreviewCore(args.account)
        preview.config["preview_page"] = args.page
        preview.config["theme"] = args.theme
        preview.config["startup_minimized"] = not args.startup_visible
        RDCApp(preview).run(background=args.background)
        return
    lock = InstanceLock(default_data_dir())
    if not lock.acquire():
        if "--background" not in sys.argv[1:]:
            lock.request_show()
        return
    try:
        app=RDCApp(instance=lock)
        if is_macos() and len(sys.argv)==3 and sys.argv[1]=="--update-restart":
            marker=Path(sys.argv[2])
            try:
                root=(default_data_dir()/"updates").resolve(strict=True)
                parent=marker.parent.resolve(strict=True)
                if marker.name=="restart-ready" and parent.parent==root and parent.name.startswith("update-") and not marker.exists() and not marker.is_symlink():
                    app.update_restart_marker=parent/marker.name
            except OSError:
                pass
        app.run(background="--background" in sys.argv[1:])
    finally:
        lock.release()


if __name__ == "__main__":
    main()
