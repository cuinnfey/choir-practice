# Publish release v0.1.3 (owner only; nothing here has been run)

The existing tags `v0.1.0` and `v0.1.1` stay as they are. Do not move or delete them. Version 0.1.2 was never published and has no tag: it only exists as a local build, and it is the starting point for the update test below. Do not tag or publish it.

Version 0.1.3 is a normal release, marked **latest**. **Both `ChoirPractice-0.1.3-arm64.dmg` and `SHA256SUMS.txt` must be attached**, and the dmg name must stay `ChoirPractice-<version>-arm64.dmg`: the in-app updater reads exactly those two files. Do not mark it as pre-release or draft: the app only looks at the latest normal release.

**The in-app updater will offer 0.1.3 to every 0.1.2 install**, and to nobody else (0.1.0 and 0.1.1 have no updater; they install 0.1.3 by hand from the dmg).

**Turn on two-factor sign-in on the GitHub account that owns this repository before you publish.** It is the only protection against someone replacing a release: the app's checksum comes from the same release page, so it only catches a damaged download.

## Step 1: install 0.1.2 on your own Mac first (this is the first real update)

The update path has never run against the real GitHub. Test it once on your own Mac before you tell anyone.

1. Check the old build is the one that was reviewed. The SHA-256 of `dist/ChoirPractice-0.1.2-arm64.dmg` should be `b9087b7837e65c89786fc6d511761d1198c033f2e351a36c800bebaf053c0e4a` (from `docs/results/review_v012_fixes_report.md`). In Terminal, in the repo folder: `shasum -a 256 dist/ChoirPractice-0.1.2-arm64.dmg`
2. Open `dist/ChoirPractice-0.1.2-arm64.dmg` and drag **Choir Practice** into the **Applications** folder (`/Applications`, not Downloads, not the dmg window). Open it once from there (confirm the Gatekeeper warning in System Settings, Privacy & Security, "Open Anyway"). The bottom of the window says **0.1.2**. Quit it with Command and Q.
3. Eject the dmg.

## Step 2: publish v0.1.3

Before you start, check the checksum in Terminal, in the repo folder, one line at a time:

```
cd dist && shasum -a 256 -c SHA256SUMS.txt && cd ..
```

Files to attach are in `dist/`: `ChoirPractice-0.1.3-arm64.dmg`, `SHA256SUMS.txt`, `THIRD_PARTY_NOTICES.md`, `Install on your Mac mini.html`.

Run these in Terminal, in the repo folder, one at a time (the first line pushes all unpushed commits to GitHub):

```
git tag v0.1.3
git push origin main
git push origin v0.1.3
gh release create v0.1.3 \
  dist/ChoirPractice-0.1.3-arm64.dmg \
  dist/SHA256SUMS.txt \
  dist/THIRD_PARTY_NOTICES.md \
  "dist/Install on your Mac mini.html" \
  --repo cuinnfey/choir-practice \
  --title "Choir Practice 0.1.3" \
  --notes-file docs/release/RELEASE_NOTES_v0.1.3.md \
  --latest
```

Run `git fetch` and `git log origin/main..main --oneline` before the push, to see what goes up. GitHub may rename `Install on your Mac mini.html` to `Install.on.your.Mac.mini.html` when it is attached; that is fine.

This is a normal release (not a pre-release), so `https://github.com/cuinnfey/choir-practice/releases/latest` shows it. Add `--draft` if you want to look at it first, but the app cannot see a draft: press Publish on GitHub, then test.

After publishing, open the page in a private browser window and check the `.dmg` downloads and its checksum matches `SHA256SUMS.txt`.

## Step 3: press Check for updates in the 0.1.2 you installed

1. Open **Choir Practice** from `/Applications` (the old 0.1.2). Press **Check for updates** at the bottom of the window. It says a new version is ready. Press **Update**.
2. What to look for:
   - The app downloads, closes and opens again by itself. The bottom of the window says **0.1.3**.
   - No second Gatekeeper warning appears.
   - Open a song: the progress bar says **Step 1 of 2** and **Step 2 of 2** (the first time it downloads 204 MB more; the 80 MB one is already on this Mac if you ran 0.1.2 with a song). The new buttons **Only the main voice** and **Only the backing voices** show up.
   - No hidden backup is left: `ls -a /Applications | grep -i "choir"` shows only `Choir Practice.app` (no `.Choir Practice.previous.app`, no `.update.app`).
   - The log has the lines "swapped ..." and "new app started; old backup removed": `cat "$HOME/Library/Logs/Choir Practice/update.log"`
3. If it fails, the log says why. If the new app would not start, the old version comes back by itself and shows "The update did not work, so I put your old version back."
4. If the update does not work and you want to try again: delete the release and its tag with `gh release delete v0.1.3 --cleanup-tag --repo cuinnfey/choir-practice`. Then tell me; do not re-use the tag with a different file.

## Then tell the teacher

Send her the link to the release page. She installs 0.1.3 by hand (the install guide has big-print steps). Later releases reach her through **Check for updates**.

## Build it again (only if you change the code)

```
VERSION=0.1.3 ./scripts/build_app.sh
```

The script rewrites `dist/SHA256SUMS.txt` with the one new dmg. It downloads Python and the build packages from the internet, and needs 25 GB free.
