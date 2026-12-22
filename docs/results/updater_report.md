# Report: in-app updater (v0.1.2)

## What the teacher sees
- A **Check for updates** button at the bottom of the window, and a quiet check about 4 seconds after start, at most once a day, never blocking (the check runs in the background; offline is silent).
- If a newer version exists: "A new version is ready. Update now?" with **Update** and **Not now**. If the app is not in /Applications, the message names the folder and still updates there.
- Update: progress bar and the usual Cancel button, then "The new version is ready. Choir Practice will close and open again by itself."

## How it works
| Step | Where | What |
|---|---|---|
| Version | `packaging/ChoirPractice.swift` | The window program tells the engine its version and path (`CHOIR_APP_VERSION`, `CHOIR_APP_PATH`). |
| Check | `choir_practice/updater.py` `check()` | Reads `https://api.github.com/repos/cuinnfey/choir-practice/releases/latest` (no sign-in). Newer if the number is higher; `0.1.2` beats `0.1.2-test`. A release without a `.dmg` and `SHA256SUMS.txt` is not offered. |
| Download | `updater.download()` | The engine downloads the .dmg itself (no browser, so no quarantine flag), only from https `github.com` / `githubusercontent.com`. A stopped, short or cancelled download leaves no file. |
| Verify | `updater.sha_for()` | SHA-256 of the dmg must equal its line in the release's `SHA256SUMS.txt`, else: "...did not match its checksum, so I threw it away. Nothing was changed." The dmg is never mounted in that case. |
| Stage | `updater.stage()` | Mounts the dmg read-only, copies the app next to the installed one under a hidden temp name (`.Choir Practice.update.app`), runs `codesign --verify --deep --strict`, checks bundle id and version, unmounts. The installed app is not touched. |
| Swap | `packaging/update_swap.sh` (run from a temp copy by the window program, which then quits) | Waits for the old app to quit, moves the old app to `.Choir Practice.previous.app`, moves the new one in, opens it. If a move fails, the old app is put back. Log: `~/Library/Logs/Choir Practice/update.log`. |
| Clean up | `removeOldBackup()` in the window program | When the new app's engine has started once, the hidden backup is deleted. If the new app never starts, the backup stays next to it. |

Failure paths: no write permission gives "I cannot change Choir Practice where it is now (folder). Please get the new version from ...releases/latest and drag it over the old one yourself." before anything is downloaded; not enough free space (1.5 GB) says so; offline gives "I could not reach the update page..."; a failed signature check removes the staged copy.

## Sparkle (15 minutes of reading its documentation)
Not clearly compatible, so I wrote the small updater. Reasons found: Sparkle reads its own appcast XML feed, not the GitHub release API; it needs an EdDSA key pair and a signature for every archive; it needs its framework embedded in the app; and its documentation warns that with Library Validation an ad-hoc signed app may not be allowed to load the framework. The app is ad-hoc signed and the releases are plain GitHub releases with `SHA256SUMS.txt`.

## Test-only setting
`CHOIR_UPDATE_URL` replaces the release-list address. It is accepted only if it is `http://127.0.0.1:...` or an https GitHub address; the window program passes it (and `CHOIR_HOME`) to the engine only if it is set in its own environment. `CHOIR_UPDATE_TEST_AUTO=1` makes the window program run the page's check-and-Update code by itself 3 s after the page loads. Neither is ever set by the app.

## Tests
- Unit: `tests/test_updater.py` (23 tests): version compare (numbers not text, test builds, garbage tags), allowed hosts, env override limits, check (newer, same, older, no assets, offline, bad JSON, once-a-day rule, failed check does not use up the day), hash lookup, download (ok, connection lost, short, cancel, wrong host; no file left), stage with fake `hdiutil/ditto/codesign` (good, checksum mismatch never mounted, missing sum entry, bad signature, wrong version inside, download stops, no write permission).
- End to end, real app, no GitHub, no installed app touched: `scripts/updater_e2e.py` with `scripts/fake_release_server.py` (127.0.0.1, own PID, killed at the end). Copies of the final built app in a temp folder, as `0.1.1-test` (installed) and `0.1.2-test` (inside a generated dmg). Result file: `docs/results/updater_e2e_result.json`. Run on the final dmg:
  - Wrong checksum: the app refused with the plain message, stayed `0.1.1-test`, kept running, left no hidden files.
  - Good release: the old app quit, the temp app became `0.1.2-test`, the new app launched and its engine reported `0.1.2-test`, the hidden backup was removed, the log shows the swap, no leftovers. Real `hdiutil`, `ditto` and `codesign` were used.
  - No processes, mounts or temp folders were left (checked).

## Could not test
- The real GitHub API (rate limits, redirects to `objects.githubusercontent.com`), and the real download speed.
- The real Gatekeeper behaviour of a self-downloaded, ad-hoc signed dmg and app on the teacher's Mac. A file downloaded by the app has no quarantine flag, so Gatekeeper should not ask again, but I could not confirm that.
- The real 8 GB Mac and macOS 13 to 25.
- The click on the real **Update** button in the window (the test runs the page's own code through the window program instead). Update while a song is being split is blocked by the existing "still busy" rule; not tested in the window.
- Writing into `/Applications` (the test app lives in a temp folder).

## One-time effect
Versions before 0.1.2 have no updater. She needs **one last manual install of 0.1.2**. After that, new releases reach her through **Check for updates**. Keep the dmg name `ChoirPractice-<version>-arm64.dmg`, attach `SHA256SUMS.txt`, and publish a normal (not pre-release, not draft) release.

## Network note
The app now also contacts GitHub: one read of the public release list about once a day, and the download after she presses Update. Nothing about her or her songs is sent. The guide, README and release notes say so.
