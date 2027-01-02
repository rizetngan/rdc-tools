# RDC GPT 浏览器助手 / Browser helper 0.3.1

[返回 RDC Tools](../README.md) · [使用指南](../docs/USAGE.md) · [下载浏览器助手](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.4/RDC-GPT-Importer-0.3.1.zip)

## 什么时候需要使用？

RDC Tools 在「读取 GPT 账号与 RDC 关联」中优先使用支持的原生读取方式。Windows Chrome / Edge 以及支持的已安装 EgoLite SDK 环境通常不需要安装助手。普通 macOS Chrome / Edge，或原生读取失败时，使用这个备用入口。

The app prefers supported native reading. Windows Chrome/Edge and an available supported EgoLite SDK normally need no helper. Ordinary macOS Chrome/Edge or failed native reads can use this optional companion.

## 第一次配置与使用

1. 在 RDC Tools 点击「读取 GPT 账号与 RDC 关联」，选择已经登录目标 GPT 的浏览器。
2. 若界面提示需要助手，展开「备用方式：浏览器助手」，点击「打开配套助手文件夹」。
3. 在所选 Chrome / Edge 的扩展管理页面加载该已解压的扩展（开启开发者模式后选择文件夹）。缺少文件时，可从上面的 Release 下载助手 ZIP 后解压。
4. 回到 RDC Tools，点击「使用浏览器助手读取」。按浏览器提示读取当前 GPT 身份及可见 RDC 关联。
5. 在工具内核对 GPT 邮箱、工作区与 RDC 列表，然后「确认导入」。以后使用同一浏览器配置时无需重复安装；更换浏览器或配置后按提示设置。

若登录身份或关联页未读取成功，先核对浏览器实际 GPT 身份，再重新从工具打开读取入口。若已安装旧助手，扩展管理页重新加载更新后的 0.3.1。

## First-time setup

1. In RDC Tools choose Read GPT account and RDC relationships, then select the browser signed in to your intended GPT.
2. If the app indicates a helper is needed, expand the optional browser-helper instructions and open the bundled helper folder.
3. In that Chrome/Edge browser's extension manager, load the unpacked extension after turning on developer mode. If the helper folder is unavailable, download and extract the release ZIP above.
4. Return to the app and choose Use browser helper to read. Follow the visible-page prompts.
5. Review the detected GPT identity, workspace and RDC accounts, then confirm the import. Reuse the configured browser profile next time; reload the extension when updating the helper.

## 它读取的内容 / What it reads

助手读取用户明确发起的可见 GPT 账号及 RDC 关联页面，核对登录身份，不要求手填邮箱，不读取浏览器密码、Cookie 或隐藏会话。缺失或含糊的身份不会自动猜测。它保存的是最近读取的关联快照，不是持续登录 GPT 或自动改变绑定。RDC 额度及设备查询仍需要独立授权。

The helper captures an explicit visible-page snapshot of the GPT identity and RDC relationships. It does not read passwords, cookies or hidden sessions, or infer an ambiguous identity. Importing relationships is not continuous GPT authentication, a change to GPT connections, or RDC quota/device authorization.
