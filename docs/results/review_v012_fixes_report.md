# Fixes for the independent review of v0.1.2

Review: `docs/results/review_v012.md`. Version stays 0.1.2 (not published). The dmg was rebuilt from commit `e891b4a`; later commits only add this report.

## Every reviewer item

| Item | Status | What was done / why |
|---|---|---|
| M1 real update never run | Owner's test | Cannot be done here. `docs/release/PUBLISH.md` now has the section "Test the update on your own Mac before telling her about it" with exact steps and the v0.1.3 build commands (`VERSION=0.1.3 ./scripts/build_app.sh`, no code edit). |
| M2 new app that will not start | Fixed | `packaging/update_swap.sh` launches the new app, waits up to 60 s for the `started` marker (written by the engine after the page loaded and `/api/state` answered, via `POST /api/started`). No marker: it kills the new app, moves the backup back, relaunches the old app, logs it and writes the notice "The update did not work, so I put your old version back.", which the old app's page shows once. The backup is deleted only after the marker. At engine start, a backup is removed if a newer marker exists, or if it is a day old. The window no longer deletes it at `PORT=`. Guide has the recovery sentence (html and md). Proven in the e2e (below). |
| S1 stolen release account | Owner's job, documented | PUBLISH.md: turn on two-factor sign-in before publishing. Release notes say the check protects against damage, not against a tampered release. No signing key added. |
| S2 redirects and sums URL | Fixed | `updater._get` checks the first address and the final address after redirects against the allow-list, and refuses https ending on http. The sums URL goes through the same check. |
| S3 backup cannot be removed | Fixed | Swap script checks `[ -e "$BAK" ]` after `rm`, logs "nothing changed", reopens the old app. Test uses an immutable file. |
| S4 future last-check time | Fixed | Counts as expired. |
| S5 long names | Fixed | `fit_name`: song part 80 characters, whole name 185 bytes at most (with extension and " (99)" below 200). Tests with 300 ASCII and 200 CJK characters, long label and section. |
| S6 `..` and leading dots | Fixed | `_safe` strips leading dots. `..` gives "song", `.x` gives "x". The upload temp file keeps its extension. |
| S7 teacher_guide.md | Fixed | Now names the daily GitHub check like the html guide. |
| S8 swap script cannot start | Fixed in code, not run | Swift shows "I could not install the update." Window not run. |
| S9 keyboard focus | Fixed in code | Focus returns to the same row and button after the redraw. Checked by reading the code and a string test only; no browser run. |
| N1 capital V | Fixed | `V0.1.3` accepted. Four-part tags: not changed. |
| N2 two dmgs | Fixed | Picks `ChoirPractice-<release version>-arm64.dmg`. |
| N3 files missing | Fixed | Page says "I could not find the new version's files yet. Please try again later." |
| N4 staged app trusted by existing | Not fixed | Closed in practice (reviewer's words). |
| N5 power loss | Not fixed | Reviewer: no fix needed. |
| N6 Downloads, dmg, translocated | Fixed | "Please drag Choir Practice into the Applications folder first." Symlinked app not handled. |
| N7 free-space volume | Not fixed | Same disk on a normal Mac. |
| N8 Make all details | Not fixed | Not in the brief. |
| N9 times | Fixed (small ones) | `1:75` refused with a plain message; "too short" says half a second. NaN from a hand-made request not handled. |
| N10 lit button opacity | Fixed | Stays at full opacity while disabled. |
| N11 PUBLISH.md notes | Partly | Two-factor line added. The other points (10 unpushed commits, GitHub renames the install file) are not edited. |

## Tests

| Run | Result |
|---|---|
| `.venv/bin/python -m unittest discover -s tests` | 153 tests, OK, 2 skipped (run before the rebuild; code unchanged since) |
| New file `tests/test_review_v012_fixes.py` | 29 tests: S2 to S6, S4, S9, N1 to N3, N6, N9, N10, marker and backup clean-up, server notice, and the swap script run with a stubbed `open` (started: backup removed; never started: rolled back with notice; backup not removable: nothing changed) |
| `scripts/updater_e2e.py` with the built app | badsum: refused, stays 0.1.1-test, no leftover. good: swapped to 0.1.2-test, new engine runs, backup gone, no hidden leftovers. **badstart (new)**: the new version is signed fine but its program exits at start. The old app quit, the swap was logged, after 20 s (test wait; default is 60) "putting the old version back", then the old 0.1.1-test engine ran again, installed version 0.1.1-test, no leftover hidden folders, notice file written. |
| Smoke (`scripts/smoke_app.py`, fresh HOME, `env -i`, 30 s clip) | `--online` first run: PASS (model downloaded once). Offline run with that home: PASS, no outside socket, peak 1,693 MB, Make all wrote 8 files. |
| `hdiutil verify` | VALID |
| `codesign --verify --deep --strict` (copy from the mounted dmg) | passes |
| `lipo -archs` | arm64 |
| `shasum -a 256 -c dist/SHA256SUMS.txt` | OK |
| Build's no-personal-path check | passed ("no personal paths in the app's text files"); minimum macOS 13.0 |
| `Resources/update_swap.sh` in the app vs `packaging/` | identical |

## New build

- `dist/ChoirPractice-0.1.2-arm64.dmg`, 140,081,738 bytes (134 MB)
- SHA-256: `b9087b7837e65c89786fc6d511761d1198c033f2e351a36c800bebaf053c0e4a` (`dist/SHA256SUMS.txt`)
- Built from commit `e891b4a`. Commits: `26ccdba`, `cfe5f23`, the e2e commit, and the docs commit `e891b4a`; this report is committed after.

## Not tested

- The real window: the Swift change (alert, backup removal removed) was compiled by the build but never seen on screen. The rollback notice shown by the page (JS alert) was not seen either.
- Real GitHub, real Gatekeeper, `/Applications`, the real Update click (M1).
- macOS 13 to 25, an 8 GB Mac.
- The default 60 s wait (the e2e used 20 s through `CHOIR_SWAP_WAIT`; unit tests used 1 to 2 s).
- A new app that starts but is broken after the page loads (the marker would already exist).
