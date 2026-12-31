# RC11 – Windows native connection-list import (candidate)

## User flow
- Choose system default browser or a registered supported browser. Native reader supports Chrome, Edge, Firefox, Brave, Vivaldi, Opera and Arc when their Windows accessibility tree exposes the required fields; support is not claimed without real tests.
- Open the official RDC detail link. Verify GPT account and workspace on the page, then click the non-activating “读取当前 RDC 页面” overlay. The overlay exists only during this explicit request (10 minutes maximum); no browser content is inspected before the click.
- Reader accepts only the foreground browser's exact marked HTTPS detail URL and unique accessible account section, reads bounded email labels, rechecks the page and list, returns a preview. Confirm the GPT account / workspace label and the list before saving.
- If redirected to list or login, sign in/select desired workspace and reopen the detail from RDC Tools. A stale, ambiguous, incomplete, unsupported or changed page is rejected. The existing browser helper and manual import remain available.
- Other platforms continue to use the existing fallback; Mac native accessibility requires separate platform permission and implementation.

## Validation
- Windows native reader self-test checks exact origin, URL marker and bounded account-section parsing; Python tests cover overlay session/cancellation, result handling plus existing regressions.
- Browser-specific live validation is separate. Simulated input does not establish real site compatibility. No private browser profiles, credentials, cookies, debugging ports, network endpoints or background browser scans. No account switch, authorization, or device changes.
