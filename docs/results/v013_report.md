# v0.1.3 report: the main voice / backing voices split is now the default

Nothing is pushed, tagged or published. All commits are local, with the GitHub no-reply address.

## The build

| | |
|---|---|
| File | `dist/ChoirPractice-0.1.3-arm64.dmg`, 139,363,607 bytes (133 MB; v0.1.2 was 140,081,738) |
| SHA-256 | `ce781b1c67f6bb30b60b54d18d3f59824dff4ec4f08c67a49811a3312dbeafc5` (`dist/SHA256SUMS.txt`, lists only this dmg) |
| Built from commit | `d188c6b` (`BUILD_INFO.txt` in the app). Later commits only add this report and a result file; nothing inside the app changed. |
| Minimum macOS | 13.0, arm64 only |

## What changed

1. **Both steps in one go for every new song.** HTDemucs, then the main/backing split. One bar. Messages: "Step 1 of 2: splitting the band from the singers" and "Step 2 of 2: splitting the main voice from the backing voices". The tick box, the later-step button and the "off by default" text are gone. The presets and sliders for main and backing voices are shown for every song that has the split. The old presets still work. The demo song has no vocals model run, so it has no main/backing parts (unchanged).
2. **First-use downloads.** Both models download on first use (80 MB and 204 MB, hash-checked, plain message, Cancel). If the second one fails (offline, disk, Cancel, too little memory, any crash), the song still opens with the normal split, a plain note says the main/backing split was skipped, and the next new song tries again. The app is never blocked by it. Cancel during step 2 keeps the song; Cancel during step 1 still stops everything.
3. **Old songs.** A song that has only the vocals stem gets a one-time question on the page: "Split the main voice from the backing voices for this song?" (Yes / No thanks; `voice_asked` is saved in `meta.json`). The code path `POST /api/voices` is kept. Checked in a real browser with a made-up old song: the box shows, no tick box exists.
4. **Device and memory (see the finding below).** Step 2 uses the Apple GPU only if at least 6.5 GB is free; otherwise it uses the CPU and says so ("Your Mac is short of free memory, so I use the slower processor ... about N minutes"). If there is no GPU, or the GPU fails on the first piece, the message says that instead. Step 1's memory gate went from 2.0 to 2.5 GB free (measured peak 2.2 GB). Below the gate the app refuses with the existing plain message.
5. **HTDemucs last-piece fix** (`separators.py`). A last piece shorter than the 2 s cross-fade is folded into the one before, as the new step does. New test `test_last_piece_shorter_than_the_cross_fade` uses song lengths with a tail of 0, 0.01, 0.5, 1.5, 2.0, 2.01 and 3 s; it fails on the old code (error 0.298 at a 0.01 s tail) and passes now.
6. **Make all practice tracks** writes 12 files for a split song (the built app wrote 12; an old song still gets 8).
7. Docs: teacher guide (html and md), README, `THIRD_PARTY_NOTICES.md` (karaoke model: Hugging Face card declares GPL-3.0 and nothing else, downloaded by the user's Mac on first use, personal use, not bundled, lawyer has not reviewed it, model code written from MIT sources), install page, `docs/release/RELEASE_NOTES_v0.1.3.md`, `docs/release/PUBLISH.md` (normal release marked latest, dmg and `SHA256SUMS.txt` attached, exact Terminal lines, the updater offers it to v0.1.2 installs, and the first-real-update test: install v0.1.2 into `/Applications` first, publish v0.1.3, press Check for updates, what to look for).
8. Small extras: the engine reads `CHOIR_VOICE_DEVICE=cpu|mps` (only for measuring and tests), and `meta.json` records `voice_device` and `voice_seconds`.

## Finding: the shipped torch is slower and hungrier on the Apple GPU

The earlier harmony report measured step 2 with torch 2.16 (0.35 times the song length, 2.0 GB). The app ships torch 2.10 (the only version built for macOS 11 and newer). Measured in the built app, step 2 on the GPU is 0.77 times the song length and peaks at **4.98 GB**; on the CPU it is 0.82 to 0.84 times and peaks at 1.9 GB. So the GPU is only about 10% faster for 2.6 times the memory. I kept the owner's rule (GPU when it can) but made it depend on free memory. On this 16 GB Mac, free memory was often under 6.5 GB when step 2 began, so the CPU was usually chosen. Recommendation: consider making the CPU the default.

## Numbers, measured in the built app

A generated 4-minute clip (240 s of made-up tones, not a real song), 16 GB Apple-silicon Mac, models already downloaded, `nice -n 15`, memory footprint = what Activity Monitor calls Memory (includes GPU memory).

| Run | Total | Step 1 | Step 2 | Peak memory footprint |
|---|---|---|---|---|
| Final dmg, default choice (CPU chosen: low free memory) | **288.0 s** (1.20 times) | about 91 s (0.38) | 196.5 s (0.82), CPU | step 1 2.16 GB, step 2 1.89 GB |
| Previous build, same engine code, step 2 forced to the GPU | 281.3 s (1.17) | 97.5 s | 184.0 s (0.77), GPU | **4.98 GB** (engine lifetime peak, from macOS) |
| Previous build, CPU chosen | 304.5 s (1.27) | 102 s | 202.6 s | 2.36 GB |

- First run with an empty home on the real Hugging Face sources (previous build, 240 s clip): 271.9 s including both downloads. Final dmg, empty home, 30 s clip: PASS in 44.3 s, messages in order: song-splitting model download, Step 1, main-voice model download, Step 2.
- The page's first guess is 1.3 times the song length (1.5 times without the GPU path). A 4-minute song took 4.7 to 5.1 minutes.
- Add-back check: the smoke test passes through the same `check_sum` (main + backing within 1% of the vocals) on every run.
- Not measured on the 8 GB mini. Projection: step 1 peaks at 2.2 GB and step 2 on the CPU at 1.9 GB, one after the other, so a Mac with about 2.5 GB free should manage. The GPU path would not be chosen there.

## Checks run

| Check | Result |
|---|---|
| `.venv/bin/python -m unittest discover -s tests` | 184 tests OK, 2 skipped (was 173 + 2) |
| Smoke test, fresh HOME, `env -i`, first run online, real Hugging Face | PASS (both downloads, "First time only" messages, 12 files, m4a and mp3 import, no leftover processes) |
| Smoke test, cached models, final dmg, 240 s | PASS, no non-loopback socket seen (the network sandbox was not available here, sockets were watched with lsof) |
| `scripts/updater_e2e.py` with the built app (`docs/results/updater_e2e_result_v013.json`) | badsum refused; good swap and restart, backup removed; **badstart rolled back** with the notice "The update did not work, so I put your old version back." |
| `hdiutil verify` | VALID |
| `codesign --verify --deep --strict` (copy from the mounted dmg) | passes (ad-hoc) |
| `lipo -archs` | arm64 (window program and engine) |
| `shasum -a 256 -c dist/SHA256SUMS.txt` | OK |
| No personal paths | the build's check passed; grep of the app copy for the user name found nothing |
| `update_swap.sh` in the app vs `packaging/` | identical |
| Page JavaScript | parses (`node --check`); page loaded in a browser |

## How the whole pipeline works, in plain words

1. **Step 1: HTDemucs.** The song is turned into a picture of frequencies over time. A network looks at the picture and predicts which part of each frequency at each moment belongs to drums, bass, other instruments or vocals. Result: four parts. It works in 60-second pieces with a 2-second cross-fade.
2. **Step 2: a band-split RoFormer.** Only the vocals part goes in. A RoFormer is a transformer. It cuts the spectrum into frequency bands, then looks across time and across bands to see what belongs together. This model was trained to predict the **main voice**. The **backing voices are the vocals minus the main voice**.
3. **Small pieces.** Step 2 works in 4-second pieces with a 2-second cross-fade, written to disk as it goes, so memory stays small.
4. **Device.** It runs on the Apple GPU when there is memory for it, otherwise on the CPU.
5. **Add-back check.** After writing, the app reads main, backing and vocals back and checks that main plus backing equals the vocals within 1%. If not, it keeps nothing. In the earlier real-song runs the difference was 0.006% to 0.009%, only 16-bit rounding.
6. **Nothing half-done.** Results go to a hidden folder and are moved in only at the end. If step 2 fails, the stem list is not changed.

## Risks

- **Thick harmonies leak:** some of the main voice stays in the backing voices.
- **Doubled leads or unison** cannot be told apart by the model.
- **Song-B-like cases:** when the main voice is quiet next to the others, the model may return almost no main voice (song B's main-voice file was mostly near silent in the earlier report). This release has not changed that.
- The 204 MB model's licence is declared GPL-3.0 and nothing else; a lawyer has not reviewed it. If Hugging Face changes or removes it, step 2 is skipped with a note.
- The GPU path peaks near 5 GB; it is only chosen with 6.5 GB free, but that threshold is a judgement from one Mac.
- The first real update has never run against GitHub. The owner's test is in `PUBLISH.md`.

## Not tested

- The real window (alerts, the new page prompt inside the window program). The page was seen only in a normal browser.
- macOS 13 to 25 (only macOS 26).
- The 8 GB mini (speed, memory, GPU choice).
- Real songs through the v0.1.3 build (the clip is generated tones; the private test songs were not used in this release). Quality by ear was not judged in this round; the owner heard the split earlier and approved it.
- Cancel pressed during the real model in step 2 (tested with the fake model only).
- Cloud providers with step 2 (same code path, not run).
- The in-app update against real GitHub.
