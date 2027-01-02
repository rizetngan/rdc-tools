# RDC Tools 2.0.3

## 更新内容

- 统一控制台、账号及设备中心的本机连接状态；过期设备快照不再覆盖更新的本机就绪信号，同名设备继续按账号和设备 ID 独立识别。
- 默认固定官方 Desktop Commander 0.3.9，优先复用已核验的本地组件；首次无缓存安装仍需下载。启动期间防止重复重启，保留运行日志，自动恢复退避且不因为过期额度缓存停止仍在运行的客户端。
- Windows 新增可选的「开机启动前等待 V2rayN 网络就绪」：TUN 已启用、127.0.0.1:10808 可连接、RDC 服务探测 HTTP 200 后才自动启动；失败退避，默认关闭，手动启动不受影响。
- 保留启动时与定期检查 GitHub 更新、设置页「检查更新」、Windows 安装版及 macOS 签名更新与回退。Mac 正常可写安装的 2.0.2 可使用应用内更新。
- 提供 Windows EXE / ZIP、macOS Apple Silicon / Intel DMG / ZIP、SHA-256 校验文件、macOS 项目签名更新包及可选浏览器助手。

## 验收

[跨平台构建与自动化验证](https://github.com/rizetngan/rdc-tools/actions/runs/53240822728) 五项通过，含 Windows/macOS 原生更新及浏览器、界面回归。Windows 2.0.3 候选版已在真实电脑覆盖与开机重启验收，复用缓存时从代理启动到连接就绪约 11 秒；这是一次实测而非性能保证。全新无缓存下载与真实物理 Mac 首次安装仍未实机验证；Mac 社区构建采用 ad-hoc 签名，并非 Apple Developer ID 公证包。演示截图仅使用合成测试数据。

发布资产只包含程序、公开更新签名与合成演示资源，不包含个人账号、设备、凭据、运行日志或浏览器会话。

## English

- Unified local connection state and stale-cache conflict handling; exact account/device identity preserved.
- Pinned default official client 0.3.9, local component reuse, controlled startup/recovery, retained diagnostics.
- Optional Windows V2rayN readiness gate before automatic launch, with bounded retry backoff.
- Windows x64 and macOS arm64/x64 install archives, checksums and signed macOS update payloads; all five CI jobs passed. Physical Windows reboot verified; physical Mac installation of this version is not yet verified.
