<img src="web/assets/rdc-icon.png" width="72" height="72" alt="RDC Tools logo" />

# RDC Tools

A desktop manager for your authorized RDC accounts, official quotas, GPT connection records and remote devices.

**Windows x64 · macOS Apple Silicon / Intel · official MCP OAuth**

[简体中文](README.md) · [Install & upgrade](packaging/INSTALL.md) · [Agent installation](docs/AGENT-INSTALL.md) · [GitHub Releases](https://github.com/rizetngan/rdc-tools/releases)

## Download 2.0.3

| Platform | Recommended | Portable |
|---|---|---|
| Windows x64 | [Setup EXE](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-Tools-2.0.3-windows-x64-setup.exe) | [ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-Tools-2.0.3-windows-x64.zip) |
| macOS Apple Silicon | [DMG (community build)](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-Tools-2.0.3-macos-arm64.dmg) | [App ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-Tools-2.0.3-macos-arm64.zip) |
| macOS Intel | [DMG (community build)](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-Tools-2.0.3-macos-x64.dmg) | [App ZIP](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-Tools-2.0.3-macos-x64.zip) |

[All assets and SHA-256 checksums](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.3) · [Optional browser helper 0.3.1](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.3/RDC-GPT-Importer-0.3.1.zip)

Windows installation and update workflow passed automated testing; RC3 was installed on a real Windows PC and the user confirmed the GPT identity and relationship read. macOS packages are ad-hoc signed community builds without Apple Developer ID signing, notarization or physical Mac user acceptance. On first launch, macOS may block a downloaded copy. Verify the source and checksum; only if you trust the file, use the operating system's per-app option if available. Do not disable security protections. See [installation guide](packaging/INSTALL.md).

## Interface preview

Actual UI fixture screenshots with anonymous demo data, not real accounts or quotas.

![Console](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-01-Overview-light-1180.png)
![Accounts & quota (dark)](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-02-Accounts-dark-1180.png)

[Device center](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-11-Devices-light-1180.png) · [GPT relationships](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-12-Relations-light-1180.png) · [Settings](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.1/RDC-2.0.1-04-Settings-light-1180.png)

## Features

- **Console**: local connection, remaining quota, selected GPT identity and a readiness checklist.
- **Accounts & quota**: RDC and GPT views, confirmed identity, associated devices, authorized quota and reset times; list/card layouts, filters, refresh and recoverable record deletion.
- **Device center**: account selection, official online/offline and last-seen records. An unavailable device refresh retains the last verified list with a pending-refresh state; distinct original device IDs are preserved.
- Read the GPT identity and visible RDC relationships without typing an email. Native Windows Chrome/Edge and the installed EgoLite SDK need no extension; ordinary macOS Chrome/Edge use the optional companion. Import is not authorization. Use independent official OAuth for quota and device records; protect standalone official clients.
- View many-to-many GPT and RDC relationships. In Device Center, sync an individual logged-in GPT account to update only its observed relationships, and choose the exact GPT when opening a device connection. RDC device inventory does not identify unseen GPT accounts.
- Return to the app after explicit authorization where supported; Windows current-user DPAPI, macOS Keychain. Dated cache fallback, no password/cookie/hidden-session access or automatic account rotation.
- Settings: proxy, themes, startup and keepalive. Choose a minimized login launch or a visible window; manual launches always show the app. Windows optionally waits for V2rayN readiness (singbox_tun, localhost:10808, and HTTP 200 from RDC) before automatic launch; disabled by default. Manual launch is unaffected.
- 2.0.3 unifies local connection status, ignores stale device-cache conflicts, pins the default official client to 0.3.9 and reuses the local component when available.
- Check for GitHub updates on startup and periodically. Standard Windows installations can download, verify, back up, install and restart after confirmation, with rollback on failure. Starting with 2.0.2, a normally installed Mac app can verify the project's free update signature, replace itself and relaunch. The first upgrade from 2.0.1 is manual. Portable or non-writable installs use the download workflow.

## Getting started

1. Select or confirm a GPT account on Console; if needed, connect RDC on the official page.
2. Choose an already signed-in browser and read the GPT identity and RDC relationships, then confirm the selected account/workspace and list. Unverified legacy records remain in the collapsed history area, not among verified GPT accounts.
3. For accounts whose quota is needed, authorize quota and device information via the official browser, checking the intended identity.
4. Use Accounts & quota to review device/GPT associations. Before switching local access, confirm the account and device; local readiness does not establish GPT's selection.
5. Device center shows authorized routes and lets you locate the correct GPT connection. Existing independently managed clients are protected.

## Installation and updates

Windows Setup EXE installs per-user; the portable ZIP opens via `app/RDC Tools.exe`. On Mac pick the correct architecture and drag the app into Applications. Official CLI needs Node.js 22.12+; explicit proxy requires 22.21+ or 24.5+; Windows GUI needs WebView2 Evergreen Runtime. See [installation & upgrade](packaging/INSTALL.md).

[Copy an installation or upgrade prompt for your Agent](docs/AGENT-INSTALL.md). Installed code and private data are separate. Do not run multiple managers against the same directory or upload private files.

## Development and validation

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python rdc_gui.pyw
```

`python rdc_gui.pyw --qa-preview --page Accounts --theme light` runs with isolated anonymous demo data.

[2.0.3 native build and tests](https://github.com/rizetngan/rdc-tools/actions/workflows/build.yml) · [Validation](docs/VALIDATION.md) · [Historical candidates](https://github.com/rizetngan/rdc-tools/releases) · [Browser helper](browser-import/README.md)

[Official Desktop Commander connection](https://desktopcommander.app/help/devices/connect-computer) · [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [Antigravity Tools](https://github.com/lbjlaq/Antigravity-Manager) (desktop information layout inspiration).
