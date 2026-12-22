# Packaging report: Choir Practice as a Mac app

Date: 2026-12-22. Built and tested on a MacBook Pro (Apple silicon, 16 GB, macOS 26.3). Not the teacher's Mac mini.
Built from commit 21aad64 plus the packaging commits (soft limiter from 21aad64 kept). Not pushed, not published.

## Result
| Item | Value |
|---|---|
| App | `ChoirPractice.app`, **arm64 only** (Intel is not supported), needs **macOS 26 or newer** in this first build. **Superseded:** the rebuilt app is built for macOS 13, see `min_macos_report.md` |
| Disk image | `dist/ChoirPractice-0.1.0-arm64.dmg`, **254 to 257 MB** (limit asked: 1.5 GB; GitHub: 2 GB) |
| App size on disk | 624 MB (engine 541 MB, of which torch 459 MB; model weights 80 MB; rest small) |
| SHA-256 | `dist/SHA256SUMS.txt` (last build: f28c2ab15d19...c3d89f; recompute after any rebuild) |
| Also in `dist/` | `THIRD_PARTY_NOTICES.md`, `Install on your Mac mini.html` |
| Signing | ad-hoc (`codesign --sign -`), verified with `codesign --verify --deep --strict`; **not notarized** |
| Build command | `./scripts/build_app.sh` (add `KEEP_SCRATCH=1 REUSE_VENV=1` for quick rebuilds) |
| Build time | 188 s with a fresh build venv (pip install included); 116 to 138 s with the venv reused |

## Packager choice and why
**PyInstaller (the engine) inside a small Swift window app (about 130 lines, WKWebView).**
- py2app: not tried. PyInstaller has ready-made torch handling, and py2app would still need its own window.
- PyInstaller alone (browser UI): the app would have no window, so no Cmd-Q and no clean quit. A teacher would have to close a browser tab and the server would keep running.
- Swift window + PyInstaller engine: a real window, Cmd-Q or the red dot stops everything, a normal Dock icon. The engine is the existing local web server, unchanged in design. Cost: needs Xcode command line tools **to build** (not to run).
- Size is not a problem: torch is CPU-only already (a 125 MB wheel). The dmg is 254 MB, so no first-run download of weights was needed. **HTDemucs weights (80 MB) are bundled**, so it works offline.
- Trimming done: tests, `__pycache__`, torch headers removed; torchvision, torchaudio, tkinter, matplotlib excluded. Not done (risk vs gain): removing `torch/_inductor`, `distributed` (about 20 MB).

## What the teacher sees (all in the window)
Welcome box (4 lines, shown once). A dashed drop box plus "Choose a song from my Mac". A big progress bar with "This takes about N minutes" (first from song length at 0.6 times the length plus 20 s, then from real progress after 20 percent), and a Cancel button (stops at the next 60-second part, up to about a minute on a slow Mac). Tracks are saved to `~/Music/Choir Practice`, with buttons "Show my practice tracks in Finder" and "Show the saved file". Errors are plain sentences with one next step. Only MP3, M4A and WAV are accepted. The 30 dB add-back check is a developer check only and **never blocks the app** (it lives in `compare.py` and the tests).

## Memory gate
Old gate: 3.0 GB "free" (macOS free percentage times installed memory). **New gate: 2.0 GB**, set in `choir_practice/separators.py` as `MIN_FREE_MEM_GB`.
Why 2.0: the measured peak of splitting is about 2.0 GB (two real songs, 60 s chunks: 1,998 and 1,974 MB; this build, 240 s clip: 2,058 MB summed over the engine process tree). "Free" from `memory_pressure` already counts memory macOS can reclaim from caches. 3.0 GB would often refuse on an 8 GB Mac with a browser open. Message: "Your Mac is too busy to split a song right now. Please close other apps (like web browsers and Music), then try again." (the numbers follow in a small line for the helper). **Not tested on an 8 GB Mac**, so 2.0 GB is a reasoned number, not a measured one.

## Tests run
| Test | Result |
|---|---|
| Unit tests, `.venv/bin/python` | 46 run, OK, 2 skipped (5 new: cancel, memory message, folder guard, welcome flag) |
| Engine from a **copied app in a fresh folder**, `env -i HOME=<fresh> PATH=/usr/bin:/bin`, no virtualenv, no dev tools on PATH (`scripts/smoke_app.py`) | PASS. 30 s generated clip: split in 13.8 s, saved a mix to `Music/Choir Practice` in the fresh home. 240 s clip: split in 43.6 s (0.18 times song length). |
| Peak memory (sum of resident memory of engine and children, sampled every 0.5 s) | 30 s clip: 1,615 to 1,780 MB. 240 s clip: **2,058 MB** |
| Network | Run once with the weights lookup broken: the engine **did** try to download from a server. That was a real bug (see below), fixed, then **no non-loopback socket** was seen in 3 later runs (sampled with `lsof` every 0.5 s). A true "no network" sandbox (`sandbox-exec`) was **not possible** here (nested sandbox refuses). |
| Leftover processes | After SIGTERM to the engine: exit code 0, none left. After SIGTERM to the window app (a crash-like quit): the engine exited by itself within 4 s (it watches its parent). |
| Window launch (one launch, `env -i`, fresh HOME) | The window opened and showed the welcome box, progress bar and drop box (screenshot looked right; not kept because it showed the owner's desktop). Engine listened on 127.0.0.1 only. |
| dmg | `hdiutil verify` OK; mounted: app, Applications link, install guide present; `codesign --verify` OK; `lipo` says arm64 only; checksum file verified |
| Gatekeeper simulation | Copy of the app with `xattr -w com.apple.quarantine`: `spctl --assess` says **rejected**, as expected for an unsigned app. This only shows why "Open Anyway" is needed. |

**Bug found and fixed:** `demucs.get_model("htdemucs")` silently falls back to Meta's server when the Hugging Face cache lookup fails. The bundled cache lacked `refs/main`, so the first packaged run downloaded the weights (80 MB) into `~/.cache/torch` of the test home. I also triggered this once by hand in a debug script on this Mac; I **deleted that one file and the empty folders** (`~/.cache/torch` did not exist before). The code now calls `get_model("hf://htdemucs")`, which can never fall back, and the build copies `refs/main`.

## Not tested
- The real **8 GB Mac mini** (M1 or M2): speed, memory, the 2.0 GB gate.
- **Gatekeeper on a really downloaded file**, the real "Open Anyway" screens and wording on the mini. The guide follows Apple's page (below) but I could not see them.
- Cmd-Q from the keyboard, the red dot, the file chooser button and drag-and-drop in the window (I could not drive the window without UI scripting, which is not allowed). The page logic for them is written but only the page load was seen.
- Launching twice, sleep and wake, a song of 8 minutes or more, and a very full disk.
- MP3 and M4A import inside the packaged app (only generated WAV). Import uses macOS `afconvert`, tested before on MP3 in `real_song_run.md`.
- macOS older than 26 (first build only; the rebuild is built for 13, see `min_macos_report.md`).
- A macOS prompt asking for Music-folder access on first save (the guide tells her to click OK).
- A real network block; a signed or notarized build.

## Risks
1. **macOS version.** First build needed 26; the rebuild is built for 13 (see `min_macos_report.md`). Check "About This Mac" first.
2. 8 GB may be tight: the model uses about 2 GB and macOS plus a browser use more. The gate protects, but speed is unknown.
3. Weights licence: the Demucs project is MIT, the weights page names no licence. Owner should confirm before wide sharing (`THIRD_PARTY_NOTICES.md`).
4. `lameenc` (LGPL) is bundled as a separate replaceable file. Noted in the notices.
5. Ad-hoc signed apps can be flagged "damaged" if a browser or chat app strips the signature. Fix: download straight from the GitHub release page in Safari.
6. The Cancel button stops only between 60-second parts.
7. Stems stay in `~/Library/Application Support/Choir Practice` (about 170 MB per 4-minute song) until the next song replaces them.

## Apple's current steps (checked)
Source: Apple Support, "Safely open apps on your Mac", https://support.apple.com/en-us/102445 (fetched 2026-12-22). Steps: try to open the app; open System Settings; click Privacy & Security; scroll down and click **Open Anyway**; confirm with **Open** when the warning returns. The app is then saved as an exception. The guide `docs/INSTALL_ON_MAC.html` uses these steps. If the owner later buys the account: `docs/SIGNING_LATER.md` (commands, not run).

## Checklist for the owner and the teacher's first install
1. On the mini: Apple menu, About This Mac. Write down the chip (M1 or M2), memory (8 GB) and macOS version. It must be **macOS 13 or newer** (see `min_macos_report.md`). If not, update it or tell me.
2. Publish the release: `docs/release/PUBLISH.md` (draft first). Confirm the weights licence line.
3. On the mini, in Safari, open the release page and download `ChoirPractice-0.1.0-arm64.dmg`.
4. Open `Install on your Mac mini.html` (also in the dmg) and follow it to drag the app into Applications and do "Open Anyway".
5. Write down any screen that did not match the guide (a photo of the screen is best).
6. Close other apps. Drop in one song she owns. Note the minutes shown, and the minutes it really took. Note if "Your Mac is too busy" appeared.
7. Press Cancel once during a split. Did it stop within a minute?
8. Save a track. Press "Show my practice tracks in Finder". Did Finder open the folder? Did it ask about the Music folder?
9. Listen to the track. Does it sound decent?
10. Quit with Command and Q. Open Activity Monitor and search "choir": nothing should be listed.
11. Report back: chip and macOS version, minutes for the song (song length too), memory if she watched Activity Monitor, every screen that differed, anything in plain words that confused her.
