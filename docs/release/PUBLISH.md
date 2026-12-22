# Publish release v0.1.2 (owner only; nothing here has been run)

The existing tags `v0.1.0` and `v0.1.1` stay as they are. Do not move or delete them.

Version 0.1.2 is the first one with the in-app updater (it reads this release's `.dmg` and `SHA256SUMS.txt`, so **both must be attached** and the dmg name must stay `ChoirPractice-<version>-arm64.dmg`). Earlier versions have no updater, so she installs 0.1.2 by hand once; later releases reach her through **Check for updates**. Do not mark a release as pre-release or draft if she should get it: the app only looks at the latest normal release.

Before you start: check the checksum: `cd dist && shasum -a 256 -c SHA256SUMS.txt`

Files to attach are in `dist/`:
`ChoirPractice-0.1.2-arm64.dmg`, `SHA256SUMS.txt`, `THIRD_PARTY_NOTICES.md`, `Install on your Mac mini.html`.

Run these in Terminal, in the repo folder, one at a time:

```
git tag v0.1.2
git push origin main
git push origin v0.1.2
gh release create v0.1.2 \
  dist/ChoirPractice-0.1.2-arm64.dmg \
  dist/SHA256SUMS.txt \
  dist/THIRD_PARTY_NOTICES.md \
  "dist/Install on your Mac mini.html" \
  --repo cuinnfey/choir-practice \
  --title "Choir Practice 0.1.2" \
  --notes-file docs/release/RELEASE_NOTES_v0.1.2.md \
  --latest
```

This is a normal release (not a pre-release), so `https://github.com/cuinnfey/choir-practice/releases/latest` shows it. Add `--draft` if you want to look at it first; press Publish on GitHub when ready.

After publishing, open the page in a private browser window and check the `.dmg` downloads and its checksum matches.
