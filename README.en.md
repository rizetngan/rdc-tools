# RDC Tools

A lightweight Desktop Commander Remote manager for your own authorized connections, device status and official quota.

**Windows · macOS · Python + system WebView · official MCP OAuth**

[简体中文](README.md) · [Install & upgrade](packaging/INSTALL.md) · [Validation](docs/VALIDATION.md)

> **2.0.0 RC5 candidate source.** RC4 reached verified official account identity during a live Windows OAuth grant, but saving the credential failed. RC5 uses Windows current-user DPAPI encrypted records; macOS still uses Keychain. Real grant reuse and physical Mac checks remain pending. The links below remain RC4 until RC5 is built.

## Interface preview

RC4 rendered UI with anonymized demo data, not real account quotas.

![Quick-start guide](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.4/RDC-RC4-07-Guide-light-1180.png)

[Overview](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.4/RDC-RC4-01-Overview-light-1180.png) · [Accounts](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.4/RDC-RC4-02-Accounts-light-1180.png) · [Diagnostics](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.4/RDC-RC4-03-Diagnostics-light-1180.png) · [Settings](https://github.com/rizetngan/rdc-tools/releases/download/v2.0.0-rc.4/RDC-RC4-04-Settings-light-1180.png)

## Features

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
