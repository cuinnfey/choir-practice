# Review v0.1.3 fixes: report

Answers `docs/results/review_v013.md`. Version stays 0.1.3 and is not published. Local commits only (no push, no tags, no GitHub calls). Test songs are called song A and song B.

## Every reviewer item

| Item | Status | What was done, and why |
|---|---|---|
| M1 retry of a failed or skipped step 2 | Fixed | A failure no longer sets `voice_asked`. The note is stored apart (`voice_note` in meta.json), so the one-time question offers "Yes, split them" again for that song. "No, thanks" still sticks. After a later success the old note is dropped. Notes now say "You can press 'Yes, split them' to try again" and no longer promise "your next song". `teacher_guide.md` and `.html` match. Tests: `test_m1_*`, plus the three changed v0.1.3 failure tests. |
| M2 both models fetched before step 1 | Fixed | `open_upload` checks free space once (25 GB) and downloads both models first, with one bar and the message "First time only: getting the song-splitting models (about 284 MB)...". Step 1 and 2 share the rest of the bar. First model fails (or low disk while it is missing): the song is blocked, as before. Second model fails (or low disk while only it is missing): step 1 runs, the note is added, the retry button shows. Low-disk wording: "There is not enough free space to set up the splitting engine (N GB free, M GB needed). Please free some space and try again." Tests: `test_m2_*`. |
| S1 CPU is the default | Fixed | `pick_device` returns the CPU unless `CHOIR_VOICE_DEVICE=mps` is set. The "short of free memory, so I use the slower processor" message is gone. The page and `ETA_CPU` say about 1.3 times the song length in total. README, guide and release notes updated. Not changed: the `gpufail` and `nogpu` messages still exist for the opt-in GPU. |
| S2 download hosts | Fixed | https only. The first address and every redirect hop (checked before the hop is requested, by a redirect handler) and the final address must be `huggingface.co` or `hf.co` (and sub-domains). HEAD requests on 2026-12-22 (nothing downloaded) showed the pinned files redirect to `us.aws.cdn.hf.co/xet-bridge-us/...` (weights) and the small yaml to a relative path on huggingface.co. http and other hosts are refused with "I will not download from that address". Same rule as the updater (https never ends on http, final host checked); the host list is Hugging Face's, so it lives in `model_download.py`. Tests: a fake opener (http, other host, real CDN) and a real local redirecting server stopped at the first bad hop. The two real downloads in the online smoke run went through the check. |
| S3 main voice not found | Fixed | `check_sum` also measures, per second with singing (above -60 dBFS), whether the main voice is more than 35 dB below the singers' part. If that holds for more than half of those seconds, the files are kept, meta gets `voice_main_quiet`, and the note "The main voice could not be found in this song. Use the backing voices as the singers." is shown. The page hides the three main-voice buttons. Tests: synthetic -48 dB case, a normal split, a silent song. Left as is: "Make all practice tracks" still writes the three main-voice files for such a song. |
| S4 add-back floor | Fixed | Passes when the relative error is under 1% **or** the absolute rms error is under 1e-4. Test with a near-silent stem (fails with the floor off, passes with it on), and a loud wrong sum still fails. |
| S5 two `os.replace` calls not atomic | Not fixed | The reviewer rated it low and asked only for a note. Unchanged. |
| S6 estimate includes the download time | Fixed | The page remembers when the "First time only" download ended and extrapolates only from the progress after it. The first guess (before 10 % of the rest is done) never included it. Checked by a text test only; not watched in a browser. |
| S7 "(For the helper: ...)" text | Fixed | The memory gate prints the numbers to stderr only; the teacher's note has no numbers. Test included. |
| N1 no resume for a broken download | Not fixed | Reviewer's nice-to-have; out of scope. |
| N2 PUBLISH.md step 3 | Fixed | Says the installed app has no models yet and the first song downloads about 284 MB. |
| N3 `self.meta()` may be None | Fixed | `_note_voices` returns quietly when meta.json is unreadable. Test included. |

## Tests

`.venv/bin/python -m unittest discover -s tests`: **204 tests, OK, 2 skipped** (the two skips were already skipped: they need the real model). Before: 184. New file `tests/test_v013_review_fixes.py` (20 tests). `test_v013_default_split.py` and one line of `test_harmony.py` were changed to match the new behaviour. The v0.1.3 server tests now also patch the new download check, so no test downloads anything.

## Build

| Item | Result |
|---|---|
| dmg | `dist/ChoirPractice-0.1.3-arm64.dmg`, **139,147,574 bytes** |
| SHA-256 | `c4c77695f3bad9bdef155af80a47e20d8773fcbbd5d2fbf0c72050ee15ee0c10`, equals `dist/SHA256SUMS.txt` (one line) |
| Built from commit | `c27c540` (BUILD_INFO.txt), version 0.1.3, macOS 13.0 or newer |
| `hdiutil verify` | VALID |
| `codesign --verify --deep --strict` (copy extracted with `ditto`) | passes (ad-hoc) |
| `lipo -archs` of `Contents/MacOS/ChoirPractice` | arm64 (only this binary checked) |
| Owner's user name in the app's text files | none. `/Users/` appears once in the torch licence (a GitHub build path) |
| Notices and teacher guide in `dist/` | identical to the repo copies |

## Smoke tests (`scripts/smoke_app.py`, extracted app, `env -i`, fresh HOME, 20 s generated clip)

- **Online, empty model folders:** PASS. Two real downloads from Hugging Face (about 284 MB). The first message was "First time only: getting the song-splitting models (about 284 MB)..." at 0.5 s, then Reading, Step 1, Step 2 (CPU, 15.4 s). 12 files from Make all, m4a and mp3 import fine, engine exits cleanly. Outside sockets: only Hugging Face / CDN (expected). Peak footprint 2,472 MB.
- **Cached:** PASS. No "First time" message, no outside socket, step 2 on the CPU in 19.9 s, 12 files, peak footprint 2,270 MB.
- **Updater e2e (`scripts/updater_e2e.py`, fake server on 127.0.0.1):** good update swapped, restarted, backup removed; wrong checksum refused; **bad start rolled back** ("The update did not work, so I put your old version back."). Log: `build/scratch/updater_e2e.log` (not committed).

## Real song check, song A (CPU default)

Extracted app copy, `env -i`, fresh HOME, models copied from the developer copies (no download), `nice -n 15`, song uploaded as MP3 with `htdemucs`. Script: `scripts/real_song_check.py`. Disk 35 GB free and 44% memory free before the run.

- State done, no note, stems drums, bass, other, main_voice, backing_voices, step 2 on the **cpu**.
- **Total 285.7 s = 1.18 times the song (241 s).** Step 1 about 88 s, step 2 195.8 s.
- **Peak memory footprint 2,225 MB** (sampled every 0.5 s; equals the engine's lifetime peak).
- No outside socket seen (lsof watch; the macOS network sandbox was not available inside this tool, so this is a watch, not a block).

Per 10 s window against the earlier files (`songA_main_voice.wav`, `songA_backing_voices.wav`, `songA_vocals_original.wav`), same method as the reviewer (correlation of both channels, level in dBFS rms, residual relative to the old file). Windows with real signal only:

| Part | Windows | Whole-file correlation | Median window correlation | Lowest window correlation | Level difference |
|---|---|---|---|---|---|
| Main voice | 22 | 0.9948 | 0.9985 | 0.9656 | -1.28 to +1.19 dB |
| Backing voices | 15 | 0.8267 | 0.8946 | 0.6961 | -21.4 to +18.0 dB |
| Main + backing (= vocals) | 22 | 0.9986 | 0.9992 | 0.9884 | -0.06 to +0.20 dB |

Same picture as the review: the main voice matches the earlier result closely; the backing voices (what is left after taking the main voice from the vocals) differ more in a few windows. I cannot listen, so which backing is better is not judged. Full table: `/Users/cuinnfey/Documents/workplace/choir-practice-samples/out/review2/compare.txt`. The new files are in the same folder (`new_main_voice.wav`, `new_backing_voices.wav`). Nothing from the songs is committed.

## What I could not test

- macOS 13 to 25, an 8 GB Mac, the real window program (alerts, buttons), the page in a browser (the retry button, hidden presets and the estimate are covered by server tests and text checks only), the GPU path (`CHOIR_VOICE_DEVICE=mps`), cancel during the real download, a real network-blocked run (sandbox-exec is not allowed inside this tool), the real GitHub update, song B.
- The real low-disk path (35 GB free here; tested with a fake check).
- A copy of the Hugging Face cache made with symlinks (`cp -R`) was not found by the engine; a copy with real files was. The app's own downloads write real files, so users are not affected. Not investigated further.
- The reviewer's note about `lipo` on every engine library still stands: only the main binary was checked.
