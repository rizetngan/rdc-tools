## RDC Tools 2.0.1

### 更新内容
- 自动识别 GPT 登录邮箱和 RDC 关联，取消手填 GPT 邮箱及粘贴列表。Windows Chrome / Edge 默认使用原生读取，已安装 EgoLite 可使用其官方 SDK；普通 macOS Chrome / Edge 可使用可选浏览器助手 0.3.1。
- 同一读取流程核对账号与明确可见工作区；身份或工作区变化时拒绝保存。旧版未核验的 GPT 记录折叠到历史区，保留用户已确认的关联。
- 账号与额度、设备中心新增 RDC 账号下拉选择。支持精确筛选、跨页定位及按选择刷新，保留可选模糊搜索。
- 同一授权 RDC 账号下在线、离线设备随官方列表同步；保留最近已确认的设备名、ID、最近在线信息等，查询失败或重启时标记待刷新，不误删或误报在线。官方确认空列表才替换旧列表。
- 保留 Windows 应用内校验更新、开机自启最小化、深浅色模式、历史记录管理和独立官方客户端保护。

### 安装及验收
- Windows x64 EXE / ZIP、macOS Apple Silicon 和 Intel DMG / ZIP，各提供 SHA-256。macOS 社区构建 ad-hoc 签名，未 Developer ID 签名或公证；物理 Mac 真实首开及 Keychain 迁移仍待验。
- 本机 Windows RC3 流程经实际用户确认；Chrome / Edge 同标签页回归（慢加载、身份及工作区变化）、Windows 上 EgoLite SDK 合成页面正反例、界面和多设备缓存回归均通过。实际 EgoLite 登录及普通 Mac 真实浏览器场景未验证。
- GPT 关联读取是用户发起的可见页面快照，不是后台 GPT OAuth 实时同步。RDC 额度与设备通过独立官方授权查询。

### English
- Read the signed-in GPT account and visible RDC relationships without manually entering an email. Native Windows Chrome/Edge, installed EgoLite SDK, and optional browser helper 0.3.1 for regular macOS Chrome/Edge.
- Verify identity before and after association capture; keep unverified legacy records in history.
- Exact RDC account dropdowns, scoped refresh, online/offline device inventory and last-seen information; retain verified metadata on failed refresh, marked pending.
- Windows EXE/ZIP and macOS arm64/x64 DMG/ZIP with SHA-256 checksums. Mac builds are ad-hoc signed and not notarized; physical Mac and real EgoLite login acceptance remain unverified.