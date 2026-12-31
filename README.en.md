# RDC Tools

A lightweight Desktop Commander Remote manager for your own authorized connections, device status and official quota.

**Windows · macOS · Python + system WebView · official MCP OAuth**

[简体中文](README.md) · [Install & upgrade](packaging/INSTALL.md) · [Validation](docs/VALIDATION.md)

> **2.0.0 RC8 candidate (Windows x64 and Intel Mac).** Native builds, rendered UI and isolated Chromium native messaging roundtrip passed. Apple Silicon build pending; RC7 remains available. A one-time browser helper 0.2.0 setup is required; real authenticated ChatGPT-page capture and window return still need user acceptance.

## Interface preview

RC6 rendered UI with anonymized demo data, not real account quotas.

![Quick-start guide](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-07-Guide-light-1180.png)

[Overview](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-01-Overview-light-1180.png) · [Accounts](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-02-Accounts-light-1180.png) · [Diagnostics](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-03-Diagnostics-light-1180.png) · [Settings](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.6/RDC-RC6-04-Settings-light-1180.png)

## Features

- Register an account email separately from device authorization. Account rows show independently verified quota, local check time and reset countdown. Refresh all accounts serially without browser prompts; low-quota status is a reminder, not account rotation.
- Record a manually verified GPT connection and copy a read-only verification prompt. The application does not access GPT cookies or change ChatGPT OAuth connections.
- Explicit account selection uses existing guarded device switching; success confirms local readiness, not the AI client's chosen account.
- Return to the existing app window after explicit successful authorization where the OS permits it; passive refresh never steals focus.

- Four task-focused tabs: Overview, Accounts & Devices, Diagnostics, Settings. Independent account quota, per-account refresh, authorization status and expandable device relationships with copyable IDs.
- Own-process control only: external official CLI instances and legacy watchdogs are not stopped or taken over.
- Serialized identity switching, fresh local readiness checks, and rollback on failure.
- Persistent manual stop; optional keepalive only after explicit start.
- Account-scoped official MCP OAuth, Windows current-user DPAPI encrypted records or macOS Keychain, refresh synchronization and persistent, dated stale-cache fallback and serialized 10-minute background refresh.
- Actual official device status where the authorized account and exact device ID match.
- Unified HTTP(S) proxy, responsive light/dark layout, log follow controls and a separate diagnostics page, system/light/dark themes and a Releases shortcut.

## Install

GitHub Releases will provide Windows x64 Setup EXE or portable ZIP, and matching Apple Silicon / Intel macOS DMG or App ZIP. Verify SHA-256; unsigned/unnotarized packages remain candidates. Installation does not run remote agents, terminate sessions or overwrite user data.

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
