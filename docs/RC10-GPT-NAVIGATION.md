# RC10 GPT 导入路径

- 当前用户实际截图证实：通用插件设置 `https://chatgpt.com/settings/plugins-settings`；RDC 详情 `https://chatgpt.com/settings/plugins-settings/plugin_asdk_app_6a057d268ebc81919918d37eec718425`。后者没有 GPT 账号或设备参数，但官方并未承诺跨账号/工作区路由；可用性取决于账号、工作区、地区、角色和插件安装状态。
- 首选直接打开详情，显式登录后可重新打开。第二路径进入官方插件设置，按唯一可见准确标题的同源链接定位。没有匹配、重复匹配、登录、禁用、未安装或未知页面不猜测、不自动安装，保留手动核验。
- 使用随机导入请求 URL fragment（不是凭证或本机 nonce），只有明确请求对应的页面显示助手；用户明确点击读取才收集范围内邮箱，页面变更确认前必须重新读取。导入回传后再次确认 GPT 工作区和本地登记；不推断账号实际登录身份。
- 首次设置入口与助手随包提供，首次用户自行加载/同意浏览器权限。Chrome/Edge 0.3.0 仍保留工具栏手动入口。助手未连接时显示具体下一步，不把未连接误判为未安装。
- 测试矩阵：当前实际截图验证链接；匿名 fixture 检查直接/列表定位、错误请求、错误插件、未标记页面、跨请求隔离及单次回传。真实不同 GPT 账号/工作区、浏览器登录状态及 Windows/Mac 用户设备仍需验收。不能声称全部设备真实兼容。

官方资料： https://help.openai.com/en/articles/20001494-connecting-and-managing-app-accounts-in-chatgpt； https://developer.chrome.com/docs/extensions/reference/manifest/content-scripts； https://desktopcommander.app/help/troubleshooting/remote-cant-find-computer
