# 安装与升级 / Installation and upgrade

[中文首页](../README.md) · [English home](../README.en.md) · [使用帮助](../docs/USAGE.md) · [English guide](../docs/USAGE.en.md)

## 1. 选择安装包 / Choose your package

从[最新正式版](https://github.com/rizetngan/rdc-tools/releases/latest)下载系统和 CPU 架构对应的包及其同名 `.sha256`。不要把 CI 测试包当作正式版。

Download the correct OS/architecture package and its matching `.sha256` from the [latest stable release](https://github.com/rizetngan/rdc-tools/releases/latest).

| Platform | Recommended | Alternative |
|---|---|---|
| Windows x64 | `RDC-Tools-<version>-windows-x64-setup.exe` | Windows ZIP |
| macOS M series / Apple Silicon | `RDC-Tools-<version>-macos-arm64.dmg` | arm64 ZIP |
| macOS Intel | `RDC-Tools-<version>-macos-x64.dmg` | x64 ZIP |

Windows 校验：`Get-FileHash <downloaded-file> -Algorithm SHA256`；macOS 校验：`shasum -a 256 <downloaded-file>`。与同名校验文件比较。

### Windows

- 下载并运行 EXE，安装在当前用户环境，无需管理员权限；从开始菜单打开 RDC Tools。
- ZIP 解压后打开 `app/RDC Tools.exe`，或使用 `Install.cmd` 创建开始菜单入口。若被系统脚本策略拦截，请使用 EXE 或直接运行便携程序。
- 本软件需要 [WebView2 Evergreen Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。缺少时首启提示官方安装入口。

Run Setup EXE and open RDC Tools from Start. ZIP users should extract it first, then launch `app/RDC Tools.exe`; `Install.cmd` optionally creates a Start entry. If script policy blocks it, use the EXE or portable app. WebView2 is required; the app prompts for its official download if missing.

### macOS

- 确认处理器架构后，打开 DMG 并拖动 **RDC Tools.app** 到「应用程序」，或解压 ZIP 后移动 App。
- 社区版为 ad-hoc 签名，未经过 Apple Developer ID 签名及公证。核对来源与校验值后尝试打开；如系统仅提示无法验证开发者，在你确认信任该文件时可使用「系统设置 → 隐私与安全性」提供的单应用打开选项（若有）。遇到恶意软件、文件损坏或没有允许选项，停止并反馈错误。
- 左上角关闭或最小化窗口后，可从 Dock / 菜单栏重新打开；需要完全退出时使用退出操作。

Choose the correct architecture; move RDC Tools.app into Applications. The community build is ad-hoc signed, not Developer ID signed or notarized. Verify the source and checksum; if macOS offers a per-app opening option and you trust the file, follow [Apple's instructions](https://support.apple.com/en-us/102445). Stop if the system reports malware or damage. Reopen hidden/minimized windows from the Dock or menu bar; explicitly quit to exit.

### 依赖 / Prerequisites

2.0.6 安装包内置 Python、界面依赖、[Node.js 22.24.0 LTS 与 npm](https://nodejs.org/en/blog/release/v22.24.0)，无需另外安装 Node.js 或修改系统 PATH。启动时先识别已安装的原生架构 Node.js/npm（已更新至安全基线的 22.24+ 或 24.24+ LTS），符合要求直接复用，不符合才将内置环境校验解压到独立应用数据目录；自动准备固定的官方客户端 0.3.9；已有匹配组件直接复用。首次网络安装重新核对包版本，遇到缓存版本不存在会用隔离缓存重试，不清理系统 npm 缓存。源码运行仍需要开发环境 Node.js 22.12+（显式代理需 22.21+ 或 24.5+）。

Native 2.0.6 installers bundle Python, UI dependencies, and [Node.js 22.24.0 LTS with npm](https://nodejs.org/en/blog/release/v22.24.0). No system installation or PATH change is required. A verified native-architecture system Node/npm at or above the patched 22.24 or 24.24 LTS baseline is reused; otherwise the first launch verifies and extracts the private runtime into app data. It prepares the pinned official client 0.3.9 automatically, and reuses matching local components. Cold installs revalidate registry metadata and retry ETARGET with an isolated npm cache. Source/developer launches still require a compatible system Node.js.

## 2. 应用内更新 / In-app updates

2.0.4 启动后独立检查 GitHub 版本，运行期间定期检查。右上角或「设置 → 检查更新」均可主动触发。

- 标准可写 Windows 安装支持「立即更新」：下载、校验、用户确认、备份、安装并重新打开软件。失败时尝试恢复旧应用。
- 从 2.0.2 起，正常安装且可写的 Mac App 支持项目签名的应用替换更新，验证 Ed25519 签名及 SHA-256 后替换、重启并保留恢复副本。此项目更新签名不同于 Apple 公证。
- 2.0.1 或更早的 Mac 版本需要一次手动升级；便携、只读、位置异常或检查超时的旧版可从 Releases 下载对应 EXE / DMG / ZIP，核验后覆盖更新。
- 账号刷新不再阻塞更新检测。更新失败时还可打开正式发布页，应用不会静默安装。

2.0.4 checks independently of account refresh at launch and periodically (every six hours). Use Check for updates at the top or in Settings. Standard writable Windows installs support verified, confirmed updates with backup, replacement, restart and rollback where possible. Normally installed writable Mac apps have supported project-signed replacement updates since 2.0.2. Upgrade Mac 2.0.1 or earlier manually once. If the installed version cannot check or apply an update, download and verify the correct release package. Project update signatures are separate from Apple notarization.

![更新入口 / Update entry](../docs/images/2.0.4/06-settings.png)

## 3. 保留数据与连接 / Preserve data and connections

安装和账号数据独立。默认用户数据位置 / default data paths:

- Windows: `%LOCALAPPDATA%\RDC Tools`
- macOS: `~/Library/Application Support/RDC Tools`

正常覆盖更新不覆盖、导入或发布账号、设备、配置、授权及浏览器会话数据。升级前可在本机备份数据目录，保留原版本至验收完成。移除程序不等于删除用户数据。在同一数据目录不要同时运行多个管理器。仅在明确需要时使用 `RDC_TOOLS_DATA_DIR` 指向既有数据目录。

Normal upgrades keep the separate user data directory. Back it up locally if needed, retain the old package until verified, and never upload credential files or backups. Uninstalling application files does not remove user data. Do not run multiple managers on the same directory; use `RDC_TOOLS_DATA_DIR` only when explicitly selecting an existing data directory.

Windows 额度授权使用当前用户 DPAPI，macOS 使用 Keychain；不能简单将加密授权文件复制到其他电脑直接使用。旧版手填 GPT 记录只作为待核对历史；新版本从实际登录浏览器读取已确认 GPT 身份和 RDC 关联。

Windows quota grants use current-user DPAPI (legacy app-owned Credential Manager records may be read for compatibility); macOS uses Keychain. Protected grants are not portable credentials. Old manually entered GPT labels remain unverified history; confirmed identities and relationships are read from the signed-in browser.

安装包本身不会启动远控、停止独立运行的官方 RDC CLI 或默认注册竞争的看门狗。维护升级前确认正在进行的远控任务，保留独立 CLI。升级后核对应用版本、当前账号、设备与连接状态。

The installer does not take over independent official CLI sessions, start a remote agent or register a competing watchdog. Preserve ongoing work and confirm the correct app version/account/device after the upgrade.

## 4. 启动和后台运行 / Startup and background operation

在「设置」开启开机自启与保持远控连接，并按需勾选启动后最小化到托盘 / 菜单栏。手动打开仍显示窗口；是否自动连接取决于此前明确要求启动远控。关闭开机自启会移除本工具的用户级启动注册。旧版启动任务需要单独检查，避免多个管理器竞争。

Windows 可选等待 V2rayN 网络就绪：singbox_tun 在线、127.0.0.1:10808 可连及服务探测通过后再自动连接；默认关闭，手动启动不受此选项影响。

Enable the login-launch/keepalive option in Settings and choose whether login launches start minimized. Manual launches show the window. Automatic remote startup depends on a previously requested start. Existing legacy startup tasks should be checked separately to prevent competing managers. Windows optionally waits for V2rayN network readiness before automatic connection; manual launch is unaffected.

## 5. 给 Agent 安装 / Agent installation

[复制安装或升级指令 / Copy the installation or upgrade prompt](../docs/AGENT-INSTALL.md).

## 构建与验证 / Build and validate

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
node tests/test_ui.cjs
python packaging/build.py --version 2.0.6
```

在目标系统构建原生包；Windows EXE 还需 Inno Setup。GitHub Actions 构建和上传 CI 资产，不自动发布正式版。2.0.5-rc.1 已通过 Windows、Mac Apple Silicon / Intel 的原生测试和更新测试，Chrome / Edge 的 Mac 原生读取合成用例均通过。真实 GPT 登录环境仍需用户验收。参见[候选版构建记录](https://github.com/rizetngan/rdc-tools/actions/runs/53276252979)。

Build on the target OS; Windows Setup also needs Inno Setup. The build workflow uploads CI artifacts and does not publish releases. Native and update tests passed on all three platforms; Windows RC3 had real-device user acceptance and the revised update check was verified on an Apple Silicon Mac. Full physical Mac installation acceptance of the final package remains unverified.
