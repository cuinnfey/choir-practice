# Publish release v0.1.2 (owner only; nothing here has been run)

The existing tags `v0.1.0` and `v0.1.1` stay as they are. Do not move or delete them.

Version 0.1.2 is the first one with the in-app updater (it reads this release's `.dmg` and `SHA256SUMS.txt`, so **both must be attached** and the dmg name must stay `ChoirPractice-<version>-arm64.dmg`). Earlier versions have no updater, so she installs 0.1.2 by hand once; later releases reach her through **Check for updates**. Do not mark a release as pre-release or draft if she should get it: the app only looks at the latest normal release.

**Turn on two-factor sign-in on the GitHub account that owns this repository before you publish.** It is the only protection against someone replacing a release: the app's checksum comes from the same release page, so it only catches a damaged download.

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

## Test the update on your own Mac before telling her about it

The update path has never run against the real GitHub. Test it once on your own Mac first.

1. Publish 0.1.2 as above. Install it from the dmg by dragging **Choir Practice** into `/Applications`. Open it once (confirm the Gatekeeper warning), then quit it.
2. Build a tiny 0.1.3 whose only change is the version and a line in the notes (no code edits). In Terminal, in the repo folder:

```
VERSION=0.1.3 ./scripts/build_app.sh
(cd dist && shasum -a 256 ChoirPractice-0.1.3-arm64.dmg > SHA256SUMS.txt && cat SHA256SUMS.txt)
printf '# Choir Practice 0.1.3\n\nTest release: only the version number changed.\n' > /tmp/notes_v0.1.3.md
git tag v0.1.3
git push origin v0.1.3
gh release create v0.1.3 dist/ChoirPractice-0.1.3-arm64.dmg dist/SHA256SUMS.txt \
  --repo cuinnfey/choir-practice --title "Choir Practice 0.1.3 (update test)" \
  --notes-file /tmp/notes_v0.1.3.md --latest
```

   `build_app.sh` reads `VERSION` from the environment, so no file is edited. The sums file must list only the 0.1.3 dmg for this test (the command above rewrites it). Do not use `--prerelease` or `--draft`: the app ignores those.
3. Open **Choir Practice** from `/Applications`. Press **Check for updates**, then **Update**.
4. What to look for:
   - The app closes and opens again by itself, and the version shown at the bottom is **0.1.3**.
   - No extra Gatekeeper warning appears.
   - No hidden backup is left: in Terminal, `ls -a /Applications | grep -i "choir"` shows only `Choir Practice.app` (no `.Choir Practice.previous.app`, no `.update.app`).
   - `~/Library/Logs/Choir Practice/update.log` has the lines "swapped ..." and "new app started; old backup removed": `cat "$HOME/Library/Logs/Choir Practice/update.log"`
5. If it fails, the log says why. If the new app would not start, the old version comes back by itself and shows "The update did not work, so I put your old version back."
6. When you are done, put 0.1.2 back as the newest release: delete the v0.1.3 test release and tag (`gh release delete v0.1.3 --cleanup-tag --repo cuinnfey/choir-practice`), or the teacher would be offered the test version. Then tell her about updates.
