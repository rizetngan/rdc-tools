# RDC Tools 2.0.6

## 更新内容

- Windows x64、macOS Apple Silicon 和 Intel 安装包均内置官方 Node.js 22.24.0 LTS 与 npm，不再要求用户自行寻找和安装运行环境。
- 自动检测已有的安全、兼容、原生架构 Node.js/npm（22.24+ 或 24.24+ LTS）。符合要求直接复用，不重复解压；缺失、版本过旧或组件不完整时启用应用私有的内置版本，不修改全局 PATH 或覆盖系统安装。
- 修复 Mac 本机启动失败：首次自动准备固定官方客户端时重新验证 npm 版本信息；遇到 ETARGET（过期缓存未包含目标版本）时使用独立缓存有限重试，不清空用户全局缓存。正确的现存客户端直接复用。
- 内置运行环境存放在独立的应用数据目录，应用更新不替换正在运行的远控程序；保留已有账号、授权、设备及多 GPT 关系。
- 延续 2.0.5 的 Mac Chrome/Edge 原生 GPT 关联读取，以及本机连接、设备与额度、窗口、自启动和应用内更新功能。

## 安装与升级

旧版可直接点击软件右上角「检查更新」。Windows x64 提供 EXE / ZIP，Mac Apple Silicon / Intel 提供 DMG / ZIP 与项目双架构签名更新包。若已经通过终端运行独立 RDC 客户端，工具不会接管或停止它；需要改用 RDC Tools 管理时，由用户确认停止独立客户端后再启动本机远控。

[正式版构建与验收](https://github.com/rizetngan/rdc-tools/actions/runs/53282104991) 九项作业全部通过，包括每平台 206 项 Python 单测运行（6 个环境相关跳过）、真实浏览器合成测试、原生更新回归以及内置与已有 Node 两种运行路径的真实合成进程测试。真实 Apple Silicon Mac 的 Finder 类环境已验证可识别现有 Node 24.24.0/npm，真实账号的新版启动验收仍待用户完成。[发布资产审计](https://github.com/rizetngan/rdc-tools/actions/runs/53282327359) 验证哈希、原始 Node 官方包及更新清单。

## English

- Official Node.js 22.24.0 LTS and npm bundled on Windows x64 and both Mac architectures; no manual system dependency installation.
- Reuse a verified native-architecture, patched Node/npm installation (22.24+ or 24.24+ LTS), otherwise prepare the app-private runtime automatically. Do not modify system PATH or overwrite existing installations.
- Fix cold-start ETARGET caused by stale npm metadata: revalidate the pinned official client and retry once using an isolated cache; reuse a valid existing matching client.
- Preserve running independent remote agents, application data, account relationships, and signed macOS update support.
- All nine formal CI jobs passed, including actual bundled and existing runtime synthetic process launches and update integration. Physical Mac with a real signed-in account still requires user acceptance.
