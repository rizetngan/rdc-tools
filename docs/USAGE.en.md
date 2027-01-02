# RDC Tools 2.0.6 user guide

[Project home](../README.en.md) · [简体中文](USAGE.md) · [Install and upgrade](../packaging/INSTALL.md)

This guide translates the labels of the Chinese-language UI. The screenshots use the real 2.0.4 front end with isolated fictional accounts, devices and quotas.

## Where to begin

On Console, choose the GPT account in Connection Progress. Completed steps are checked automatically. Open Help if you are unsure how to begin.

![Help](images/2.0.4/07-help.png)

### GPT already has an RDC connection

1. On Accounts & quota, choose Read GPT account and RDC relationships (读取 GPT 账号与 RDC 关联).
2. Choose the browser already signed in to your intended GPT. On Mac, Chrome/Edge support native reading; grant Accessibility permission if prompted and retry in the app. No browser helper is required for this route. [Details](MAC-NATIVE-READ.md).
3. Review the detected GPT email, workspace and RDC account list before saving. Existing records are updated; no manual GPT email entry is needed.
4. Authorize the RDC accounts whose quota and device information you want to read. There is no need to switch the local remote account just to view other devices.

![Detected GPT identity and RDC accounts](images/2.0.4/09-gpt-read.png)

### GPT is signed in, but RDC is not connected

Under Help, choose Connect RDC to GPT. In the browser signed in to the intended GPT, sign in to RDC and complete the GPT connection approval. Return to RDC Tools and read the GPT relationships again, then authorize the quota/device reads.

### GPT is not signed in yet

Under Help, choose Sign in to GPT and connect RDC. Sign in to the intended GPT in the browser, then follow the previous scenario. If the GPT identity has already been recorded, select it directly on Console.

## Accounts & quota

### One account

- Imported RDC: select the account and choose Authorize read (授权读取).
- RDC not imported yet: choose Authorize RDC quota and device information (授权读取 RDC 额度与设备信息), select a browser, and complete the authorization. The account identity is verified from the authorization result.
- While authorization is valid, Refresh quota and devices updates information without repeating login. A failed refresh retains the last confirmed information and indicates it needs refreshing rather than reporting unknown quota as zero.

Authorize only accounts you manage. Confirm the returned identity is the intended account. Quota-read permission and local-device authorization are separate.

### Multiple accounts

Accounts & quota → Batch authorization lists imported accounts requiring authorization or an initial read. Review the list and fill only the required rows; blank rows are skipped. Confirmed authorized accounts are excluded from this list. Read pending accounts refreshes it; Paste other accounts adds other entries. Use Manual one-by-one authorization if automatic login is unavailable or further personal verification is required. Automatic mode supports installed Chrome/Edge and email/password accounts only. A CAPTCHA, two-factor prompt or Google sign-in pauses the process. Passwords are used only for the current authorization, not stored in account records or logs.

![Batch authorization](images/2.0.4/03-batch-authorization.png)

### Switch the local remote connection

Native installers bundle Node.js; verified compatible existing installations are reused and no separate installation is needed. The first managed launch prepares the pinned official client and reuses matching components.

In use means the account is serving the local computer. Not connected means it is not the current local connection; other computers may still be online.

Select the intended account and choose Switch to this computer (切换到本机). Follow the device authorization prompt and confirm the current account and connection state on Console. If an independently managed official client is running, switching may be unavailable. Do not interrupt active work.

![Switch local account](images/2.0.4/10-switch-local.png)

A GPT account already connected to the selected RDC may not need to be bound again, but confirm that GPT uses the intended connection. If it is not connected, complete that connection first. When several RDC accounts are connected, choose the correct one in GPT. The app does not automatically change GPT bindings or rotate accounts.

## Other devices and multiple GPT relationships

- Accounts & quota → By RDC account shows the RDC's devices, GPT relationships and quota; By GPT account shows that GPT's RDC relationships.
- Device Center filters by RDC, GPT, device scope and online state. Select a device for account and connection details.
- Sync GPT relationships for each relevant GPT; each result updates that GPT's own observed relationships, rather than overwriting another GPT's records.
- Official RDC inventory may include other computers and returned offline records. If the service does not return a historical device, the app does not infer online status from its name; a failed query retains previously confirmed records.
- Devices with the same name but different IDs are not automatically the same machine. Group them only after confirming the physical identity; distinct connection identifiers remain intact.
- Manage accounts and Manage devices can remove obsolete local records; use Settings → Record management → Restore records to recover them. Revoking quota-read authorization is different from removing a local record. Change actual GPT bindings or official device permissions in the relevant service.

Check the target GPT and RDC identities before opening a device connection. Depending on browser sign-in state, you may need to select the right connection in GPT before requesting remote access.

## Troubleshooting

| Symptom | What to do |
|---|---|
| GPT identity missing or wrong | Select the browser/workspace genuinely signed in to the intended GPT and read again |
| Missing quota | Authorize the account; refresh if its valid data is out of date |
| Browser approved but app still waiting | Allow synchronization to complete and check the account/result; do not repeatedly click |
| No recent status for an offline device | Refresh Device Center; unknown or old information is not a confirmed offline result |
| Startup blocked by network | On Windows, enable login launch and optional V2rayN readiness wait in Settings, if needed |
| Mac window disappeared | Reopen from Dock or menu bar; explicitly quit when you intend to exit |
| Update check hangs | Choose Check for updates at the top or in Settings; open the release page if needed. Since 2.0.4, update checks do not wait for account refresh |
| Will an upgrade erase accounts? | A normal upgrade preserves the separate data directory. Back it up locally first if needed; do not delete grants |

[Latest stable release](https://github.com/rizetngan/rdc-tools/releases/latest) · [Installation and upgrade](../packaging/INSTALL.md) · [Agent installation](AGENT-INSTALL.md)
