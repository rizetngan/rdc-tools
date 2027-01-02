<p align="center"><img src="web/assets/rdc-icon.png" width="84" alt="RDC Tools" /></p>
<h1 align="center">RDC Tools</h1>
<p align="center">在一处查看 RDC 账号额度、GPT 关联和远控设备，管理本机远控连接。</p>
<p align="center"><a href="README.en.md">English</a> · <a href="https://github.com/rizetngan/rdc-tools/releases/latest">下载正式版</a> · <a href="docs/USAGE.md">详细使用帮助</a> · <a href="docs/AGENT-INSTALL.md">Agent 安装</a></p>

## 下载与安装

当前正式版：**2.0.6**。支持 Windows x64 和 macOS（Apple Silicon / Intel）。
2.0.6 安装包内置 Node.js 22.24 LTS 和 npm。已安装符合安全基线且完整的 Node.js/npm 会直接复用，否则自动启用内置环境，无需手动安装、不修改系统 PATH；首次启动官方远控客户端时会自动准备匹配版本，已有组件直接复用。

| 系统 | 推荐安装包 | 便携版 |
|---|---|---|
| Windows x64 | [EXE](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-windows-x64-setup.exe) | [ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-windows-x64.zip) |
| macOS Apple Silicon（M 系列） | [DMG](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-arm64.dmg) | [APP ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-arm64.zip) |
| macOS Intel | [DMG](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-x64.dmg) | [APP ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-x64.zip) |

Windows 运行安装包或解压 ZIP 后打开程序；macOS 将应用拖入「应用程序」。首次使用前请按[安装与升级说明](packaging/INSTALL.md)核对依赖及校验值。Mac 社区构建采用 ad-hoc 签名，未经过 Apple 公证。

## 先理解三个对象

- **GPT 账号**：决定在 ChatGPT 中可以使用哪些已经绑定的 RDC 账号。
- **RDC 账号**：拥有独立的额度、设备列表；同一个 RDC 账号可以关联多个 GPT。
- **设备**：对应实际远控电脑。本机一次使用一个 RDC 账号，其他设备可属于不同账号。

读取 GPT 关联、授权读取 RDC 额度与设备、切换本机远控是三个不同的操作。仅仅导入账号信息，并不会自动获得额度查询权限或改变 GPT 的连接。

## 第一次使用

### 1. 控制台：确认当前账号与连接进度

打开工具，先查看「本机远控连接」，并在「连接进度」选择需要管理的 GPT 账号。已完成的步骤会自动标记，不必重复操作。

![控制台：本机连接、额度、GPT 账号及连接进度](docs/images/2.0.4/01-console.png)

根据你的实际情况：

| 当前情况 | 下一步 |
|---|---|
| GPT 已绑定 RDC | 直接点击「读取 GPT 账号与 RDC 关联」 |
| GPT 已登录，但未绑定 RDC | 在同一个浏览器登录 RDC，进入 GPT 的连接页面绑定后，再读取关联 |
| 尚未登录 GPT | 在浏览器先登录目标 GPT，再绑定 RDC 并读取关联 |
| 已完成导入和授权 | 直接查看额度或管理本机连接 |

选择已登录目标账号的浏览器，核对自动读取的 GPT 身份、工作区及 RDC 列表。无需手动填写 GPT 邮箱。[查看读取结果核对界面](docs/images/2.0.4/09-gpt-read.png)。Windows Chrome / Edge、支持的 EgoLite 环境以及 macOS Chrome / Edge 可使用原生读取。Mac 首次按系统提示授予辅助功能权限，返回软件重新读取。[Mac 原生读取说明](docs/MAC-NATIVE-READ.md)。需要时按工具提示配置[可选浏览器助手](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-GPT-Importer-0.3.1.zip)。

### 2. 账号与额度：授权并查看账号

点击「授权读取 RDC 额度与设备信息」，按浏览器提示登录并核对目标 RDC 账号；对于导入的多个待授权账号，也可以使用「批量授权」。授权成功后可刷新额度、重置时间与设备信息，而无需重复登录。

![账号与额度：账号列表、关联设备与 GPT、本机状态](docs/images/2.0.4/02-accounts.png)

### 3. 多个账号：按需批量授权

「账号与额度 → 批量授权」会列出已导入且待处理的 RDC 邮箱。只填写需要授权的账号对应密码，空白行跳过；也可选择手动逐个授权。密码只用于当次用户主动发起的授权，不保存到账号记录。遇到需要本人完成的验证时，按软件提示处理。

![批量授权：自动带入待授权邮箱，单独的密码输入框](docs/images/2.0.4/03-batch-authorization.png)

### 4. 本机远控：选择要使用的账号

在「账号与额度」选择目标 RDC 账号，点击「切换到本机」；或在控制台使用「切换本机 RDC 账号」。根据提示完成本机设备授权、启动远控并确认状态。[查看本机账号切换界面](docs/images/2.0.4/10-switch-local.png)。

- **正在使用 / 未连接** 是本机状态；「切换到本机」是操作按钮。
- 如果目标 GPT 已绑定该 RDC 账号，请在 GPT 中确认选择了正确的连接。
- 如果尚未绑定，应先完成 GPT 绑定。切换本机不会自动替你修改 GPT 的连接。

独立运行的官方 RDC 客户端仍由用户管理，工具不会擅自接管。

## 管理多个 GPT、RDC 账号和设备

### 两种账号视角

- 「按 RDC 账号」：查看这个 RDC 的剩余额度、关联 GPT、设备以及本机状态；支持列表 / 卡片、下拉筛选、搜索和排序。
- 「按 GPT 账号」：选择具体 GPT，查看最近读取的 RDC 关联和历史记录。切换 GPT 视角不会改变本机远控账号。

![按 GPT 账号查看 RDC 关联](docs/images/2.0.4/04-gpt-relationships.png)

### 设备中心

按 RDC、GPT、本机 / 其他设备及在线状态筛选。点击设备查看关联账号和可用连接；「同步 GPT 关联」逐个同步相应 GPT 的可见关系，「刷新设备」更新已授权账号的设备信息。历史设备与暂时未知状态会保留，不将同名不同 ID 的设备直接视为同一台。

![设备中心：设备列表、账号筛选与连接详情](docs/images/2.0.4/05-device-center.png)

## 设置、更新与帮助

- 在「设置」管理代理、开机自启、后台运行和显示主题。Windows 可选等待 V2rayN 网络就绪再自动启动远控。
- 软件启动及运行期间检查 GitHub 版本，右上角「检查更新」随时可用。标准可写安装支持确认后的应用内更新；旧版检查失败可直接从 Releases 下载对应安装包。
- macOS 可从 Dock 或菜单栏重新显示窗口；明确退出与隐藏窗口的行为不同。
- 点击「使用帮助」，按照自己的接入情况找到下一步。

![设置：启动偏好、主题及检查更新](docs/images/2.0.4/06-settings.png)

[使用帮助截图](docs/images/2.0.4/07-help.png) · [深色模式与账号卡片](docs/images/2.0.4/08-accounts-dark.png) · [完整使用指南与常见问题](docs/USAGE.md)

> 以上截图均来自 2.0.4 实际前端，使用隔离的虚拟账号、设备与额度数据，不包含个人账号或真实凭据。软件以官方授权为准；账号额度由 RDC 服务决定，不提供自动轮换或额外额度。

## 开发与其他资料

- [安装、更新、数据保留及故障排查](packaging/INSTALL.md)
- [复制给 Agent 的安装 / 升级指令](docs/AGENT-INSTALL.md)
- [浏览器助手说明](browser-import/README.md)
- [验证记录](docs/VALIDATION.md) · [2.0.5-rc.1 三平台 CI](https://github.com/rizetngan/rdc-tools/actions/runs/53276252979)

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
node tests/test_ui.cjs
python rdc_gui.pyw
```

界面预览可使用 `python rdc_gui.pyw --qa-preview --page Accounts --theme light`，不读取真实设备。

参考：[Desktop Commander 连接文档](https://desktopcommander.app/help/devices/connect-computer) · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [Antigravity Tools](https://github.com/lbjlaq/Antigravity-Manager)（桌面布局与额度展示参考）。
