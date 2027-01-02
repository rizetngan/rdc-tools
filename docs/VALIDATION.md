# 2.0.5 validation notes

- [2.0.5-rc.1 CI](https://github.com/rizetngan/rdc-tools/actions/runs/53276252979), exact candidate commit `c9cf28534e9ec6d6b82ae960be84b34f57bdc94d`: all nine jobs succeeded. Independent Chrome and Edge real browser synthetic Accessibility tests passed on macOS Apple Silicon and Intel. Native packaged flow, native window lifecycle, signed update integration and Windows regressions passed. The macOS unit suite ran 197 tests, including 6 environment-specific skips.
- Mac native reading uses normal Accessibility permission, verifies the selected browser tab, visible GPT identity and RDC relationships, and returns to recheck identity before saving. Unknown or incomplete results are not treated as an empty relationship list. No actual signed-in GPT account was used in these automated tests. Physical Mac acceptance is pending.

# 2.0.4 validation notes

- Exact public release commit: `dea239b92e6e26603846e7ae47c0da6c5eee02e1`. [Native Windows x64, macOS Apple Silicon, macOS Intel, visual regression and browser fixture CI](https://github.com/rizetngan/rdc-tools/actions/runs/53248145871): all five jobs passed. Windows local unit run: 178 tests, 4 platform-specific skips; mock-DOM tests passed.
- Windows RC3 user acceptance confirmed the updated account-linked batch authorization panel. Imported pending accounts are listed automatically; one masked input per account, blank rows skipped and verified authorized records excluded. The automated regression fixtures use synthetic accounts and do not execute real credential entry.
- Native window lifecycle tests passed on both macOS architectures, as did signed update integration. The revised update check was verified on a real Apple Silicon Mac; final physical Mac installation and complete Keychain migration have not been established. Mac packages are ad-hoc signed, not Apple-notarized.
- Update discovery starts independently of account refresh, has bounded timeouts, and keeps a manual check and release-page fallback.
- All 25 public release assets were checked against the exact CI outputs, hashes and signed Mac update manifests. Release asset audit scanned 1,428 files or archive entries; no known private account/device markers or private signing files were found.
- [Latest user guide](USAGE.md) / [English](USAGE.en.md). Documentation screenshots show the real 2.0.4 front end with fictional data; they are not evidence of real device authorization.

## Historical validation

# 2.0.3-rc1 validation notes

First-time bulk authorization returns as an explicit, user-started feature with two routes. Route B accepts `email,password` lines and signs in through the official OAuth page using a fresh temporary Chrome/Edge profile driven by a dependency-free CDP client; route C is a manual fallback that accepts emails only and opens each account for human sign-in. Password accounts only; Google-only entries, CAPTCHA/two-factor prompts, identity mismatch and browser failures pause the batch with a reason. A wrong password marks that account failed and continues. Passwords stay in memory for the run and are excluded from status snapshots, events, logs and disk; snapshots contain only email, state and detail. Real Chrome 159 in headless mode completed a synthetic local page round trip (start, evaluate, click, fill and submit, consent click, profile cleanup). The live official flow was run with a real test account on 2027-01-02: after email+password login the provider sends an account without an online device to its `/add-device` page; the driver detects that page and continues through the same OAuth session's official `/approve` page (no device install needed), the loopback callback receives the code, `who_am_i` confirms the account and the quota/device read succeeds (about 22 s end to end). On that account the provider did not require an interactive consent, so no Allow button appeared; the Allow enablement condition (visible + focused + about 500 ms) was verified in real Chrome on a local page replicating the official logic in both headed and headless modes (focus reaches the page, Allow enables and clicks automatically), and unit-tested through the driver state machine. A real macOS run still needs local acceptance. Automated tests use synthetic pages/fixtures and no credential. Existing batch refresh of already-authorized accounts is unchanged. New GPT relationships still require an explicit read of the matching signed-in GPT identity.

# 2.0.2 validation notes

The Windows release candidate was installed on a real Windows PC and its packaged entrypoint, DPAPI synthetic vault round trip, native reader, native flow, update worker and new device-center UI were verified. Existing GPT/RDC relationship metadata was preserved during replacement. The Windows suite ran 123 tests (4 platform-specific skips); a separate real Edge local fixture verified multiple GPT relationships, intersecting device filters and exact route selection. First-time bulk authorization was removed; already-authorized quota/device refresh remains. New GPT relationships require an explicit user-controlled read of the matching signed-in GPT identity. The UI test does not prove access to unobserved extra GPT identities.

Native release artifacts must pass all build jobs before release; the prior macOS physical-device and Keychain qualification caveat still applies. Mac in-app updates require the separate signed package/manifest triplet. No private signing material is bundled.

# 2.0.1 validation notes

- RC3 exact commit `28bc0bf7cf0d0dd4c8d3ed84680bd76d91a44f6e`: [five CI jobs](https://github.com/rizetngan/rdc-tools/actions/runs/53104254006) passed. Windows Chrome and Edge synthetic same-tab identity/list/recheck tests included changed account, changed workspace, and slow rendering. The real Windows user confirmed integrated GPT identity and 9 associated RDC records; local saved records were checked by aggregate count. Installed EgoLite 0.6.6.28 synthetic SDK tests verified the stable flow and rejected a changed identity; actual signed-in EgoLite and physical Mac installation remain unverified.
- Device inventory: a real account-scoped official list returned one online and one offline registered device; the offline result included name, ID and last-seen information but did not provide client version. The release adds bounded last-verified device metadata in the local cache, a pending-refresh state when the list query fails, and account pickers. A successful official empty list replaces the previous snapshot. Removed/unbound devices are not promised as live inventory.
- Unverified manual GPT labels remain in history. They are not automatically inferred from matching RDC lists, merged, or treated as verified login identities.

# 2.0.0 candidate validation

## Verified locally

- 12 isolated lifecycle/core regressions: external client guard, ownership-aware stop, fresh local readiness, rollback, successful switch, persistent stop, proxy propagation, revoked records, reassignment, malformed device ID and concurrent operations.
- 15 OAuth regressions: actual MCP Python SDK exercised against a mock HTTP service, PKCE loopback/state, refresh and refresh-token rotation, wrong-account isolation, valid 0/100% quota, failed refresh stale data, serialization, single browser prompt, proxy config, strict device status.
- Official public metadata inspected: PKCE S256; dynamic registration; authorization-code and refresh-token grants. This proves availability of standard protocol declarations, not success of a real user grant.
- Additional 3 tests verify duplicate-instance lock, isolated preview, and a real local pair of dummy processes: managed stop terminated exactly its owned process and preserved the external process. Total: 30 Python tests, 0 failures.
- HTML syntax and mock DOM interaction tests; platform build scripts compile and shell syntax checks. No native screenshot has been captured yet.

## Native package acceptance checklist

- Windows x64: run CI native package build and packaged entrypoint smoke test; install as normal user, open real WebView, check light/dark layout and 880px widths; explicit demo-only screenshot without personal data.
- macOS arm64 and Intel: build corresponding bundles, packaged entrypoint smoke test; verify WKWebView, menu bar, Keychain, lifecycle and actual installer on real device when available. Do not label CI as physical Mac validation.
- While an independent official CLI is online, verify Start/Stop/Restart/Switch are blocked and the CLI stays connected. Do not stop it to test the candidate.
- Test normal agent launch and exact target readiness only in a separate authorized test environment; fail a switch deliberately and confirm rollback. Never test on the only maintenance connection.
- Run `RDC Tools.exe --qa-preview example@example.com` on Windows (replace with explicit real target email after approval) or the app binary on macOS. Click “授权额度”, complete one official browser authorization, check matching account and reported number. Close/reopen the preview, refresh again without browser; if keychain/authorization prompts appear, record them.
- Confirm wrong-account authorization is rejected; no password, code or token is stored in logs or source archive.
- Verify local log coverage is correctly identified, no full-month/official inference.
- Verify SHA-256 of all release assets. No account/device profile/config/backups/WebView data included.

## Boundaries

The source archive is a candidate only. It is not a Windows installer or a macOS DMG. The native build workflow contains a packaged entrypoint smoke step and runs tests, but execution on both platforms must be observed before distribution. Native signing/notarization is not configured. macOS tray uses pystray detached main loop per official pystray guidance; native test still required. Existing legacy watchdog installation is intentionally not auto-modified. The official device-auth protocol for adding/revoking devices still needs actual authorized end-to-end acceptance; no live credential has been used in automated tests.

## First native CI observation

Windows exposed a real byte-lock contention error; the lock is now acquired without reading the locked byte. The macOS ARM runner label was updated to the currently supported macos-15. Revalidation is pending.

Second CI: Windows lifecycle tests passed after the lock repair. Packaging then failed on both platforms because collecting all of the MCP package imported an unused CLI that requires typer. Bundle only the client/shared modules and exercise their imports in the packaged smoke test. Native packaging revalidation pending.

## RC2 navigation and per-account quota
RC1 native builds on Windows x64 and macOS 15 arm64/Intel passed; see Actions run 52938148802. An isolated native Windows preview was opened, SHA-256 checked and captured with fictitious account data. RC2 extends the same architecture (not a rewrite), retains the original 30 regressions, adds persisted-cache isolation coverage and expands mock DOM tests. Native CI and browser layout screenshots must be rerun on the RC2 source. Browser-rendered demo screenshots are supplemental, not real device authorization or native macOS screenshots.

## RC3 and RC4

RC3 commit 4434025 completed all three native package builds and the supplemental browser visual job (run 52945499374). Its public prerelease is explicitly QA-only. The Windows portable ZIP was retrieved on the maintenance-connected device; its SHA-256 matched the GitHub asset and the isolated demo Settings window opened and responded. The independent CLI was not stopped. RC4 adds package-derived version, distinct Settings target ID, exact focus/no mutation regression assertions and WebView2 preflight tests. On the cloud computer, 34 unit tests passed and mock DOM checks passed; RC4 native CI must run independently. The real account OAuth/grant, refresh across restart, real device lifecycle and physical Mac install/Keychain still require live acceptance. A Mac compile/smoke is not a Finder install; packages are unsigned/unnotarized.

RC4 second commit 85bf33d fixed both duplicate headings and Settings version text; run 52948348361 completed all four jobs successfully, including all three native builds/packaged smoke and the browser visual regression. Windows RC3 preview also confirmed Microsoft WebView2 150.0.4078.65 and an msedgewebview2 child process. Live OAuth, physical macOS and actual missing-WebView2 system tests remain pending.

## RC5 Windows credential persistence repair

RC4 live OAuth UI displayed the specific vault-write error after official account identity/usage was validated. No real token was inspected. A synthetic native Win32 probe on the user's Windows PC accepted 128, 2000 and 2560 bytes, rejected 2562/6000/12000 bytes with Win32 error 1783. Microsoft documents the per-credential blob limit (https://learn.microsoft.com/en-us/windows/win32/api/wincred/ns-wincred-credentialw). The exact size of the actual OAuth record is unknown; the storage size boundary is demonstrated, not assumed to be its only possible failure cause.

RC5 replaces Windows writes with native current-user DPAPI (https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata), encrypts before writing, binds each ciphertext to its account hash, atomically replaces records, preserves legacy read/explicit delete, never falls back to plaintext. macOS Keychain remains unchanged. On the same Windows device a synthetic 24 KB record passed exact-module native DPAPI encryption, separate Python process reopening, wrong-account swap rejection, rotation and deletion. Local cloud regression: 40 tests passed and one native-only Windows test skipped; Windows CI also runs that native test and the packaged entrypoint now executes a synthetic 12 KB DPAPI roundtrip. A live real OAuth grant and actual no-prompt reopen remain required.

RC5 live Windows user authorization: official quota 18% verified; a new encrypted record was present (only existence, size and modification time checked). Closed the isolated Windows preview and reopened it; official 18% was automatically re-queried with a fresh timestamp, no second authorization prompt. All three native builds and visual CI passed after retrying the queued Apple Silicon job. RC5 full prerelease assets verified with SHA-256 and appended to the same tag. Physical macOS installation/Keychain behavior and signing/notarization are not represented as tested.

## RC6 account-first interaction

User confirmed the plan for explicit account and device selection, human-verified GPT connection records, independent quota cards and a best-effort return to the application after user-initiated successful authorization. Local account registration accepts the provider email only and does not authorize or switch; connection records require an explicit user confirmation and are not a reverse scan of ChatGPT OAuth. The verified profile must match the chosen account; an external maintenance client blocks switching and is untouched. Multiple device candidates require explicit choice. Quota alerts and batch refresh are read-only and do not auto-rotate accounts.

Before native builds: 53 unit tests (52 passed locally, 1 Windows-only skipped), including 12KB encrypted OAuth regression and new account/device mismatch, rollback, multiple device selection, manual verification/persistence, focus-success gating and mock DOM checks. Actual browser/packaged/native acceptance is pending. RC5 already confirmed real Windows official percentage of 18% and noninteractive restart; RC6 must preserve it. OS window activation may be denied, so verify best effort focus without requiring another authorization of an already verified account.

RC6 Actions 52955935143: Windows x64, Intel Mac and browser visual/interaction checks passed. Apple Silicon build initially queued at staged release; retry 163971159810 passed. Actions 52962682441 appended only its checksum-verified DMG and ZIP to the same prerelease. Windows RC6 staged portable ZIP matched SHA256 cfd37c519d872b9d275537f06a72cef98ec54a313f5c0319a9f57fb40241f396; a real native isolated preview opened, reused the RC5 grant without additional authorization and displayed fresh official quota, 18%, local-time update and reset countdown. Only the RC5 test preview was closed; independent external maintenance remained online. Real second-account device switch, physical Mac and real browser authorization focus return are not represented as tested.

## RC7 GPT connected-account import (candidate)
- Actual user screenshot confirmed nine account email rows under Remote Desktop Commander → 已连接的账户; the ChatGPT plugin-management read-only connection list independently matched all nine. No private account list is embedded in source, fixture, screenshot, or public release.
- Optional Chromium extension uses only activeTab + scripting. It verifies the ChatGPT origin, exact visible plugin title, unique connected-account heading and Connect another account terminator; reads rendered text nodes only inside the bounded section and fails closed if ambiguous. No cookies, hidden state, credential export, network requests, persistent site permissions or background reads. A preview + user confirmation precedes copying.
- Desktop import accepts a bounded strictly line-oriented email list, shows pre-existing and new metadata rows, requires a named GPT/workspace and explicit confirmation. It preserves prior connection notes, records historical import source and timestamp, does not infer a missing account is disconnected, and never calls device activation/OAuth. Actual browser-page capture is not represented as verified by fixture tests.

RC7 CI run 52963349136 passed Windows x64, macOS Intel and Apple Silicon, UI and browser fixture. Windows candidate artifacts and extension checksums verified by 52963901590, both Mac architectures appended or verified byte-for-byte by 52965238401. Actual Windows RC7 installer SHA256 dcbfff9833eba45ad15380811ed1df3d099b456b89a31990df82d05e2086ff85, setup exit 0, installed binary smoke confirmed v2.0.0-rc.7, responding normal (not preview) window displayed current account's verified 18% remaining. Retired RC3–RC6 test packages cleaned; independent remote connection still online. Real GPT extension capture and physical Mac not claimed.

## RC8 candidate: GPT browser bridge
- Open official ChatGPT plugin directory in the system browser, not a credential-collecting WebView. No public ChatGPT login scope for enumerating other plugins was found. A user-triggered optional Chromium extension reads only the known RDC connected-account section, then sends metadata by a narrowly registered native messaging host. Existing manual paste remains a fallback.
- Native host uses bounded length-prefixed UTF-8 protocol, fixed extension origin, active per-user ten-minute nonce, one-use claim and scoped result. Only account email list is accepted; no tokens, arbitrary JSON or instructions. UI polls only after the user's explicit "Connect GPT" click, attempts app return, previews and requires explicit final confirmation. Session cancellation is request-scoped. Do not represent actual authenticated browser capture or native return as tested until real user action confirms it.
- Browser host executable is separately packaged and synthetic smoke-tested. Extension manifest identity derives from its public key; no private key, browser session or credentials are embedded in source.

RC8 QA run 52966696838: Windows, Intel Mac, UI three sizes and isolated Chromium extension-to-synthetic native host roundtrip passed. Initial failure was fixture registration in default config path while explicit --user-data-dir was in use; corrected the isolated fixture path per Chromium chrome/common/chrome_paths.cc, without changing product code. Stage release 52967625646 verified Windows/Intel and extension archive checksums. Apple Silicon queued; real GPT login, actual connected account capture in the user's browser and focus return remain unverified. RC7 stays installed on user's Windows until explicitly requested upgrade.

## 2.0.3 connection and startup regression

- Local process generation + exact account/device and official snapshot timestamp decide status; the quota cache cannot veto a newer local readiness event. Confirm conflicting offline reports from distinct fresh samples; same-name records stay independent.
- 0.3.9 official package is pinned for the default. First start stages an exact version; later starts run its local entry directly. No automatic client update during connection. Existing managed processes are left running during application-only updates.
- Watchdog honors manual stop and automatic-start setting, does not restart live processes for stale official status, and backs off process-exit retries.
- Test actual connection on each target OS: cold install, repeated activation, live process continuity across UI-only upgrade, current-device tool call, disconnect/recovery, offline/history, external process isolation, and manual stop. Never stop the only remote connection without a separately tested local rollback path.

- Optional Windows-only V2rayN startup gate (default off): singbox_tun is up, loopback TCP 10808 accepts, and the existing official MCP info probe returns exactly HTTP 200. Only automatic launches are gated; failures are backed off 5–120 seconds, no remote probe until local prerequisites pass, manual launch/stop remains available. No VPN setting is changed.
