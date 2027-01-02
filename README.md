<img src="web/assets/rdc-icon.png" width="72" height="72" alt="RDC Tools logo" />

# RDC Tools

管理自己已授权的 RDC 账号、官方额度、GPT 关联记录及远控设备的桌面工具。

**Windows x64 · macOS Apple Silicon / Intel · 官方 MCP OAuth**

[English](README.en.md) · [安装与升级](packaging/INSTALL.md) · [Agent 安装指令](docs/AGENT-INSTALL.md) · [GitHub Releases](https://github.com/rizetngan/rdc-tools/releases)

## 下载 2.0.4

| 系统 | 推荐安装包 | 便携包 |
|---|---|---|
| Windows x64 | [EXE 安装版](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-Tools-2.0.4-windows-x64-setup.exe) | [ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-Tools-2.0.4-windows-x64.zip) |
| macOS Apple Silicon | [DMG（社区版）](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-Tools-2.0.4-macos-arm64.dmg) | [App ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-Tools-2.0.4-macos-arm64.zip) |
| macOS Intel | [DMG（社区版）](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-Tools-2.0.4-macos-x64.dmg) | [App ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-Tools-2.0.4-macos-x64.zip) |

[完整下载及 SHA-256 校验文件](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.4) · [可选浏览器助手 0.3.1](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-GPT-Importer-0.3.1.zip)

Windows 安装及更新组件已通过自动化验收，RC3 已在实际 Windows 电脑完成登录身份及关联读取验收。macOS 两种架构为 ad-hoc 签名的社区构建，尚未获得 Apple Developer ID 签名、公证或物理 Mac 用户验收。首次打开可能被系统拦截；仅在核实来源和校验值、且确认信任后，使用 macOS 系统提供的单应用打开选项（如果存在）。不要关闭系统安全保护。见[安装说明](packaging/INSTALL.md)。

## 界面预览

实际前端回归截图，使用匿名演示数据，非真实账号或额度。

![控制台](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-01-Overview-light-1180.png)
![账号与额度（深色）](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-02-Accounts-dark-1180.png)

[设备中心](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-11-Devices-light-1180.png) · [GPT 关联](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-12-Relations-light-1180.png) · [设置](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-04-Settings-light-1180.png)

## 主要功能

- **控制台**：本机连接、当前额度、GPT 账号及准备步骤；已完成操作自动标记，按未完成步骤引导。
- **账号与额度**：RDC、GPT 两种视角，显示用户确认的 GPT 身份、关联设备、已授权官方额度及重置时间。支持列表/卡片、筛选、单个/全部刷新、记录删除和恢复。
- **设备中心**：按 RDC 账号下拉选择设备，显示官方在线/离线及最近在线记录；设备查询失败时保留上次已确认列表并标明待刷新。保留每条真实连接标识。
- 读取 GPT 账号及可见 RDC 关联，不需要手填邮箱。Windows Chrome/Edge 使用系统原生读取，EgoLite 使用已有官方 SDK；普通 macOS Chrome/Edge 使用配套浏览器助手。导入关联不等于授予额度或设备权限。独立进行官方 OAuth 授权读取额度；主动操作时核对账号，保护外部独立官方客户端。
- 新 RDC 账号通过浏览器首次登录并授权；已授权账号支持批量刷新额度与设备，无需重复登录。 同一 RDC 账号可以关联多个 GPT：在设备中心选择「同步 GPT 关联」，逐个读取已登录 GPT 的连接页；工具保留各 GPT 独立的最近读取结果，不根据 RDC 邮箱推测 GPT 身份。授权状态和结果可持续读取，不依赖单一浏览器回调通知。
- **批量授权**（账号与额度 → 「批量授权」）：自动列出已导入的待授权 RDC 邮箱，只需在对应的密码框填写密码，空白行跳过；也可粘贴其他「邮箱,密码」列表。提交后，逐个用独立临时 Chrome/Edge 窗口在官方页面自动填写邮箱密码并同意授权，完成额度与设备读取。走的就是单账号「授权读取 RDC 额度与设备信息」同一套官方 OAuth 授权流程；账号没有在线设备时，官方登录后先显示「添加设备」页，工具会自动回到官方授权确认页继续完成，不需要安装设备。只支持邮箱+密码账号，不支持 Google 登录；遇到验证码、二次验证或 Google 登录会立即暂停整批并说明原因；密码只用于本次授权，不保存、不写入日志或状态。另提供「手动逐个授权」备用方式：只粘贴邮箱列表，逐个在系统浏览器人工登录并同意。
- 账号授权后尽可能回到应用；Windows 使用当前用户 DPAPI、macOS 使用 Keychain。失败保留注明更新时间的历史数据。默认不读取密码、Cookie 或隐藏会话，不做自动账号轮换；仅在你主动发起批量自动授权时临时使用当次输入的密码，授权结束后不保留。
- 设置集中管理代理、主题、启动与保活。可选择开机自启时最小化到托盘或菜单栏，手动打开始终显示窗口。Windows 另可选择等待 V2rayN 网络就绪（singbox_tun、10808、RDC 服务 HTTP 200）后自动连接；默认关闭，手动启动不受影响。
- 2.0.3 统一本机连接状态，过期设备缓存不再误判离线；默认固定官方客户端 0.3.9 并优先复用本地组件，避免每次启动重新解析最新版。
- 2.0.4 修复 macOS 窗口关闭／最小化后的 Dock 与菜单栏恢复；检查更新与账号刷新分离，增加明显入口、整体超时和恢复提示。
- 启动及运行期间定期检查 GitHub 更新。标准 Windows 安装可在确认后自动下载、校验、备份、安装并重启；失败尝试回退。从 2.0.2 起，macOS 正常安装的应用也可验证项目免费签名后自动替换和重启；首次从 2.0.1 升级需要手动安装。便携版或不可写安装路径使用下载流程。

## 使用顺序

1. 控制台选择或确认 GPT 账号；如果尚未关联 RDC，在官方页面完成绑定。
2. 点击「读取 GPT 账号与 RDC 关联」，选择已登录的浏览器，核对自动读取的身份、工作区及关联列表。未核验的旧记录位于历史区，不作为当前 GPT 账号。
3. 对需要查看额度的 RDC 账号选择「授权读取 RDC 额度与设备信息」，在官方浏览器页面核对目标账号并授权。导入关系和额度授权是不同操作。多个账号可在账号与额度页使用「批量授权」逐个完成。
4. 在账号与额度查看当前设备/额度及 GPT 关联；使用「切换到本机」前确认目标账号及正确设备。仅对自己已授权的连接进行操作；本机在线不等于 GPT 已选择该连接。
5. 设备中心按账号与 GPT 关联查找其他设备。使用 GPT 对话完成授权范围内的远程操作。独立官方客户端不会被本工具接管。

## 安装与更新

标准 Windows EXE 不需要管理员权限；便携 ZIP 解压后打开 `app/RDC Tools.exe`。macOS 选择对应架构并将 App 移至 Applications。官方 CLI 需要 Node.js 22.12+，使用显式代理要求 22.21+ 或 24.5+；Windows 需要 WebView2 Evergreen Runtime。详见 [安装说明](packaging/INSTALL.md)。

[复制给 Agent 的安装/升级指令](docs/AGENT-INSTALL.md)。安装目录和用户数据分离，覆盖更新不会覆盖账号、设备或授权记录；不要同时运行多个管理器，也不要上传私有数据。

## 开发及验证

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python rdc_gui.pyw
```

`python rdc_gui.pyw --qa-preview --page Accounts --theme light` 使用匿名数据，隔离真实设备。

[2.0.4 原生构建与测试](https://github.com/rizetngan/rdc-tools/actions/workflows/build.yml) · [技术验证说明](docs/VALIDATION.md) · [历史候选版本](https://github.com/rizetngan/rdc-tools/releases) · [浏览器助手](browser-import/README.md)

## 参考

[Desktop Commander 官方连接文档](https://desktopcommander.app/help/devices/connect-computer) · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [Antigravity Tools](https://github.com/lbjlaq/Antigravity-Manager)（额度显示和桌面信息组织参考）。
