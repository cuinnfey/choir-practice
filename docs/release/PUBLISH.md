# Publish release v0.1.1 (owner only; nothing here has been run)

The existing tag `v0.1.0` stays as it is. Do not move or delete it.

Before you start:
- Fill the three values in `docs/guide_values.txt` (`help=`, `gave=`, `photo=`), then rebuild without `ALLOW_BLANKS`:
  `./scripts/build_app.sh`. The build refuses while any value still has `____`.
  A dmg built with `ALLOW_BLANKS=1` is a rehearsal build: do not publish it.
- Check the checksum: `cd dist && shasum -a 256 -c SHA256SUMS.txt`

Files to attach are in `dist/`:
`ChoirPractice-0.1.1-arm64.dmg`, `SHA256SUMS.txt`, `THIRD_PARTY_NOTICES.md`, `Install on your Mac mini.html`.

Run these in Terminal, in the repo folder, one at a time:

```
git tag v0.1.1
git push origin main
git push origin v0.1.1
gh release create v0.1.1 \
  dist/ChoirPractice-0.1.1-arm64.dmg \
  dist/SHA256SUMS.txt \
  dist/THIRD_PARTY_NOTICES.md \
  "dist/Install on your Mac mini.html" \
  --repo cuinnfey/choir-practice \
  --title "Choir Practice 0.1.1 (early release)" \
  --notes-file docs/release/RELEASE_NOTES_v0.1.1.md \
  --prerelease
```

`--prerelease` marks it as early on GitHub. Add `--draft` as well if you want to look at it before it is public; press Publish on GitHub when ready.

Note: the guide tells her to open `https://github.com/cuinnfey/choir-practice/releases/latest`. GitHub's "latest" page skips pre-releases. While this is only a pre-release, that address shows the older v0.1.0 release (or "no releases"). Either publish v0.1.1 as a normal release, or change the address in `docs/INSTALL_ON_MAC.html` to `https://github.com/cuinnfey/choir-practice/releases` and rebuild.

After publishing, open the page in a private browser window and check the `.dmg` downloads and its checksum matches.
