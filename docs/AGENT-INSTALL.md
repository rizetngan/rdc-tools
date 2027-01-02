# Agent 安装与升级 / Agent installation and upgrade

[版本下载 / Latest stable release](https://github.com/rizetngan/rdc-tools/releases/latest) · [安装说明 / Installation guide](../packaging/INSTALL.md)

当前正式版 / Current stable: [2.0.6](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.6).

## 新安装 / Install

复制给 Agent：

> 请从 https://github.com/rizetngan/rdc-tools/releases/latest 获取 RDC Tools 当前正式版，识别我的系统与 CPU 架构。Windows 选择 x64 EXE，macOS 选择对应 Apple Silicon arm64 或 Intel x64 DMG。下载同名 SHA-256 文件并验证安装包。说明拟安装版本，执行我批准的安装后打开 RDC Tools，核实实际版本。正式安装包已内置 Node.js/npm，兼容的现有版本自动复用，不需要另装。Windows 若缺少 WebView2，说明对应官方安装入口。不要启动远控、上传账号数据或关闭系统安全保护；需要我操作系统权限或确认时明确说明。

English prompt:

> Find the latest stable RDC Tools at https://github.com/rizetngan/rdc-tools/releases/latest. Identify my OS and CPU architecture, choose the correct EXE or DMG, download its matching SHA-256 and verify it. State the intended version; after my approval install, open the app and verify its actual version. Node.js/npm are bundled and compatible existing installations are automatically reused; do not require separate Node installation. Identify WebView2 prerequisites on Windows. Do not start remote access, upload account data or disable OS security protections. Explain any action requiring my confirmation.

## 升级已有版本 / Upgrade

复制给 Agent：

> 请检查 RDC Tools 现有版本和安装方式，与 GitHub 最新正式版比较。优先使用应用「检查更新 → 立即更新」的已校验更新流程；如果旧版检测超时、便携或不可写安装，以及旧版 macOS 需要手动升级，则下载对应架构的正式安装包及 SHA-256，核验后按我确认的方式覆盖升级。保持原用户数据目录、账号、设备及额度授权不变；留存回退包，不停止独立官方 RDC 客户端或中断当前远控任务。重新打开后验证版本、窗口恢复和当前远控连接状态。

English prompt:

> Check my installed RDC Tools version and installation type against the latest stable GitHub release. Prefer the built-in verified Check for updates → Update flow. If unavailable, download the matching release package and checksum, verify them and perform the approved upgrade. Preserve the separate user data directory, accounts, devices and quota grants, retain rollback material, and do not interrupt independent official RDC clients or active remote tasks. Reopen and verify the version, window recovery and current local connection.

## 校验命令 / Checksum commands

- Windows: `Get-FileHash <downloaded-file> -Algorithm SHA256`
- macOS: `shasum -a 256 <downloaded-file>`

对照 Release 中对应的 `.sha256` 文件。Mac 社区包有 ad-hoc 签名，未经 Apple 公证；按[安装说明](../packaging/INSTALL.md)处理系统提示，不关闭系统保护。

Compare with the matching release checksum. Mac community builds are ad-hoc signed, not Apple-notarized; follow the [installation guide](../packaging/INSTALL.md) for system prompts.

安装完成后按[使用指南](USAGE.md)接入 GPT、授权 RDC 信息并管理本机远控。

After installing, follow the [user guide](USAGE.en.md) to read GPT relationships, authorize RDC information, and manage local remote access.
