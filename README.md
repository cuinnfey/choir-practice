# Choir Practice

A small local app that pulls a song apart and makes practice tracks for a choir: **without the singers**, **singers louder**, **one section on repeat**, **slower without changing the key**, and **a different key without changing the speed**. A non-technical teacher uses it in a web page with big buttons. Everything runs on the Mac. Nothing is uploaded unless the owner switches on an online option and the teacher agrees for that song.

![The app, top of the page](docs/demo/ui_top.png)

**Status: milestone 1.** The whole practice-track workflow works and is tested on synthetic audio. The real splitting model (HTDemucs) was run once on a 30-second synthetic clip. **Musical quality on real songs has not been judged**, because no real song was available. See [the report](docs/results/milestone1_report.md) for every number and every "not run".

## Try it (about 2 minutes)

```
cd choir-practice
./start.sh          # opens http://localhost:8765 ; Control-C to stop
```

`start.sh` uses the private `.venv` folder if it exists, otherwise any `python3` that has numpy, otherwise it creates `.venv` and installs numpy (about 15 MB). Click **Try the demo song**. Run the tests with `PYTHONPATH=. python3 -m unittest discover -s tests`. A [60-second demo script](docs/demo_script.md) and a [one-page guide for the teacher](docs/teacher_guide.md) are in `docs/`.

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
- The real model works in 60-second chunks with a 2-second cross-fade and refuses to start if less than 3 GB of memory is free. It reached **1.67 GB** on a 30-second clip on this 16 GB MacBook. Longer songs and the 8 GB mini are **not measured**. Details: [memory and disk](docs/memory_and_disk.md).

## Choices and why

- **Key and speed use plain NumPy, no audio library.** None of librosa, Rubber Band, sox or ffmpeg is installed on the target, and each is a large or non-Python install. The cost: drums get slightly soft, and shifts beyond about ±6 steps sound rougher. Upgrade path is Rubber Band.
- **MP3 export is not offered.** macOS has no MP3 encoder built in, and adding one means a new install. WAV and M4A (made with the built-in `afconvert`) work.
- **Standard library web server, no framework.** One less thing to install; listens on 127.0.0.1 only, rejects other Host names, and needs a custom header on every POST.
- **Separator providers.** Local: `mock`, `htdemucs` (default), `htdemucs_ft` (same adapter, about 4x slower, not run), `roformer` (empty slot). Online: Replicate and LALAL.AI adapters written from their public docs, **never called**. See [providers](docs/providers.md) for prices, terms and links. OpenRouter is not a separator.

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

1. The owner supplies one real 30-second song clip (rights-cleared); judge the HTDemucs result by ear and with a teacher.
2. Measure the real model on the actual Mac mini (8 GB) and on longer songs.
3. Try `htdemucs_ft` and a RoFormer model on the same clip with `python -m choir_practice.compare`.
4. Only if wanted: switch on one online provider with a tiny spend cap, then measure it.
5. Later stretch: transcription with confidence labels.

Licence of this repo's code: none chosen yet (owner's call). Model weights have their own licence, **not checked yet**.
