# Review fixes report

Fixes for `docs/results/independent_review.md` (not edited). Code commit `fb0f213`; the dmg was built from it (`Contents/Resources/BUILD_INFO.txt` says so). Date 2026-12-22.

## New dmg
| | |
|---|---|
| File | `dist/ChoirPractice-0.1.0-arm64.dmg` |
| Size | 216,170,436 bytes (about 216 MB; the app on disk is 456 MB) |
| SHA-256 | `538eb83a28edd4b8abb81e02bca7c0ebfab029b68dbcc45a7295fbb925ed3bf4` (in `dist/SHA256SUMS.txt`) |
| `hdiutil verify` | checksum VALID |
| `codesign --verify --deep --strict` | OK on a `ditto` copy of the app from the mounted dmg (ad-hoc signature) |
| `lipo -archs` | `arm64` for `Contents/MacOS/ChoirPractice` and `engine/choir-engine` |
| Minimum macOS (Info.plist) | 13.0 |
| dmg holds | `Choir Practice.app`, `Applications`, `Install on your Mac mini - read me first.html`, `How to use Choir Practice.html` (teacher guide). `dist/` has the same two guides. |
| Build | 151 s. Gates: 45 GB free (needed 25). "no personal paths in the app's text files" passed. |

## Tests run
- Unit tests: `.venv/bin/python -m unittest discover -s tests` gave 59 tests, OK, 2 skipped (46 old + 13 new in `tests/test_review_fixes.py`). Dev venv with torch 2.16, not the shipped torch 2.10.
- Smoke test of the built app (`scripts/smoke_app.py`, `env -i`, fresh HOME, 30 s synthetic clip, real HTDemucs): split in 14.7 s, saved one WAV, **PASS**. Also an MP3 and an M4A (12 s synthetic clips; the MP3 was made with the dev venv's lameenc because `afconvert` cannot write MP3) both imported and split: both `ok`. No leftover processes, no outside socket seen, peak memory 1,700 MB. The host was busy (load about 10), so the time is not a clean number.
- The engine runs without `lameenc` (the smoke test used the app built without it).

## Findings table
Guide rows G1 to G17 are the rows 1 to 17 of the review's guide table.

| Id | Result | What was done / why |
|---|---|---|
| G1 download step | fixed | New "Part 0. Get the file", USB fallback. Address is a blank (below). |
| G2 app name | fixed | Bundle renamed to `Choir Practice.app` (variable `BUNDLE` in `scripts/build_app.sh`). The program file inside stays `ChoirPractice`. Codesign, the engine start and the smoke test pass. The Dock and menu name come from `CFBundleName`, already "Choir Practice". The dmg file is still `ChoirPractice-0.1.0-arm64.dmg` (no spaces in a download name). |
| G3 scary warning | fixed | Reviewer's wording, with a blank for who gave her the file, and the Trash recovery line. |
| G4 button names | fixed | "Click the button that is NOT Move to Trash. It says Done, OK or Cancel." |
| G5 first launch | fixed | Guide says up to one minute, wait. Swift text changed to "The first time this can take a minute." |
| G6 password | fixed | Reviewer's wording, with the phone blank. |
| G7 chip check | fixed | Chip line added to "Before you start". |
| G8 eject | fixed | Step 3 of Part 1: eject arrow, open only from Applications. |
| G9 folder prompt | partly fixed | Wording and the recovery path (System Settings, Privacy & Security, Files and Folders) added, as the reviewer suggested. The path and the prompt text were **not checked on a real Mac**. |
| G10 screenshots | not fixed | Needs screenshots from the mini itself. None can be made here. |
| G11 big button, Listen | fixed | Steps 3 to 5 of Part 3. One-page guide attached as `How to use Choir Practice.html` (hand-written copy of `docs/teacher_guide.md`; change both together). |
| G12 two blue things | fixed | "box with the dotted line" or "the blue button". Same in the teacher guide. |
| G13 Control-click shortcut | fixed | Deleted; one method only. |
| G14 bare addresses | fixed | Paragraph deleted. |
| G15 photo of screen | fixed | "Take a photo of the screen with your phone and send it to ____." |
| G16 older macOS | fixed | "If it does not offer macOS 13, stop and call ..." |
| G17 locked iTunes songs | fixed | One line added. Not tested. |
| Stuck? Call | fixed | Red box near the top. Also "Close Safari and Music first" at the top of Part 3. |
| Claim: ear judged | fixed | Owner's words and date recorded in `real_song_run.md`, labelled owner's ear, two songs, no formal test. README and notes now cite it. The worker's "I cannot listen" line stays (it is about the worker). |
| Claim: 206 MB | fixed | "about 216 MB" in README and notes. |
| Claim: 3 GB gate | fixed | README says 2.0 GB (the table of the old run notes the old 3 GB). |
| Claim: timing | fixed | "about 45 seconds to 2 minutes", with the busy-host note. |
| Claim: next steps stale | fixed | Real-clip step replaced by the mini install checklist and a macOS 13 to 15 test. |
| Claim: works with no internet | fixed | Now "no outside connection was seen in tests" plus a Wi-Fi-off check in the notes and README. **Still to do:** add the Wi-Fi-off step to the first-install checklist in `packaging_report.md` (that older report was not edited). |
| Claim: macOS 13 to 25 | fixed | README says "never been run on macOS 13 to 25". |
| Claim: M4A/MP3 in packaged app | fixed | Tested with synthetic clips (smoke test). Real songs not used. |
| Claim: Cancel timing | fixed | Labelled "not tested" in README and notes. |
| Personal path (`direct_url.json`) | fixed | Deleted in the build; the build also fails if any text file in the app has the user name or project path. Passed. The compressed PyInstaller archive and binaries are **not scanned**. |
| lameenc LGPL | fixed | Excluded from the engine (`--exclude-module`, `.so` removed, licence folder skipped). Confirmed by grep that the app never calls it; the demucs code the app uses never imports it; smoke test passes. Notices updated. |
| Python PSF licence | fixed | `Resources/licenses/python-3.13/LICENSE.txt`. |
| Build hash | fixed | `Resources/BUILD_INFO.txt`, printed in the build output. |
| Owner's name in git, repo licence, weights licence | not fixed | Owner decisions before publishing. `PUBLISH.md` still blocks on them. |
| numpy / OpenBLAS licence text | not fixed | Not opened. |
| C1 partial file on Cancel | fixed | `export_mix` deletes the file it created on any error or Cancel. 3 tests. The "Nothing was saved" message is now true. |
| C2 upload cancel, afconvert | fixed | The page aborts the upload (AbortController). `afconvert` runs through `run_converter`: 10-minute limit, stops on Cancel (import) . 3 tests for the converter. Page abort **not tested in a browser**. |
| C3 short upload | fixed | "The song did not arrive completely"; also files under 1,000 bytes are refused. 2 tests. |
| C4 upload while busy | fixed | Busy is checked before the uploads folder is touched. 1 test. |
| C5 open song erased | fixed | The new song is built in `project.new` and swapped in only when ready. A bad file keeps the open song. 2 tests. |
| C6 disk full | fixed | `ENOSPC` gives "Your Mac ran out of space...". 1 test, plus export cleanup test. |
| C7 60 s timer, log | fixed in code | Swift: 60 s timer shows "It did not start. Please restart your Mac and try again."; engine stderr goes to `~/Library/Logs/Choir Practice/engine.log` (renamed to `.1` at 1 MB). Compiled; **never run in a live window**. |
| C8 confirm on close/quit | fixed in code | Swift asks the engine if a job runs, then shows "Keep working / Close anyway" for the red dot and Cmd-Q. Compiled; **never run in a live window**. Window and Hide menu items not added (NICE). |
| C9 folder box | fixed | Text box removed; the page says "Your tracks are saved in: Music / Choir Practice". The server still accepts a folder inside home (API only; existing test kept). |
| C10 non-object JSON | fixed | Returns "I did not understand that request." 1 test (4 body kinds). |
| C11 long songs | not fixed | NICE; 8-minute song never run. |
| C12 leftover uploads after crash | not fixed | NICE. Upload file is now also deleted when a job ends. |
| Risk 1: macOS 13 to 25 | not fixed | No such machine. Check the mini's macOS version first. |
| Risks 3 and 4 (8 GB, folder prompt) | partly fixed | "Close Safari and Music" at top of Part 3; prompt recovery line. Not run on the mini. |

## Blanks the owner must fill (in `docs/INSTALL_ON_MAC.html`, written `____`)
1. "Stuck? Call ____" (name and phone), near the top.
2. The download address (Part 0, step 2).
3. Who gave her the file (Part 2 warning, "safe if you got it from ____").
4. Who receives the photo of the screen ("If something goes wrong").
The password and old-macOS lines point to blank 1 (no extra blank).

After filling: rebuild with `scripts/build_app.sh` (the guide is copied into the dmg and `dist/` at build time), then recompute `SHA256SUMS.txt` (the script does it).

## Still untested
- macOS 13 to 25 (never run anywhere). `libomp.dylib` is tagged 14.0.
- The real Mac mini (8 GB): speed, memory swap, its macOS version.
- Real Gatekeeper dialogs and the exact Apple wording on macOS 13; the Files and Folders path and the Music prompt.
- The Swift window: first-launch time, the 60 s message, the close/quit confirmation, the engine log file, window drag and drop, Cancel in the window, the page's upload abort.
- Cancel timing during a split (60 s chunks, reasoned only).
- Wi-Fi off run (owner check). Real-song MP3/M4A import (only synthetic clips).
- Songs longer than 4 minutes; unicode and symbol file names in the packaged app.
- Older documents (`packaging_report.md`, `min_macos_report.md`) still show the old dmg size and checksum (206 MiB, `d65b44e0...`). This report holds the new ones.
