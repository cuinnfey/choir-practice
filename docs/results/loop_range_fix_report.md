# Report: whole-song range fix, updater, "Make all practice tracks", lit preset buttons (v0.1.2)

Built from commit `fea1214` (the reports were committed after it). Local commits only. Nothing pushed, no tags changed (`v0.1.0` and `v0.1.1` are untouched), no GitHub call.

## 1. The bug and its cause

The owner's 2:29 song got an end time of 2:30, and the app refused its own default.

Chain: the page shows a time with `fmt()` and reads the box back with `parse()`; the engine then checks the range.

| Step | File and line (before the fix) | What happened |
|---|---|---|
| Show the length | `choir_practice/static/index.html:138` `function fmt(s){ s=Math.round(s); ...` | `Math.round` rounds **up** from .5. A 149.6 s song shows as `2:30`. |
| Fill the default end | `index.html` `buildSong()` and the `#whole` button: `$("#to").value = fmt(song.seconds)` | The box holds `2:30`, not the real end. |
| Send it | `body()`: `parse($("#to").value)` | Sends 150.0 s. |
| Refuse it | `choir_practice/export.py:40` `end_s > total_s + 0.01` | 150.0 > 149.6 + 0.01, so the song is rejected. |

The same rounding also hit section buttons (`fmt(x.end)`) and the "Open: ... long" line. Rounding **down** by accident was also wrong: a 59.4 s song (shown 0:59) lost 0.4 s of its end.
Second cause, smaller: `export.py:86` used `int(end_s * SR)`, which can drop 1 sample (float error).

## 2. The fix

- `index.html`: `fmt()` now rounds **down** (display never later than the real time). New `setT`/`getT` keep the exact value behind a box. If the teacher does not edit the box, the exact value is sent (default end = true duration, start 0). If she types, her text is parsed as before.
- `export.py` `_validate()`: an end up to 1 s past the song is clamped to the song end. Further past gives: `That is after the end of the song. The song is 2:29.` (same message for a start after the end). `clock()` rounds down too.
- `export.py` sample counts use `round()` and are capped at the real frame count.
- Loop start, section ends and the tempo-stretched and key-changed exports use the same functions; their lengths are tested below.

## 3. Before and after, per length (`scripts/range_check.py`, which runs the page's real `fmt/parse/setT/getT` in node and the engine check)

| Song length (s) | Before: shown / sent / result | After: shown / sent / result |
|---|---|---|
| 59.4 | 0:59 / 59 / ok (0.4 s cut off) | 0:59 / 59.4 / ok, end = song |
| 59.6 | 1:00 / 60 / **REJECTED** | 0:59 / 59.6 / ok |
| 60.0 | 1:00 / 60 / ok | 1:00 / 60 / ok |
| 149.0 | 2:29 / 149 / ok | 2:29 / 149 / ok |
| 149.4 | 2:29 / 149 / ok (0.4 s cut off) | 2:29 / 149.4 / ok |
| 149.5 | 2:30 / 150 / **REJECTED** | 2:29 / 149.5 / ok |
| 149.6 | 2:30 / 150 / **REJECTED** | 2:29 / 149.6 / ok |
| 149.9 | 2:30 / 150 / **REJECTED** | 2:29 / 149.9 / ok |
| 150.0 | 2:30 / 150 / ok | 2:30 / 150 / ok |
| 3599.6 | 60:00 / 3600 / **REJECTED** | 59:59 / 3599.6 / ok |

## 4. Tests

`tests/test_range_rounding.py` (10 tests): default end equals the song for all ten lengths; a rounded-up end is clamped, not rejected; end within 1 sample accepted; the display is never later than the song; far-past end and late loop start give the plain message; whole-song exports (59.4, 59.6, 149.5, 149.9 s generated clips) are within 1 sample of the song; an end of 150 on a 149.6 s song exports the whole song; tempo (0.5, 0.85) and key (+2, -2) exports have the expected length.
Whole suite: `.venv/bin/python -m unittest discover -s tests` = **124 tests, OK (2 skipped: the real-model ones)**.

## 5. Other things done in this item

| Item | Result | Details |
|---|---|---|
| Updater | built and tested end to end | `docs/results/updater_report.md` |
| "Make all practice tracks" | built, unit-tested, smoke-tested | 8 files per song into `Music/Choir Practice/<song>/`, one at a time, `Saving 3 of 8`, Cancel deletes the file being written, no overwrite (` (2)`), disk-full message. `tests/test_export_all.py` (14 tests), `scripts/smoke_app.py` makes all 8 files through the real engine. |
| Lit preset buttons | built, unit-tested, **looked at in a real browser** | `tests/test_preset_lit.py` (8 tests) runs the page's `activePreset()` in node with the real presets. Also driven in Chromium against the real engine: lit after open (Everything), after click (Singers louder), cleared with "Custom mix" after a slider move, relit when the slider returns, nothing lit during Make all, restored after. Colours: white on `#123f87` is above 4.5:1 (tested). aria-pressed follows the lit state. |
| Bug found on the way | fixed | Saved files had a stray ` - song` at the end of the name (`_safe("")` returns "song"; `server.py` export). Test added. |

## 6. Build and checks (final dmg, commit fea1214)

- `dist/ChoirPractice-0.1.2-arm64.dmg`: 139,417,904 bytes (133 MB)
- SHA-256: `39a4435be2362c77834626ebdfd369432780901fd7d04a54a23836241b3d3eee` (`dist/SHA256SUMS.txt`; `shasum -a 256 -c` says OK)
- `hdiutil verify`: valid. `codesign --verify --deep --strict`: ok, ad-hoc signature, identifier `app.choirpractice.mac`. `lipo -archs`: arm64 for the window and the engine. Version 0.1.2 in Info.plist and BUILD_INFO. Build checks passed (minimum macOS 13.0, no personal paths).
- Smoke test (`scripts/smoke_app.py`, fresh HOME, `env -i`, generated 30 s clip, model from the app's own folder): **PASS**. Split 13.6 s, 8 files from Make all, MP3 and M4A import ok, no outside socket, peak 1,692 MB. (A first run with `--online` also passed and downloaded the model once.)
- Release lines: `docs/release/RELEASE_NOTES_v0.1.2.md`, `docs/release/PUBLISH.md` (normal release, `--latest`, not run).

## 7. Could not test

- **The window itself** (the Swift window, its menu, the real click on the buttons): I did not look at it. The web page was driven in Chromium against the real engine instead, which shows the same page but not the macOS window.
- The real GitHub API, the real Gatekeeper behaviour on a self-downloaded dmg, a Mac with 8 GB, macOS 13 to 25. Details in the updater report.
- Songs from the owner were not used; only generated clips.
