# Choir Practice

A Mac app that turns a song you own into practice tracks for a choir: take the singers out, make them louder, repeat one section, change the speed without changing the key, or change the key without changing the speed. It is made for a choir teacher who is not technical, and it runs only on her own Mac.

```mermaid
flowchart LR
  A[Song in<br/>MP3, M4A or WAV] --> B[Split into 4 parts<br/>vocals, drums, bass, other]
  B --> C[Mixer<br/>volume, loop, key, tempo]
  C --> D[Export<br/>WAV or M4A to Music]
```

![The app, top of the page](docs/demo/ui_top.png)

Demo video: coming soon.

## Results (honest, with limits)

| What | Result | Limit |
|---|---|---|
| Split time, real songs | 63.6 s for a 241.3 s song, 68.4 s for a 261.9 s song (about 0.26 times the song length) | Owner's MacBook Pro 16 GB, two songs |
| Peak memory while splitting | 1,998 MB and 1,974 MB | Same machine, same two songs |
| How it sounds | The owner listened to both songs and said they sound decent | Owner's ear, informal. No listening test |
| 8 GB Mac mini speed | Not measured | The mini is the target Mac |
| macOS 13 minimum | Built for macOS 13 | Never run on macOS 13 to 25. Tested only on macOS 26 |

Details: [real song run](docs/results/real_song_run.md), [packaging report](docs/results/packaging_report.md), [minimum macOS report](docs/results/min_macos_report.md).

**Not built yet: sheet music.** The app does not make sheet music or MIDI. It is planned after the first app works on a real Mac mini. The four parts are vocals as one blob, drums, bass and other. There is no soprano, alto, tenor, bass split.

**Licence and the built app.** The code is MIT licensed ([LICENSE](LICENSE)). The model weights are not in the app and not in this repo: the user's Mac downloads them from Hugging Face on first use. They have no licence granted, so the app is for personal practice use only. Licences of everything inside the app are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

More: [known failure cases](docs/failure-cases.md), [next steps](docs/next-steps.md), [demo script](docs/demo-script.md).

**What it is:** a Mac app that turns a song you own into choir practice tracks: take the singers out, make them louder, repeat one part, go slower without changing the key, or change the key without changing the speed. It runs on the teacher's own Mac. It needs the internet once, for the model download (about 80 MB, first use only); after that it works without the internet. No other outside connection was seen in tests. It is for personal practice use.

**Who it is for:** a choir teacher who is not technical. She downloads one file, double-clicks, drops in a song, waits a few minutes, and gets her tracks in Music, in "Choir Practice". She never opens Terminal.

**How it works:** a small window (Swift) around a local web page, driven by Python and Meta's open HTDemucs model (80 MB, bundled). Packaged as `ChoirPractice.app` and a `.dmg` of about 216 MB (the app is named "Choir Practice" in Applications) for Apple silicon Macs, **built for macOS 13 (Ventura) or newer**, but it has **never been run on macOS 13 to 25** (tested only on macOS 26). **Intel Macs are not supported.**

**Honest limits**
- The singers come out as **one blob**. There is **no soprano, alto, tenor, bass split**.
- Quality: the owner listened to **two songs** and said both sound decent (2026-12-22, recorded in [real song run](docs/results/real_song_run.md)). That is one person's ear, no formal listening test.
- Speed and memory were measured on a 16 GB MacBook, **not** on an 8 GB Mac mini yet. A 4-minute song took about 45 seconds to 2 minutes there (the slower time was on a busy computer).
- MP3 and M4A import were tested in the packaged engine with generated 12 s clips (`scripts/smoke_app.py`), not with real songs.
- **Not tested:** Cancel timing in the window, window drag and drop, the real Gatekeeper dialogs, macOS 13 to 25.
- The app is **ad-hoc signed, not notarized** (no paid Apple account), so first launch needs the "Open Anyway" steps.
- No MP3 export.

| Doc | What |
|---|---|
| [Packaging report](docs/results/packaging_report.md) | sizes, build, tests, what is not tested, first-install checklist |
| [Install guide](docs/INSTALL_ON_MAC.html) | big-print guide for the teacher |
| [Release notes](docs/release/RELEASE_NOTES_v0.1.2.md), [publish steps](docs/release/PUBLISH.md) | not published yet |
| [Signing later](docs/SIGNING_LATER.md) | what changes with a US$99/year Apple account |
| [Third-party notices](THIRD_PARTY_NOTICES.md) | licences of everything inside |

## For the teacher
Read the [install guide](docs/INSTALL_ON_MAC.html) and the [one-page guide](docs/teacher_guide.md). The teacher downloads the `.dmg` from the project's GitHub release page (the guide's Part 0 shows how). The app needs the internet once for the model download, and (0.1.2 and later) about once a day for a quiet check for a newer version. **Check for updates** in the window updates the app itself ([how it works and how it was tested](docs/results/updater_report.md)). It is for personal practice use.

## For developers
```
./scripts/build_app.sh            # builds dist/ChoirPractice-<VERSION>-arm64.dmg (set VERSION=0.1.3; the weights are not bundled) (about 2.5 min; needs Python 3.13, Xcode tools, 25 GB free)
.venv/bin/python scripts/smoke_app.py build/stage/ChoirPractice.app 30   # needs KEEP_SCRATCH=1 for the build
PYTHONPATH=. .venv/bin/python -m unittest discover -s tests
./start.sh                        # run from source in a browser
```
Layout: `choir_practice/` (server, separators, mixer, dsp), `packaging/` (window in Swift, engine entry, icon, Info.plist), `scripts/` (build, smoke test, measurements).

**Status: packaged (0.1.2, prepared; not published until the owner runs the lines in docs/release/PUBLISH.md).** The practice-track workflow works, was run on two real songs (the owner said both sound decent; see Honest limits), and is packaged as a Mac app. See [the milestone 1 report](docs/results/milestone1_report.md) and [the real-song run](docs/results/real_song_run.md) for every number.

## Try it (about 2 minutes)

```
cd choir-practice
./start.sh          # opens http://localhost:8765 ; Control-C to stop
```

`start.sh` uses the private `.venv` folder if it exists, otherwise any `python3` that has numpy, otherwise it creates `.venv` and installs numpy (about 15 MB). Click **Try the demo song**. Run the tests with `PYTHONPATH=. python3 -m unittest discover -s tests`. A [60-second demo script](docs/demo-script.md) and a [one-page guide for the teacher](docs/teacher_guide.md) are in `docs/`.

## What it does

| Teacher says | What the app does |
|---|---|
| "Take the singers out" | Mutes the vocals stem, mixes the rest |
| "Make the singers louder" | Singers at 100%, band at 35% (sliders change it) |
| "Repeat bars 17 to 24" | Cuts the song to a start and end time (or a named section) |
| "Slower, but not lower" | Tempo change with pitch kept (phase vocoder) |
| "Up two steps for the altos" | Pitch shift in semitones with speed kept |
| "Give me a file" | Writes WAV or M4A into a folder she picks, named for what is in it, never overwriting |

## How it fits together

```
 song file ──► [ Separator ] ──► stems on disk (vocals, drums, bass, other)
                  │                       │
   mock (demo)    │                       ▼
   HTDemucs  ◄────┤            [ Mixer: mute / solo / volume ]
   RoFormer slot  │                       │  (one block at a time)
   online ones ◄──┘                       ▼
   (guard.py: off by default,    [ Loop: start..end ]
    warning, cost cap,                    ▼
    local fallback, audit log)   [ Key + speed: phase vocoder, chunked ]
                                          ▼
                                 [ Export WAV / M4A ]  ──► your folder
 browser UI (static/index.html) ◄── server.py (127.0.0.1 only) ── jobs + progress
```

Source files, all in `choir_practice/`: `separators.py` (interface, mock, HTDemucs, RoFormer slot), `cloud.py` (online adapters, never called so far), `guard.py` (safety rules), `mixer.py`, `dsp.py` (key and speed), `export.py`, `server.py`, `compare.py` (side-by-side comparison), `synth.py` (made-up test song), `audio.py` (WAV in blocks).

## Design for a cheap Mac mini (8 GB)

- Audio is read, mixed, changed and written **a block at a time**. A whole song's stems are never held in memory twice. Measured peak for the mock pipeline on a 4-minute song: **381 MB** ([numbers](docs/results/memory_mock.json)).
- The real model works in 60-second chunks with a 2-second cross-fade and asks the teacher to close other apps if less than 2.0 GB of memory is free. It reached **1.67 GB** on a 30-second clip on this 16 GB MacBook. Longer songs and the 8 GB mini are **not measured**. Details: [memory and disk](docs/memory_and_disk.md).

## Real song results

HTDemucs was run on two real songs (private test, **song A** and **song B**; not in the repo). This MacBook (16 GB, CPU only). Quality: the owner listened and said both sound decent (owner's ear, informal). Full numbers and a listening checklist: [real song run](docs/results/real_song_run.md).

| | Song A | Song B |
|---|---|---|
| Length | 241.3 s | 261.9 s |
| Split time | 63.6 s | 68.4 s |
| Peak memory | 1,998 MB | 1,974 MB |
| Settings | 60 s chunks, 2 s fade, 3 GB free-memory gate (the app now uses 2.0 GB) | same |
| 4 stems on disk | 170 MB | 185 MB |
| Stems add back to input | 33.7 dB, pass | 29.6 dB, **fail** (limit 30 dB) |

Why song B fails: not 16-bit and not clipping (32-bit float gives the same 29.4 dB, and doubles the files). The model leaves some signal out of the four stems. A limiter now keeps key and tempo exports under full scale (peaks were 1.0000 with 5 to 18 full-scale samples; now 0.96, none). Details: [add-back and headroom](docs/results/addback_headroom_fix.md).

Mixer on song A: accompaniment-only, vocals-forward, a 20 s loop, -2 semitones and 0.85x tempo all came out with the right length and 44.1 kHz. Mixes took 0.2 to 3.7 s. Splitting took about 0.26 times the song length. An 8 GB Mac mini is a guess only (about 1.5 to 3 minutes for a 4-minute song if it is 1.5 to 3 times slower); M1/M2 speed is **not measured**.

## Choices and why

- **Key and speed use plain NumPy, no audio library.** None of librosa, Rubber Band, sox or ffmpeg is installed on the target, and each is a large or non-Python install. The cost: drums get slightly soft, and shifts beyond about ±6 steps sound rougher. Upgrade path is Rubber Band.
- **MP3 export is not offered.** macOS has no MP3 encoder built in, and adding one means a new install. WAV and M4A (made with the built-in `afconvert`) work.
- **Standard library web server, no framework.** One less thing to install; listens on 127.0.0.1 only, rejects other Host names, and needs a custom header on every POST.
- **Separator providers.** Local: `mock`, `htdemucs` (default), `htdemucs_ft` (same adapter, about 4x slower, not run), `roformer` (empty slot). Online: Replicate and LALAL.AI adapters written from their public docs, **never called**. See [providers](docs/providers.md) for prices, terms and links. OpenRouter is not a separator.

## Main voice and backing voices (the default since 0.1.3)
Every new song runs two steps in one go: HTDemucs splits the band from the singers (step 1 of 2), then a second model splits the singers into **Main voice** and **Backing voices** (backing = singers minus main voice, so the two add back to the singers' part; step 2 of 2). One progress bar, about 1.3 times the song's length in total on an Apple-silicon Mac (step 2 runs on the CPU; the GPU only with CHOIR_VOICE_DEVICE=mps). It is not perfect: on thick harmonies some main voice stays in the backing, and on some songs the model finds almost no main voice (see `docs/results/harmony_separation_report.md`). The first use downloads two models (about 284 MB, internet needed once, https from Hugging Face only) before step 1 starts. If the second one cannot be fetched or step 2 fails, the song still gets the normal split and the question offers "Yes, split them" to retry that song. Songs made by an older version are asked once whether to split them. How it works: `docs/results/v013_report.md`. The model's page declares GPL-3.0 and nothing else; it is downloaded by your own Mac for personal use, is not made or endorsed by its authors, is not in the dmg, and a lawyer has not reviewed it. Try it from source: see the top of `docs/results/harmony_separation_report.md`.

## Honest limits

- Standard models split a song into **vocals as one blob**, drums, bass and other. They do **not** give soprano, alto, tenor and bass. Splitting SATB harmony out of a mixed choir recording is research-grade and **not promised**.
- Sheet music or MIDI transcription is a later stretch. It would need a correction step and confidence labels. **Not built.**
- Stems of a 3 to 5 minute song are hundreds of MB (measured: about 170 MB for 4 minutes, 4 stems, 16-bit). Exports go to a folder the teacher chooses, inside her home folder.
- Splitting leaves small artifacts ("bleed"). How bad this is on real choir recordings is **not measured**.
- Real-model speed on an M1 or M2 Mac mini is **not measured**.
- The demo song is made of sine waves; the mock splitter only returns its known parts and refuses real songs.

## Failure cases (tested)

Section end before start, too short, past the end of the song; key or speed out of range; every part muted; no song open; exporting outside the home folder; opening a real song with only the mock engine; online mode off, no consent, price unknown or over the cap, key missing, online call fails (falls back to this Mac). Each gives a plain sentence, not a stack trace.

## Next steps

1. Install on the real Mac mini with the owner present; run the first-install checklist in the [packaging report](docs/results/packaging_report.md) (including macOS version, a Wi-Fi-off run and the Gatekeeper dialogs).
2. Measure the real model on the actual Mac mini (8 GB) and on longer songs. Test on one Mac with macOS 13 to 15 if any is available.
3. Try `htdemucs_ft` and a RoFormer model on the same clip with `python -m choir_practice.compare`.
4. Only if wanted: switch on one online provider with a tiny spend cap, then measure it.
5. Later stretch: transcription with confidence labels.

The code in this repo is MIT licensed (see [LICENSE](LICENSE)). The model weights are **not** in this repository and **not** in the app. The app downloads them from Hugging Face on first use. No licence is granted for them (the Demucs README says it is "not clear"), so use the app for personal practice only. Not made or endorsed by the Demucs authors.
