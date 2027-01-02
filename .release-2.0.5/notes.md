# RDC Tools 2.0.5

## 更新内容

- 新增 macOS 原生读取 GPT 账号及 RDC 关联：支持 Chrome / Edge（Apple Silicon 与 Intel），无需安装浏览器助手。首次使用按系统提示授予 RDC Tools「辅助功能」权限，返回软件重新读取。
- 自动识别当前已登录的 GPT 身份、工作区及 RDC 关联，并回到账号页复核身份，避免切换账号或页面时误关联。无法确认完整列表时只允许保留已核对的身份；不把未知关系认定为零关联。
- 保留 Windows 原生读取、可选浏览器助手、额度查询、设备同步、多 GPT 关联、批量授权以及 2.0.4 的窗口、启动与更新功能。
- Mac 应用内更新沿用现有项目 Ed25519 信任公钥，两种架构均提供签名更新包及校验清单。

## 安装与升级

旧版 2.0.4 可从软件右上角「检查更新」或设置中检查并升级。Windows x64 提供 EXE / ZIP，macOS Apple Silicon / Intel 提供 DMG / ZIP 和项目签名的应用内更新包。Mac 社区版使用 ad-hoc 签名，并非 Apple Developer ID 公证包。

[正式版构建与自动化验收](https://github.com/rizetngan/rdc-tools/actions/runs/53278742599) 的九项作业均通过，包括四个 macOS Chrome/Edge 真浏览器合成测试、两种 Mac 窗口生命周期和签名更新、Windows 安装更新和界面回归。Mac 原生读取尚待真实用户 GPT 账号环境验收。[Mac 原生读取说明](https://github.com/rizetngan/rdc-tools/blob/e61ad11a1400eb294597238339c7e0d0e5bab9d3/docs/MAC-NATIVE-READ.md)。

发布资产来自隔离的 CI 构建；[资产审计](https://github.com/rizetngan/rdc-tools/actions/runs/53278914590) 已验证文件清单、压缩包路径、哈希和两份更新清单。

## English

- Native GPT identity and RDC relationship reading for Chrome and Edge on Apple Silicon and Intel Macs. Grant Accessibility permission when prompted; no browser extension is required for this route.
- Verify the visible selected account, workspace and relationships, then recheck identity before saving. Incomplete results are not treated as empty relationships.
- Preserve existing Windows native reading, account and device features, and the Mac window and update behavior from 2.0.4.
- Both Mac architectures include signed in-app update payloads using the existing project trust key. All nine formal build jobs passed; real signed-in GPT accounts on physical Macs still require user acceptance.
