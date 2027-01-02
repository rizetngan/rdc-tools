# Agent 安装与升级 / Agent installation

从 [GitHub Releases](https://github.com/rizetngan/rdc-tools/releases) 选择公开发布的具体版本。当前公开正式发布为 [2.0.4](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.4)。Mac 包为 ad-hoc 签名的社区构建，未通过 Apple 公证及物理设备验收。候选版本也在 Releases 中列出；不要将 CI 测试包当成正式下载。

| 系统 | 推荐 | 便携方式 |
|---|---|---|
| Windows x64 | `RDC-Tools-<version>-windows-x64-setup.exe` | 同版本 Windows ZIP |
| macOS Apple Silicon | `RDC-Tools-<version>-macos-arm64.dmg` | 同架构 ZIP |
| macOS Intel | `RDC-Tools-<version>-macos-x64.dmg` | 同架构 ZIP |

## 复制给 Agent 的安装指令

> 请从 https://github.com/rizetngan/rdc-tools/releases 检查公开发布的 RDC Tools 版本，识别我的操作系统和 CPU 架构。选择适合的 EXE 或 DMG，以及同名 .sha256 文件，从该版本官方 Releases 资产下载，先核对 SHA-256，再告诉我拟安装版本并执行我明确批准的安装。现有安装请仅关闭 RDC Tools 界面，保留官方 RDC 客户端、账号、设备、配置、额度授权和数据目录。不要读取或上传凭据、不要关闭系统安全保护、不要运行不明脚本。安装后核对实际版本并打开应用。如果缺少系统权限或签名/公证不满足要求，请说明并停止。

## Upgrade verification

Windows: use `Get-FileHash <downloaded-file> -Algorithm SHA256` and compare against its matching release checksum. Then launch the verified setup file. macOS: `shasum -a 256 <downloaded-file>`; open the verified DMG and drag the app into Applications. Do not bypass Gatekeeper. Keep the user data directory unchanged. See [installation and upgrade](../packaging/INSTALL.md) for dependencies and rollback guidance.

The application checks GitHub releases when launched and every six hours while it is running. Stable installations receive stable releases; RC installations can see newer RC and stable releases. Only versions with compatible package and checksum are announced. For a standard Windows installation, the **立即更新** button can download and install the next verified release and restart the panel after your confirmation, without requiring you to run an installer manually. From 2.0.2, normal writable macOS installations also support the Update button, using a project Ed25519 signature with rollback. macOS 2.0.1 requires one last manual install; nonstandard/portable or read-only installations retain the download workflow. The software never silently installs on its own.
