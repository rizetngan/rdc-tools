# RDC Tools

轻量的 Desktop Commander Remote 管理面板：管理自己已授权的账号与设备、查看连接和官方额度，并安全地启停本工具托管的客户端。

**Windows · macOS · Python + 系统 WebView · 官方 MCP OAuth**

[English](README.en.md) · [安装和升级](packaging/INSTALL.md) · [验收说明](docs/VALIDATION.md)

> **2.0.0 RC8 候选版**（Windows x64 / Intel Mac）。Windows/Intel 构建、界面回归及隔离 Chromium 扩展到本地测试主机回传通过。首次需加载浏览器助手 0.2.0；真实 GPT 登录页回传待实机验证。Apple Silicon RC8 等待构建，暂用 RC7。

## 功能

- 四个工作分栏：总览、账号与设备、运行诊断、设置；账号独立登记、官方额度及本地时间/重置倒计时，单账号/全部刷新、低额度提醒；账号行直接显示手动切换入口，设备折叠，完整 ID 可复制。
- GPT 连接记录：对目标 RDC 账号复制只读核验指令，在 GPT 端确认后人工登记状态及备注。不是 ChatGPT 实际实时绑定，也不读取其他应用凭证或自动改 OAuth。
- 显式官方授权成功后恢复本工具窗口；系统阻止激活时保留通知，不关闭浏览器，后台刷新不会抢焦点。
- 独立维护通道保护：只控制本工具启动并记录身份的进程，不停止外部官方 CLI；发现旧版守护进程时提示用户处理。
- 安全切换：防重复操作、验证本次启动、失败尝试恢复原身份和原运行状态。
- 持久手动停止：设置允许保活也不会把用户明确停止的运行状态自动恢复；用户主动启动后才允许托管保活。用户明确开启“登录自启与保活”时登记当前用户的面板登录启动项，不另建竞争的远程守护。
- 官方额度：一次显式 OAuth，账号核对后才保存授权，Windows 使用当前用户 DPAPI 加密文件（支持完整凭证，不受 Generic Credential 大小限制），macOS 使用 Keychain；自动续期和刷新依赖官方服务许可。账号独立额度缓存可跨重启显示历史值，默认10分钟轮询、单次刷新互斥；失败保留标注过期的已核实数据，不用本地日志冒充官方额度。
- 官方设备状态：同一已授权账号、同一官方 MCP 会话读取设备状态。只有完整 ID 匹配且数据仍新鲜时标为官方在线。
- 统一 HTTP(S) 代理设置；修改后对额度请求生效，托管客户端需要手动重启。
- 运行诊断：日志日期、暂停跟随、完整日志及本机近7日统计；设置集中管理代理/保活、系统/浅/深主题与发布页。

## 界面预览

以下为 RC6 实际前端渲染，使用匿名演示数据，不是真实账号额度。

![使用导航（浅色）](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-07-Guide-light-1180.png)

![使用导航（深色）](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-07-Guide-dark-1180.png)

**其他页面：** [总览](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-01-Overview-light-1180.png) · [账号与设备](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-02-Accounts-light-1180.png) · [展开设备](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-06-Devices-expanded-light.png) · [运行诊断](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-03-Diagnostics-light-1180.png) · [设置](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-04-Settings-light-1180.png) · [新增授权](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-05-Authorization-light.png)

**RC6 新操作：** [GPT 连接记录](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-08-GPT-connection-light.png) · [登记账号](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-09-Register-account-light.png)

## 下载和安装

[GitHub Releases](https://github.com/rizetngan/rdc-tools/releases) 中有候选包；完成验收后发布正式版：

| 系统 | 安装方式 |
|---|---|
| Windows x64 | [Setup EXE（推荐）](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.8/RDC-Tools-2.0.0-rc.8-windows-x64-setup.exe) · [便携 ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.8/RDC-Tools-2.0.0-rc.8-windows-x64.zip) |
| macOS Apple Silicon（RC7；RC8 构建中） | [DMG](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.7/RDC-Tools-2.0.0-rc.7-macos-arm64.dmg) · [App ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.7/RDC-Tools-2.0.0-rc.7-macos-arm64.zip) |
| macOS Intel | [DMG](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.8/RDC-Tools-2.0.0-rc.8-macos-x64.dmg) · [App ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.8/RDC-Tools-2.0.0-rc.8-macos-x64.zip) |

请核对 SHA-256；候选包未完成签名/公证时应按候选包处理，不关闭系统安全机制。安装程序不会自动启动远程客户端、杀进程或修改现有账户文件。

官方 Node.js ≥22.12；明确配置代理时需 [Node.js 22.21+ 或 24.5+](https://nodejs.org/download/release/v22.21.0/docs/api/cli.html#--use-env-proxy)。Windows 使用 [WebView2 Evergreen Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)，若未安装会提示下载并退出旧引擎；macOS 使用 WKWebView。详细步骤见[安装和升级](packaging/INSTALL.md)。

## 使用流程

1. 打开 RDC Tools，确认当前状态；外部官方 CLI 在线时本工具仅展示，不会接管或关闭。
2. 使用“新增账号”仅登记 RDC 邮箱，点击“授权额度”在官方浏览器授权。若需要远程设备，点击“绑定设备”，核对官方网页的设备码与目标账号。不自动切换现有身份。
3. 在没有独立客户端/旧守护进程干扰时，选择接管关系并切换。显示本地就绪或官方在线，禁止把两者混为一谈。
4. 在账号与设备页对目标账号选择“授权额度”，通过系统浏览器显式授权本工具的独立官方 MCP 客户端。浏览器账号必须与目标账号一致；之后刷新无需主动再次弹窗，若服务撤销授权则需要重新授权。
5. 复制“GPT 核验指令”，在已授权的 GPT 连接中核对目标 RDC 账号及设备，再手动记录。切换连接只改变由本工具管理的本地设备；GPT 仍需选择对应已授权连接。官方额度独立，不合并也不自动轮换绕过服务限制。
6. 在运行诊断页查看日志，在设置页配置代理、保活与主题。停止与解除授权是不同操作；解除授权会影响官方设备。

默认数据目录与安装包分离。既有版本先保留完整数据备份，必要时通过明确设置 `RDC_TOOLS_DATA_DIR` 选择旧数据目录（不要同时运行两个管理器）。详细边界见[安装说明](packaging/INSTALL.md)。

## 开发

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python rdc_gui.pyw
```

需要隔离界面预览时：

```sh
python rdc_gui.pyw --qa-preview --page Accounts --theme light
```

演示使用虚构设备、示例数据，不读取正式设备文件，也不启动/停用真实客户端。真实额度测试可提供显式目标邮箱作为额外参数；仅该账号独立的 OAuth 授权会保存在系统凭据保险库。

本项目不包含用户账号、设备 UUID、令牌、备份、日志或浏览器会话。设备档案属于本机私人数据，请勿上传仓库。

## 原理参考

- [Antigravity 额度卡片](https://github.com/lbjlaq/Antigravity-Manager/blob/main/src/components/accounts/GroupQuotaCard.tsx)：借鉴百分比、重置倒计时和状态分层。
- [ChatGPT 连接和管理应用账号](https://help.openai.com/zh-hans-cn/articles/20001494-connecting-and-managing-app-accounts-in-chatgpt)：按已授权的连接进行人工核验。
- [Desktop Commander 账号归属](https://desktopcommander.app/help/account-billing/multiple-ai-accounts)：本机代理、远程账号与 AI 客户端授权是独立关系。

- [Desktop Commander 官方远程连接](https://desktopcommander.app/help/devices/connect-computer)
- [官方 MCP 自定义客户端说明](https://desktopcommander.app/help/getting-started/connect-to-muse)
- [官方授权元数据](https://mcp.desktopcommander.app/.well-known/oauth-authorization-server)
- [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [Antigravity 账号页与分栏参考](https://github.com/lbjlaq/Antigravity-Manager/blob/main/README_ZH.md#界面截图)：借鉴导航与信息分层，不复制其 API 网关、账号调度等功能。
- [Antigravity Manager 会话管理](https://github.com/lbjlaq/Antigravity-Manager/blob/main/src-tauri/src/modules/oauth.rs)：借鉴按客户端关联授权的会话管理，不复制身份轮换或接入私有接口。
- [Antigravity Manager #4371](https://github.com/lbjlaq/Antigravity-Manager/pull/4371)：刷新互斥问题及提议（该 PR 已关闭，并非已合并结论）。
- [Antigravity Manager #4366](https://github.com/lbjlaq/Antigravity-Manager/pull/4366)：真实额度优先于默认显示值的回归修复。

### 使用导航

右上角打开「使用导航」，可查看账号授权、设备绑定、远程连接、额度读取、自启保活、代理与版本更新。每一行显示当前可核实的状态并跳到已有设置；未开启可选项不是错误，外部客户端受保护。


## RC7 候选：GPT 连接批量导入
[下载可选浏览器助手](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.7/RDC-GPT-Importer-0.1.0.zip)；用户主动在 GPT 插件详情页运行可选 Chrome/Edge 扩展，核对可见邮箱并复制。在 RDC Tools 账号与设备中导入、预览并确认；也可从 GPT 只读核验结果直接粘贴。导入只登记账号和历史映射，不执行额度或设备授权。详见 [浏览器导入器](browser-import/README.md)。


[RC7 导入界面预览](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.7/RDC-RC7-10-GPT-import-light.png) · [RC6 历史候选版](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.0-rc.6)


## RC8 候选：连接 GPT 后自动回传
改为软件启动官方浏览器页面，用户在浏览器助手确认可见的 RDC 账号，专用本地 Native Messaging 桥接回传，不复制粘贴。首次需加载浏览器助手 0.2.0，仍保留手动导入。官方 GPT OAuth 不开放读取其他插件绑定权限；此功能不读取 GPT 凭证。详见 [浏览器助手](browser-import/README.md)。


[RC8候选下载及校验和](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.0-rc.8) · [浏览器助手 0.2.0](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.8/RDC-GPT-Importer-0.2.0.zip)


## RC9 候选（验证中）：设备优先管理中心
控制台、设备中心、账号与额度、连接关系四个主页面；诊断、设置保留。本机接入账号更换与远程电脑操作路径严格区分，按账号读取官方设备状态、不把历史数据当作在线；同一电脑需人工确认展示分组。RC8自动回传和手动导入都保留。详见 [RC9 交互说明](docs/RC9-DEVICE-CENTER.md)。
