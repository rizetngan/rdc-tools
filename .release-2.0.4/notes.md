# RDC Tools 2.0.4

## 更新内容

- 批量授权默认读取已导入、尚未授权或尚未首次读取额度的 RDC 账号。邮箱自动带入，每行单独填写隐藏密码；留空跳过，已确认授权的账号不重复列出。保留粘贴其他账号和手动逐个授权方式。
- 继续沿用现有官方授权链路及账号核对，保留授权后额度和设备同步；密码仅用于用户主动发起的当次处理，不写入日志或持久化记录。验证码、二次验证等需要用户介入的情况暂停处理。
- 修复 macOS 红色关闭键后窗口无法恢复的问题，支持正常最小化、Dock／菜单栏唤回、重复打开及明确退出；后台远控与窗口保持独立。
- 检查更新与账号刷新分离，提供始终可见的检查入口；缩小稳定版查询请求，加入整体超时、重试、TLS 信任和代理处理，错误时仍可打开正式发布页。
- 保留 2.0.3 的本机连接状态修复、默认官方组件 0.3.9、本地缓存复用、Windows 可选 V2rayN 就绪等待，以及已有多 GPT 关联和设备信息功能。

## 安装与验收

Windows x64 提供 EXE／ZIP，macOS Apple Silicon／Intel 提供 DMG／ZIP 及项目签名的应用替换更新包。校验下载文件与对应 SHA-256。现有正常可写安装可使用应用内更新；如果旧版检查更新卡住，可直接下载适配架构的安装包升级。macOS 社区版采用 ad-hoc 签名，并非 Apple Developer ID 公证包。

[三平台构建及自动化验收](https://github.com/rizetngan/rdc-tools/actions/runs/53248145871) 包括原生窗口、安装更新、签名更新、浏览器与界面回归。Windows RC3 用户实机体验通过；最终源码的新版检测在真实 Apple Silicon Mac 上成功识别官方发布及对应签名更新资产。最终正式版安装包按三平台构建和原生测试验证，尚未完成物理 Mac 上正式包的完整安装体验。

发布资产由已审计源码和合成测试环境构建，不含个人账号、设备、凭据、用户运行日志或浏览器会话。

## English

- Prefill pending RDC account emails and enter passwords in separate masked fields. Skip empty rows; retain paste and manually assisted workflows.
- Preserve verified account identity, quota and device synchronization, and per-operation credential handling.
- Restore native macOS minimize, Dock and menu-bar reopening, single-instance activation and explicit quit behavior.
- Independent startup update discovery, persistent check entry, small latest-release requests, bounded deadlines, retry, secure trust and proxy-aware downloads, and a release-page fallback.
- Windows x64 EXE/ZIP, macOS Apple Silicon/Intel DMG/ZIP, SHA-256 checksums and project-signed macOS update bundles.
