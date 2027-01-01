## RDC Tools 2.0.0

Windows x64 正式发布；macOS arm64 / x64 为临时签名社区构建。

- 三页布局：控制台、账号与额度（RDC/GPT 双视角）、设备中心，支持列表/卡片及深浅色。
- 统一的准备步骤、清晰的 GPT 身份与设备关联；从 GPT 导入 RDC 信息与官方额度授权明确区分。
- 设备聚合、账号/设备记录清理与恢复，保留真实连接标识和现有授权。
- 开机自启可选择最小化或显示窗口。程序启动与运行时检查更新。
- Windows 标准安装版支持点击确认后自动下载、校验、备份、替换、重启和失败回退。便携版与 Mac 使用下载更新。
- 官方额度与设备查询依赖显式授权。不读取密码、Cookie 或隐藏会话，不自动轮换账号，不停止独立官方客户端。

### Downloads / 下载
Choose the Windows setup EXE (recommended) or portable ZIP; for macOS choose Apple Silicon (arm64) or Intel (x64) DMG/ZIP. Each package has a matching SHA-256. Browser helper 0.3.0 is included and available separately. See [installation instructions](https://github.com/rizetngan/rdc-tools/blob/a8cce96e80ca9b764cc87430c6c93c1219712900/packaging/INSTALL.md) and [agent installation](https://github.com/rizetngan/rdc-tools/blob/a8cce96e80ca9b764cc87430c6c93c1219712900/docs/AGENT-INSTALL.md).

### Verification / 验收
Native Windows and both macOS architectures, browser UI/fixture tests, actual disposable Windows update-worker replacement, restart and data-preservation check passed in [run 53088449651](https://github.com/rizetngan/rdc-tools/actions/runs/53088449651). RC17 equivalent functionality also passed real Windows installation and record-preservation testing. The release uses the identical verified 2.0.0 artifacts, not repackaged candidates. Real discovery/download from GitHub to a newer release and physical Mac user acceptance remain untested.

Mac packages are **ad-hoc signed, not Developer ID signed or notarized**. The DMG and ZIP signatures and packaged app smoke are verified on native runners. A freshly downloaded copy may be blocked by macOS Gatekeeper; read [Apple's guidance](https://support.apple.com/en-us/102445) and the installation guide. Do not disable security protections. Mac unattended update remains disabled.

All screenshots use synthetic demo data. No user credentials, device records, log files or session data are included.
