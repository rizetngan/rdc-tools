# RDC Tools

轻量的 Desktop Commander Remote 管理面板：管理自己已授权的账号与设备、查看连接和官方额度，并安全地启停本工具托管的客户端。

**Windows · macOS · Python + 系统 WebView · 官方 MCP OAuth**

[English](README.en.md) · [安装和升级](packaging/INSTALL.md) · [验收说明](docs/VALIDATION.md)

> 2.0.0 候选版。隔离逻辑和 SDK 模拟测试通过；Windows/macOS 原生构建、真实 OAuth 首次授权和安装尚需验证。暂不能视为正式发行。

## 功能

- 一个接管关系列表：账号、设备、授权、当前状态和完整 ID，避免两张表重复操作。
- 独立维护通道保护：只控制本工具启动并记录身份的进程，不停止外部官方 CLI；发现旧版守护进程时提示用户处理。
- 安全切换：防重复操作、验证本次启动、失败尝试恢复原身份和原运行状态。
- 持久手动停止：设置允许保活也不会把用户明确停止的运行状态自动恢复；用户主动启动后才允许托管保活。用户明确开启“登录自启与保活”时登记当前用户的面板登录启动项，不另建竞争的远程守护。
- 官方额度：一次显式 OAuth，账号核对后才保存授权，使用 Windows Credential Manager 或 macOS Keychain；自动续期和刷新依赖官方服务许可。显示时间与状态，失败保留标注过期的已核实数据，不用本地日志冒充官方额度。
- 官方设备状态：同一已授权账号、同一官方 MCP 会话读取设备状态。只有完整 ID 匹配且数据仍新鲜时标为官方在线。
- 统一 HTTP(S) 代理设置；修改后对额度请求生效，托管客户端需要手动重启。
- 独立诊断区：日志日选择、暂停跟随、完整日志、代理与保活配置；适配系统深浅色和不同窗口宽度。

## 下载和安装

正式构建将在 GitHub Releases 提供：

| 系统 | 安装方式 |
|---|---|
| Windows x64 | Setup EXE（推荐），或 Portable ZIP |
| macOS Apple Silicon/Intel | 对应架构 DMG 或 App ZIP |

请核对 SHA-256；候选包未完成签名/公证时应按候选包处理，不关闭系统安全机制。安装程序不会自动启动远程客户端、杀进程或修改现有账户文件。

官方 Node.js ≥22.12；明确配置代理时需 [Node.js 22.21+ 或 24.5+](https://nodejs.org/download/release/v22.21.0/docs/api/cli.html#--use-env-proxy)。Windows 使用 WebView2，macOS 使用 WKWebView。详细步骤见[安装和升级](packaging/INSTALL.md)。

## 使用流程

1. 打开 RDC Tools，确认当前状态；外部官方 CLI 在线时本工具仅展示，不会接管或关闭。
2. 使用“新增授权”，核对官方网页显示的设备码与目标账号。授权进入档案，不自动切换现有身份。
3. 在没有独立客户端/旧守护进程干扰时，选择接管关系并切换。显示本地就绪或官方在线，禁止把两者混为一谈。
4. 在额度卡片选择“授权额度”，通过系统浏览器显式授权本工具的独立官方 MCP 客户端。浏览器账号必须与目标账号一致；之后刷新无需主动再次弹窗，若服务撤销授权则需要重新授权。
5. 诊断区设置代理、保活及查看日志。停止与解除授权是不同操作；解除授权会影响官方设备。

默认数据目录与安装包分离。既有版本先保留完整数据备份，必要时通过明确设置 `RDC_TOOLS_DATA_DIR` 选择旧数据目录（不要同时运行两个管理器）。详细边界见[安装说明](packaging/INSTALL.md)。

## 开发

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python rdc_gui.pyw
```

需要隔离界面预览时：

```sh
python rdc_gui.pyw --qa-preview
```

演示使用虚构设备、示例数据，不读取正式设备文件，也不启动/停用真实客户端。真实额度测试可提供显式目标邮箱作为额外参数；仅该账号独立的 OAuth 授权会保存在系统凭据保险库。

本项目不包含用户账号、设备 UUID、令牌、备份、日志或浏览器会话。设备档案属于本机私人数据，请勿上传仓库。

## 原理参考

- [Desktop Commander 官方远程连接](https://desktopcommander.app/help/devices/connect-computer)
- [官方 MCP 自定义客户端说明](https://desktopcommander.app/help/getting-started/connect-to-muse)
- [官方授权元数据](https://mcp.desktopcommander.app/.well-known/oauth-authorization-server)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Antigravity Manager 会话管理](https://github.com/lbjlaq/Antigravity-Manager/blob/main/src-tauri/src/modules/oauth.rs)：借鉴按客户端关联授权的会话管理，不复制身份轮换或接入私有接口。
- [Antigravity Manager #4371](https://github.com/lbjlaq/Antigravity-Manager/pull/4371)：刷新互斥问题及提议（该 PR 已关闭，并非已合并结论）。
- [Antigravity Manager #4366](https://github.com/lbjlaq/Antigravity-Manager/pull/4366)：真实额度优先于默认显示值的回归修复。
