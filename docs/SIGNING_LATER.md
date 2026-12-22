# If you later buy the Apple Developer account (optional)

Today the app is **ad-hoc signed** (`codesign --sign -`). That is free, but macOS still shows the "cannot check this app" message, so the teacher needs the "Open Anyway" steps once. A paid **Apple Developer Program** membership (US$99 per year) removes that message: the app is signed with your Developer ID and **notarized** (Apple scans it and staples a ticket). Nothing below has been run; the Developer ID name, team ID and password are placeholders.

Cost and time: US$99 per year. Notarizing a 600 MB app usually takes minutes, but can take longer the first time.

## One-time setup
1. Join at https://developer.apple.com/programs/ and, in Xcode or the developer site, create a **Developer ID Application** certificate. It lands in your Keychain.
2. Make an **app-specific password** at https://account.apple.com (Sign-In and Security).
3. Store a notary login once:
   ```
   xcrun notarytool store-credentials choir-notary --apple-id YOU@example.com --team-id TEAMID1234 --password "app-specific-password"
   ```

## Each release (replaces step 5 and 6 of `scripts/build_app.sh`)
The app holds a Python runtime, so it needs the hardened runtime and an entitlements file that lets it load its own libraries. Put this in `packaging/entitlements.plist`:
```
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>com.apple.security.cs.disable-library-validation</key><true/>
  <key>com.apple.security.cs.allow-unsigned-executable-memory</key><true/>
</dict></plist>
```
Then:
```
ID="Developer ID Application: Your Name (TEAMID1234)"
codesign --force --deep --options runtime --timestamp --entitlements packaging/entitlements.plist --sign "$ID" build/stage/ChoirPractice.app
codesign --verify --deep --strict --verbose=2 build/stage/ChoirPractice.app
# make the dmg as before, then sign, notarize and staple it:
codesign --sign "$ID" --timestamp dist/ChoirPractice-0.1.0-arm64.dmg
xcrun notarytool submit dist/ChoirPractice-0.1.0-arm64.dmg --keychain-profile choir-notary --wait
xcrun stapler staple dist/ChoirPractice-0.1.0-arm64.dmg
spctl --assess --type open --context context:primary-signature -vv dist/ChoirPractice-0.1.0-arm64.dmg
shasum -a 256 dist/ChoirPractice-0.1.0-arm64.dmg > dist/SHA256SUMS.txt
```
Deep signing of nested binaries can fail on one file; if so, sign each `.dylib` and `.so` inside `Contents/Resources/engine` first, then the engine, then the app. Expect one or two rounds of fixes: **untested**.

## What changes for the teacher
She double-clicks the dmg, drags the app, opens it. No "Open Anyway" steps. The install guide's Part 2 can be deleted.
