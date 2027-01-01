# RDC Tools 2.0.2

## 更新内容
- 设备中心支持一个物理设备关联多个 RDC 和 GPT，新增 GPT 关联同步入口、交叉筛选及目标 GPT 选择。各 GPT 关联是独立的可见页面读取记录，不会互相覆盖。
- 简化首次授权入口，移除批量首次授权面板；保留单账号授权及已授权额度、设备批量刷新。
- 优化授权成功后的反馈及安全保存，额度核验后即时反馈，设备信息后续同步。
- Windows 应用内更新继续保留；新增 macOS 项目级 Ed25519 更新签名、验证、替换和回退。首次从 2.0.1 升级 macOS 仍需手动安装 DMG/ZIP；之后可使用应用内更新。
- Windows EXE / ZIP、macOS Apple Silicon / Intel DMG / ZIP 与对应 SHA-256；Mac 社区版为 ad-hoc 签名，不是 Apple Developer ID 公证包。

## 验收
[跨平台构建与自动化测试](https://github.com/rizetngan/rdc-tools/actions/runs/53146010854) 5 项通过，包含 Windows/macOS 原生更新回归、独立浏览器 fixture。Windows 候选版在实际电脑覆盖验证，已有关系信息保留。物理 Mac 首开及 Keychain 迁移仍未实机确认。

发布包仅包含程序、资源、公开更新签名和合成演示截图。不会包含个人账号记录、设备信息、凭据、日志或浏览器会话。

## English
- Multi-GPT device relationships, independent user-initiated relationship refresh, exact account filtering and explicit GPT selection.
- Simplified first-time authorization; retained refresh of already-authorized account quotas and device inventories.
- Faster verified authorization feedback and signed macOS application updates with rollback.
- Windows x64 and macOS arm64/x64 packages; native CI passed. macOS community packages are ad-hoc signed and not notarized. The first upgrade from 2.0.1 on Mac is manual.
