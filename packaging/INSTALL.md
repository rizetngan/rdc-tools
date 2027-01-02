# Installation and upgrade / 安装与升级

## Windows

1. From GitHub Releases, download the matching `RDC-Tools-<version>-windows-x64-setup.exe` and its SHA-256 checksum. Run the installer and open **RDC Tools** from the Start menu. No administrator access is requested.
2. The portable ZIP is an alternative: extract it first, then open `app/RDC Tools.exe` or run `Install.cmd` to create the Start menu entry. If system script-execution policy blocks the latter, use the native installer or portable application; do not change the system policy.
3. On Windows, the GUI requires [Microsoft WebView2 Evergreen Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). If absent, the first launch shows a native prompt directing the user to the official download page and exits; it does not use legacy MSHTML or silently install software.
4. The packaged GUI includes Python and its UI dependencies. The official Desktop Commander CLI requires a supported Node.js version (22.12+; when an explicit proxy is configured, Node.js 22.21+ or 24.5+). Install Node.js from [nodejs.org](https://nodejs.org/) only if missing, then restart the GUI. 2.0.3 selects the validated official client 0.3.9 by default and reuses a matching local component; the first installation without a local component may take longer. Windows users with V2rayN can optionally wait for TUN, localhost:10808 and the official RDC service to be ready before automatic startup.

## macOS

Choose the release matching your processor (Apple Silicon arm64 or Intel x64). Open the DMG and drag **RDC Tools.app** to Applications, or unzip the app bundle and move it there. The same Node.js prerequisite applies. The app detects standard Homebrew / system Node installation paths when launched from Finder. The macOS 2.0.4 community build is ad-hoc signed, not signed with an Apple Developer ID or notarized. Verify the SHA-256 from the official release (use `shasum -a 256` with the downloaded file and compare to the matching checksum). After dragging the app to Applications, try opening it. If macOS blocks the app solely because it cannot verify the developer, and you have verified and trust the specific file, use System Settings → Privacy & Security → Open Anyway if offered. If the system reports malware, a damaged binary, or no allowed opening option, stop and report the exact error. Do not disable Gatekeeper or other OS security checks. See [Apple’s guidance](https://support.apple.com/en-us/102445). A clean physical Mac launch and real Keychain migration have not been verified.

macOS 中文说明：根据芯片下载对应 DMG 或 ZIP，核对 SHA-256 后移到「应用程序」。本包有免费临时签名，但未经 Apple 公证；首次打开可能要求在「系统设置 → 隐私与安全性」中对确认信任的单个应用进行允许（若系统提供该选项）。遇到恶意软件、文件损坏或无法允许的提示应停止并反馈，不关闭系统安全保护。

## Data preservation / 数据保留

The installed application and writable user data are separate. Default data location:

- Windows: `%LOCALAPPDATA%\RDC Tools`
- macOS: `~/Library/Application Support/RDC Tools`

The package contains code and UI assets only. Upgrade/installation does **not** copy, overwrite, import, or publish existing account files, device profiles, credentials, configuration, or browser session data. It does not stop an independent official CLI, register a competing watchdog, launch the GUI automatically, or start a remote agent. Uninstall removes installed software, not these user files.

For an existing directory, back it up locally first. If the new app provides a manual import, select only the previous project data directory and review the requested items. Alternatively, launch the candidate with the explicit `RDC_TOOLS_DATA_DIR` environment variable only if you intend it to use that existing directory; the new GUI may update that directory after you confirm changes or authorize an operation. Do not run two managers against the same data. Keep the original directory intact until the candidate is validated, and never upload the backup or credential files to GitHub.

Explicitly enabling the login/keepalive toggle registers a user-level panel launch at next login. By default the panel starts hidden to the tray or menu bar. The **开机自启后最小化到托盘** preference controls login-launch display only: turn it off to show the main window, and manual launches always show it. If the tray cannot be created, the window opens instead. The agent only runs if the user previously requested Start. Turning the toggle off removes this app’s login registration. This OS integration requires separate native verification.

A previously installed legacy auto-start task is not silently removed by the install process. Inspect its status and consciously disable it before enabling the new managed runtime, so that no old watchdog competes with the current controller. Keep an independent, already-connected official CLI available during maintenance; the new manager must not terminate it. Stop the manager's own operations first if the UI asks you to, but leave the independent CLI alone.

## OAuth grant storage / 额度授权存储

Windows RC5 encrypts complete account-specific grant records with current-user DPAPI before writing them under %LOCALAPPDATA%\RDC Tools\quota-vault. They cannot be opened by a different user or moved to another computer for reuse; never publish this directory. Existing app-owned Windows Credential Manager grants may be read for compatibility, and local authorization removal deletes both representations. macOS still uses the user Keychain. Neither package reads other apps' credentials.

## Manual GPT connection record / GPT 连接记录

RC6 stores non-secret, user-verified account labels and timestamps in the application data directory, separately from OAuth grants. A record does not read or modify ChatGPT's OAuth bindings. Use the copied verification prompt in GPT and choose the matching authorized connection when using the desktop agent. No automatic account rotation is performed.

## Upgrade / 更新

Download the new package from GitHub Releases and verify the checksum. Close the RDC Tools GUI if it is using the old application files, leaving independent sessions untouched. Run the newer installer (Windows) or replace the application bundle (macOS). The data paths above remain unchanged. The installer never self-updates on its own or executes remote commands. In a conventional Windows per-user installation, **立即更新** downloads the matching GitHub installer and SHA-256, validates both, asks the user to approve, and starts a separate update worker. The worker waits for the panel to exit, backs up the application directory, installs without restarting Windows or stopping other applications, verifies the new version using the packaged smoke test, then opens it. Failed preflight leaves the existing version unchanged; on install/smoke failure the old application directory is restored when possible, with backup retained if automatic rollback cannot finish. Starting in 2.0.2, normally installed writable macOS apps can use the same visible Update button: download a platform-specific signed update archive, verify the pinned Ed25519 public key and SHA-256, validate the app bundle before closing the old version, replace it, restart and preserve a rollback copy. The first upgrade from 2.0.1 must use the DMG/ZIP. Portable or nonstandard Windows installations, or Mac apps launched from a read-only/translocated location, use the release download page. Apple system trust and Keychain permissions remain separate; do not bypass Gatekeeper.

Verify account identity, connection state, and the intended device after reopening. If something fails, leave the old source project/data and independent official CLI in place, restore the previous application package, and use the backup only through explicit recovery.

## Building and testing / 构建与验收

```sh
python -m pip install -r requirements-build.txt
python packaging/build.py --version 2.0.4
```

Build on the target OS, not Linux. Windows installer additionally needs the Inno Setup compiler. The GitHub Actions workflow builds and uploads CI artifacts only; it does not publish a release. Static checks and CI package generation are not proof of a successful real-device installation or connection, and signed/notarized artifacts require separate authorized signing credentials.
