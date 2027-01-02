# macOS in-app updates / 应用内更新

The update format uses a free project-managed Ed25519 key, not an Apple Developer ID. The app pins the public key in `rdc_mac_update.py`. macOS system trust and notarization remain independent: existing ad-hoc community builds may require the OS's single-app approval, and Keychain permissions can require confirmation after an update. Users must never disable Gatekeeper.

## Release workflow

1. Build and test the native ARM64 and Intel packages. The build creates the familiar DMG and ZIP and an additional `.app.tar.gz` payload plus `.json` manifest.
2. Verify the source commit, native build and package hashes. On the maintainer's trusted computer, sign each matching manifest using the protected release key; `packaging/sign_mac_update.py` reads the private PEM from stdin without printing or writing it. The script verifies the package's exact SHA-256/size/name/version/architecture and the pinned public key. Do not pass keys on the command line or commit them.
3. Upload the package, exact manifest and corresponding `.sig` together with the DMG/ZIP and existing checksums. Verify the signed triplet after re-download before publishing. The client only offers one-click installation if all three assets exist for its platform.
4. The first upgrade from 2.0.1 requires downloading the new DMG/ZIP manually on macOS. Future updates automatically download and verify the signed payload after the user clicks Update. The worker validates the archive and macOS bundle, checks the new app before exit, preserves an adjacent rollback, and confirms a freshly loaded frontend after relaunch.
5. Keep an independently protected backup of the release key. Replacing the pinned key requires a trusted migration or manual installation; do not silently generate a replacement.

The signing key stays outside the source checkout in the maintainer's protected storage. For future CI automation, a maintainer may explicitly configure a restricted signing secret for a trusted release-only workflow; never supply it to PR or ordinary QA builds.
