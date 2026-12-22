# Publish the release (owner only; nothing here has been run)

Files to attach are in `dist/` after `./scripts/build_app.sh`:
`ChoirPractice-0.1.0-arm64.dmg`, `SHA256SUMS.txt`, `THIRD_PARTY_NOTICES.md`, `Install on your Mac mini.html`.

1. Check the checksum: `cd dist && shasum -a 256 -c SHA256SUMS.txt`
2. Replace `OWNER/REPO` with this repository (this folder has no GitHub remote yet) and run from the repo folder:

```
gh release create v0.1.0 \
  dist/ChoirPractice-0.1.0-arm64.dmg \
  dist/SHA256SUMS.txt \
  dist/THIRD_PARTY_NOTICES.md \
  "dist/Install on your Mac mini.html" \
  --repo OWNER/REPO \
  --title "Choir Practice 0.1.0" \
  --notes-file docs/release/RELEASE_NOTES_v0.1.0.md \
  --draft
```
`--draft` keeps it private until you press Publish on GitHub. Remove it to publish at once. The dmg is about 206 MB, far under the 2 GB asset limit.

3. Before publishing for anyone but your mother: confirm the HTDemucs weights licence (see `THIRD_PARTY_NOTICES.md`) and choose a licence for the code.
