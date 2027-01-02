<p align="center"><img src="web/assets/rdc-icon.png" width="84" alt="RDC Tools" /></p>
<h1 align="center">RDC Tools</h1>
<p align="center">See RDC account quotas, GPT connections and remote devices in one desktop app, and manage your local remote connection.</p>
<p align="center"><a href="README.md">简体中文</a> · <a href="https://github.com/rizetngan/rdc-tools/releases/latest">Latest release</a> · <a href="docs/USAGE.en.md">User guide</a> · <a href="docs/AGENT-INSTALL.md">Agent installation</a></p>

## Download and install

Current stable release: **2.0.6**. Windows x64 and macOS (Apple Silicon / Intel).
The 2.0.6 native packages include Node.js 22.24 LTS and npm. A verified compatible, patched system Node/npm is reused; otherwise the private bundled runtime is prepared automatically. No separate installation or system PATH changes are needed. The first managed launch automatically prepares the matching official client; later launches reuse it.

| Platform | Recommended | Portable |
|---|---|---|
| Windows x64 | [EXE](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-windows-x64-setup.exe) | [ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-windows-x64.zip) |
| macOS Apple Silicon | [DMG](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-arm64.dmg) | [APP ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-arm64.zip) |
| macOS Intel | [DMG](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-x64.dmg) | [APP ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-Tools-2.0.6-macos-x64.zip) |

Run the Windows installer or extract the portable ZIP. On Mac, move the app to Applications. See [installation and upgrade](packaging/INSTALL.md) for prerequisites and checksums. Mac community builds are ad-hoc signed, not Apple-notarized.

## Three things you manage

- **GPT account:** determines which RDC accounts are connected to your ChatGPT account.
- **RDC account:** has its own quota and device inventory; one RDC account may be linked to several GPT accounts.
- **Device:** a real computer available for remote access. The local machine uses one RDC account at a time; other devices may use different accounts.

Reading GPT relationships, authorizing quota/device reads and switching the local remote connection are separate operations. Importing account information does not grant quota access or change GPT connections.

## First-time setup

### 1. Console: identify your account and connection progress

Check the local remote connection and select the GPT account under Connection Progress. Completed steps are marked automatically and need not be repeated.

![Console: local connection, quota, selected GPT and progress](docs/images/2.0.4/01-console.png)

| Your situation | Next action |
|---|---|
| GPT already connected to RDC | Read GPT account and RDC relationships |
| GPT signed in, RDC not connected | Sign in to RDC in the same browser, connect RDC in GPT, then read the relationships |
| GPT not signed in yet | Sign in to the intended GPT, connect RDC, then read relationships |
| Import and authorization already complete | Review quotas or manage the local connection |

Select a browser already signed in to the intended GPT and confirm the automatically detected identity, workspace and RDC list. No manual GPT email entry is needed. [See the detected identity review](docs/images/2.0.4/09-gpt-read.png). Native reading is available for supported Windows Chrome/Edge and EgoLite environments and macOS Chrome/Edge. On Mac, allow Accessibility permission when first prompted, then retry in the app. [Mac native reading guide](docs/MAC-NATIVE-READ.md). Follow the app's guidance for the [optional browser helper](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.6/RDC-GPT-Importer-0.3.1.zip) when needed.

### 2. Accounts & quota: authorize and review

Choose Authorize RDC quota and device information, then confirm the correct RDC identity in the browser. Use Batch authorization when multiple imported accounts need authorization. Once granted, refresh their official quota, reset time and device data without signing in again.

![Account list: quota, associated devices and GPT, local status](docs/images/2.0.4/02-accounts.png)

### 3. Batch authorization when needed

Accounts & quota → Batch authorization lists imported RDC emails requiring attention. Enter passwords only in the corresponding rows you intend to authorize; leave other rows blank, or use the manual one-by-one fallback. Passwords are used only for the explicitly initiated authorization and are not saved as account records. If personal verification is required, follow the app's prompt.

![Batch authorization: detected emails and individual password inputs](docs/images/2.0.4/03-batch-authorization.png)

### 4. Choose the local remote account

Choose the intended RDC account in Accounts & quota and use Switch to this computer, or Switch local RDC account on Console. Follow the prompt to authorize this device, start remote access and verify readiness. [See the local account switch dialog](docs/images/2.0.4/10-switch-local.png).

- In use / Not connected are local states. Switch to this computer is an action.
- If the intended GPT already has this RDC connection, make sure the correct connection is selected in GPT.
- Otherwise connect RDC in GPT first. Switching the local computer does not change GPT's connection automatically.

Independent official RDC clients remain under your control.

## Manage multiple GPT accounts, RDC accounts and devices

### Two account perspectives

- **By RDC account:** remaining quota, linked GPT accounts, devices and local status. List/card layouts, selectors, search and sorting.
- **By GPT account:** choose a GPT account to review recently read RDC relationships and historical records. Changing the view does not change the local remote account.

![GPT account perspective](docs/images/2.0.4/04-gpt-relationships.png)

### Device center

Filter by RDC account, GPT, local/other device and online state. Select a device to review the associated accounts and available connections. Sync GPT relationships for each relevant GPT account; refresh devices for authorized RDC accounts. Historical and unknown status records are retained, and different device IDs are not automatically merged just because their names match.

![Device center: device list, account filters and connection details](docs/images/2.0.4/05-device-center.png)

## Settings, updates and help

- Settings covers proxy, start at login, background remote access and display theme. Windows can optionally wait for V2rayN network readiness before automatic remote startup.
- GitHub update discovery runs on launch and periodically. Check for updates is always available at the top. Standard writable installations support confirmed in-app upgrades; use the matching release package if an older version cannot check for updates.
- On macOS, reopen the window through the Dock or menu bar. Hiding and explicitly quitting the app are different actions.
- Open Help to find the next step for your setup.

![Settings: startup, theme and update entry](docs/images/2.0.4/06-settings.png)

[Help screenshot](docs/images/2.0.4/07-help.png) · [Dark mode & account cards](docs/images/2.0.4/08-accounts-dark.png) · [Full user guide and FAQs](docs/USAGE.en.md)

> Screenshots show the actual 2.0.4 front end with isolated synthetic accounts, devices and quotas. They contain no personal account data or real credentials. RDC controls account quotas. The app does not automatically rotate accounts or provide extra quota. English documentation describes the Chinese UI shown in the screenshots.

## Development and further reading

- [Installation, upgrades, data preservation and troubleshooting](packaging/INSTALL.md)
- [Installation / upgrade prompt for your Agent](docs/AGENT-INSTALL.md)
- [Optional browser helper](browser-import/README.md)
- [Validation record](docs/VALIDATION.md) · [2.0.5-rc.1 three-platform CI](https://github.com/rizetngan/rdc-tools/actions/runs/53276252979)

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
node tests/test_ui.cjs
python rdc_gui.pyw
```

For isolated UI preview, run `python rdc_gui.pyw --qa-preview --page Accounts --theme light`.

References: [Desktop Commander connection guide](https://desktopcommander.app/help/devices/connect-computer) · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [Antigravity Tools](https://github.com/lbjlaq/Antigravity-Manager) (desktop layout and quota display inspiration).
