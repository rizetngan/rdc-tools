<img src="web/assets/rdc-icon.png" width="72" height="72" alt="RDC Tools logo" />

# RDC Tools

A lightweight Desktop Commander Remote manager for your own authorized connections, device status and official quota.

**Windows · macOS · Python + system WebView · official MCP OAuth**

[简体中文](README.md) · [Install & upgrade](packaging/INSTALL.md) · [Validation](docs/VALIDATION.md)

> **2.0.0 RC10 candidate.** Native Windows x64, Intel Mac and Apple Silicon builds and isolated Chromium workflow regression passed. Direct RDC detail navigation, list-discovery fallback, guided helper setup and confirmed page import. Real authenticated GPT accounts/workspaces and Mac acceptance remain outstanding.

## Interface preview

RC10 rendered UI, using anonymous demo data.

![Control console](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-RC10-01-Overview-light-1180.png)

[Device center](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-RC10-11-Devices-dark-1180.png) · [Accounts and quota](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-RC10-02-Accounts-light-1180.png) · [Connection relationships](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-RC10-12-Relations-light-1180.png)

[Import start](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-RC10-14-GPT-import-start-light.png) · [Return preview](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-RC10-15-GPT-import-return-light.png)

## Features

- Register an account email separately from device authorization. Account rows show independently verified quota, local check time and reset countdown. Refresh all accounts serially without browser prompts; low-quota status is a reminder, not account rotation.
- Record a manually verified GPT connection and copy a read-only verification prompt. The application does not access GPT cookies or change ChatGPT OAuth connections.
- Explicit account selection uses existing guarded device switching; success confirms local readiness, not the AI client's chosen account.
- Return to the existing app window after explicit successful authorization where the OS permits it; passive refresh never steals focus.

- Four main pages: Console, Device Center, Accounts & Quota, Connection Relationships; diagnostics and settings at the top right. Independent account quota, per-account refresh, authorization status and expandable device relationships with copyable IDs.
- Own-process control only: external official CLI instances and legacy watchdogs are not stopped or taken over.
- Serialized identity switching, fresh local readiness checks, and rollback on failure.
- Persistent manual stop; optional keepalive only after explicit start.
- Account-scoped official MCP OAuth, Windows current-user DPAPI encrypted records or macOS Keychain, refresh synchronization and persistent, dated stale-cache fallback and serialized 10-minute background refresh.
- Actual official device status where the authorized account and exact device ID match.
- Unified HTTP(S) proxy, responsive light/dark layout, log follow controls and a separate diagnostics page, system/light/dark themes and a Releases shortcut.

## Install

[RC10 candidate downloads](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.0-rc.10) provide Windows x64 Setup EXE or portable ZIP, and Apple Silicon / Intel macOS DMG or App ZIP. Verify SHA-256; unsigned/unnotarized packages remain candidates. Installation does not run remote agents, terminate sessions or overwrite user data.

The official CLI requires Node.js 22.12+; an explicit proxy requires [Node.js 22.21+ or 24.5+](https://nodejs.org/download/release/v22.21.0/docs/api/cli.html#--use-env-proxy). See [installation instructions](packaging/INSTALL.md).

## Workflow

1. Check the current connection. An externally managed official CLI is read-only.
2. Add authorization, check the device code and intended account on the official browser page.
3. Select and activate an authorized connection once no independent client/legacy watchdog conflicts.
4. Authorize the selected account once through the official browser, matching the current account. The app uses only its own OAuth grant; refresh depends on the service's authorization lifetime.
5. Use Diagnostics for logs, and Settings for proxy, optional keepalive and theme.

App files and private data are separate. For an explicit legacy-data directory, back up first and set `RDC_TOOLS_DATA_DIR`; never run two managers against the same directory or upload the private files.

## Developer quickstart

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -v
python rdc_gui.pyw
```

`python rdc_gui.pyw --qa-preview --page Accounts --theme light` opens an isolated mock native preview. An optional account email enables a real official OAuth quota test only; the preview never reads device credentials or runs device operations.

[Desktop Commander Remote](https://desktopcommander.app/help/devices/connect-computer) · [Custom MCP clients](https://desktopcommander.app/help/getting-started/connect-to-muse) · [MCP SDK](https://github.com/modelcontextprotocol/python-sdk)

### Quick-start guide

Open the guide at the top right for account authorization, device binding, remote connection, quota, startup and keepalive, proxy, and updates. Each row shows the verified status and navigates to existing controls without changing settings. Optional settings and external clients are not treated as failures.


## RC7 candidate: import GPT connection metadata
The optional Chromium extension reads the visible RDC account list on the user-opened ChatGPT plugin settings page only after an explicit user click. Review/copy and paste into RDC Tools, preview local matches, and confirm. No credentials, account switching, or device authorizations are imported. See [importer setup](browser-import/README.md).


[RC7 candidate downloads](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.0-rc.7) · [Browser importer](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.7/RDC-GPT-Importer-0.1.0.zip) · [RC6 candidate](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.0-rc.6)


## RC8 candidate: connect GPT and return metadata
Open the official browser page, explicitly review and send visible RDC account email metadata through a one-use local native messaging bridge. First-time browser helper setup is required; manual import remains available. No GPT credentials or plugin bindings are accessed via OAuth.


[RC8 candidate assets](https://github.com/rizetngan/rdc-tools/releases/tag/v2.0.0-rc.8) · [Optional browser helper 0.2.0](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.8/RDC-GPT-Importer-0.2.0.zip)


## RC9 candidate (under validation): device-first management workspace
Separate local RDC access account, scoped GPT connection records, and physical/device authorization inventory. Four primary pages preserve existing authorization, runtime and quota guards. See [design and behavior](docs/RC9-DEVICE-CENTER.md).

## RC10 GPT navigation & import

[Browser helper 0.3.0](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.10/RDC-GPT-Importer-0.3.0.zip) · [Setup and flow](browser-import/README.md) · [Validation boundaries](docs/RC10-GPT-NAVIGATION.md). Load the bundled helper once, verify your current GPT account/workspace, open the official RDC detail or locate the unique visible RDC link in plugin settings, confirm the visible list and return to the app. Tests use isolated synthetic account fixtures rather than real authenticated accounts.


## Agent 安装 / Agent installation

[安装包与 Agent 安装指令 / Packages and Agent instructions](docs/AGENT-INSTALL.md)
