# Real song run: HTDemucs on two real songs

Date: 2026-12-22. Machine: MacBook Pro, Apple silicon, 16 GB, macOS 26.3, CPU only. **Not the 8 GB Mac mini.**

Two commercial songs belonging to the owner were used for private testing. They are called **song A** and **song B** here. They are not in the repo, and neither are any stems or exports. All output sits in a folder outside git (`choir-practice-samples/out/`).

**I cannot listen. Nothing here says how the result sounds.** Every check below is a number (length, sample rate, add-back error, time, memory).

## Owner-reported listening result (added 2026-12-22, after this run)
In chat on 2026-12-22 the owner said they listened to both real songs and wrote: "i verified and it sounds decent for both sounds" (the owner said it sounds decent for both). This is the **owner's ear only**, on **two songs**, with **no formal listening test** and no checklist answers recorded. The "I cannot listen" line above is the worker's own statement about this run and still stands. The owner's checklist below is therefore not filled in; only this one overall verdict exists.

## Gates checked first
Disk free on `/System/Volumes/Data`: 49 GB (needed 25 GB). Free memory by the app's own method: 6.2 to 7.6 GB (needed 4 GB).

## Splitting (default HTDemucs path of the app, no new downloads)
MP3 was opened with the app's own import, which uses the macOS `afconvert` that is already installed. Nothing was installed. Conversion took 0.5 s per song.

| | Song A | Song B |
|---|---|---|
| Song length | 241.3 s (4 min 1 s) | 261.9 s (4 min 22 s) |
| Wall time to split | **63.6 s** | **68.4 s** |
| Time / song length | 0.26 | 0.26 |
| Peak memory (`ru_maxrss`) | **1,998 MB** | **1,974 MB** |
| Chunk size and cross-fade | 60 s, 2 s | 60 s, 2 s |
| Memory cap (start gate) | 3.0 GB free | 3.0 GB free |
| Song as WAV | 42.6 MB | 46.2 MB |
| 4 stems on disk | 170.3 MB | 184.8 MB |
| Stems add back to input | 33.7 dB, **pass** | 29.6 dB, **fail by 0.4 dB** |
| Error | none | none (the model ran; only the add-back check failed) |

Add-back limit is the app's own: more than 30 dB (`tests/test_real_htdemucs.py`). The 30 s synthetic clip got 38.1 dB.

**Song B failed the add-back check.** Cause **not confirmed**. One fact I measured: both songs are loud and touch full scale (song A 12 samples, song B 70 samples at the limit), and stems are written as 16-bit. Clipping in the source is a likely contributor, but I did not test it. The model also never promises that stems sum exactly.

Peak memory is flat across 4 chunks (about 2.0 GB for both), so the 60 s chunking does what it was meant to do. The 30 s clip peaked at 1.67 GB.

## Mixer path (song A, real stems)
| Export | Time | Length | Expected | Sample rate | Size |
|---|---|---|---|---|---|
| Accompaniment only (vocals muted) | 0.2 s | 241.32 s | 241.32 s | 44,100 Hz | 42.6 MB |
| Vocals forward (vocals 100%, rest 35%) | 0.2 s | 241.32 s | 241.32 s | 44,100 Hz | 42.6 MB |
| 20 s loop (60 s to 80 s) | 0.0 s | 20.00 s | 20.00 s | 44,100 Hz | 3.5 MB |
| Transpose -2 semitones, whole song | 3.2 s | 241.32 s | 241.32 s | 44,100 Hz | 42.6 MB |
| Tempo 0.85x, whole song | 3.7 s | 283.91 s | 283.91 s | 44,100 Hz | 50.1 MB |

All five files have the right length (within 0.5 s) and sample rate, 2 channels, and are not silent (RMS 0.12 to 0.18). Peak memory of the whole mix run: 345 MB.

One finding: the two exports with key or speed changes reach full scale (6 and 18 samples at the limit), while the plain mixes are held to 0.97. The key and speed step has no headroom after the change. Small, but it can make a tiny click on a loud song. Not listened to.

## Guess for an 8 GB Mac mini
**A guess, not a measurement.** On this Mac, splitting takes about 0.26 times the song length. M1 and M2 mini speed is **not measured**. If a mini were 1.5 to 3 times slower (my assumption, no source), a 4-minute song would take about 1.5 to 3 minutes. Memory: about 2.0 GB for the model, under the 8 GB total, but the app's 3 GB free-memory gate may refuse to start on an 8 GB Mac that already has a browser and other apps open. That is also **not measured**.

## What failed
- Song B add-back: 29.6 dB, under the 30 dB limit. Cause unknown (see above).
- Nothing crashed. No download was needed.

## Owner's listening checklist
Files are in `choir-practice-samples/out/song_a/` (`exports/` and `stems/`). Song A only; song B stems are in `out/song_b/stems/`.

Exports:
1. `accompaniment_only.wav`: can you still hear a voice, even faint? Listen for word fragments, breaths and "s" sounds, especially at the start of lines and in the chorus.
2. `accompaniment_only.wav`: do the guitars, keys or drums sound thin, watery or "underwater" where the voice used to be?
3. `vocals_forward.wav`: is the voice clear and louder, without the band disappearing or pumping?
4. `transpose_minus2.wav` and `tempo_0.85x.wav` (extra): any clicks or flutter every 20 s or so (chunk seams), and does the drum hit sound smeared?
5. `loop_20s.wav`: do the start and end sit at clean spots, with no click?

The 4 stems (`stems/vocals.wav`, `drums.wav`, `bass.wav`, `other.wav`):
6. `vocals.wav`: is there guitar, cymbal or drum sound inside it? Do backing singers appear here (expected) or in `other.wav`?
7. `drums.wav`: does it hold bass notes or guitar attacks? Do hi-hats seem swallowed?
8. `bass.wav`: is it clean, or does it carry kick-drum thump and low guitar?
9. `other.wav`: does it hold bits of the lead voice?
10. Play all four together at once: does it sound like the original? Any gap or doubled sound at 60 s, 120 s and 180 s (chunk seams)?
11. Song B: play `stems/` the same way and say whether the failed add-back is audible (a hiss, crackle or harsh bits on loud parts).

Write down the time stamp for each problem. A short note per item is enough.

## Next steps
1. Owner listens with the checklist; decide if quality is good enough for the teacher.
2. Find the cause of song B's add-back (write stems as 32-bit float, or check source clipping). Small change; ask first.
3. Add headroom after the key and speed step.
4. Run `scripts/real_song_run.py` on the real 8 GB Mac mini for true speed and memory. Check whether the 3 GB gate is too tight there.
5. Try `htdemucs_ft` on song A (needs a download; owner decision).

Reproduce: `.venv/bin/python scripts/real_song_run.py split SONG OUT LABEL`, then `... mix OUT LABEL`.
