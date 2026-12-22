# Add-back cause and export headroom

Date: 2026-12-22. Same Mac as [real_song_run.md](real_song_run.md) (16 GB, CPU only). Songs are **song A** and **song B** (private, not in the repo). I cannot listen: every claim below is a number.

## 1. Why song B failed the add-back check

The check: the four stems, added together, must match the song to better than **30 dB**. The limit is unchanged.

Method: `scripts/addback_diag.py` splits a song with the app's normal HTDemucs settings and keeps the raw 32-bit float stems in memory. It then measures the add-back in dB three ways.

| Test | Song A | Song B |
|---|---|---|
| Today: stems written as 16-bit | 33.7 dB | 29.4 dB |
| Stems kept as 32-bit float, never written | 33.7 dB | 29.4 dB |
| Float stems, clipped to full scale | 33.7 dB | 29.4 dB |
| Song samples at full scale (source clipping) | 12 | 64 |
| Stem samples above full scale | 2 (vocals) | 0 |
| Leftover (song minus stems) vs song, level | -33.7 dB | -29.4 dB |

**Cause: the model itself.** HTDemucs does not promise that its stems add up to the song. The leftover is real signal the model did not assign to any stem.

- **16-bit is not the cause.** 32-bit float gives the same dB, to 0.1 dB.
- **Clipping is not the cause.** Song B has 64 full-scale samples and no stem passes full scale. Song A has 2 stem samples above full scale, and clipping them changes nothing.
- **Not the chunk seams.** Song B at the 60 s seams (+/- 2 s): 30.3 dB. Away from the seams: 29.4 dB.
- **Where it is worst.** The first 10 s of song B: 17 to 20 dB in every second, even though that part is loud (level 0.15 to 0.28). Most other 10 s windows are 29.5 to 34 dB. For song A the first 10 s is 38 to 40 dB. So this is a property of the song and the model, not of the app's code. Why the model leaves more behind in that intro: **not known**.
- **Run to run.** Song B measured 29.6 dB in the first run and 29.4 dB in three diagnostic runs. Stem peaks changed a little between runs (drums peak 0.929, 0.934, 0.944), so a result near the limit can land on either side.

### Decision on 32-bit float
**Rejected.** It does not help (same dB) and doubles the files: 170.3 MB to about 341 MB for song A, 184.8 MB to about 370 MB for song B (16-bit to 32-bit is exactly 2x; I did not write them). The code keeps 16-bit stems. Song B still fails the 30 dB check.

### A third option that works, not applied
Add the leftover (song minus the four stems) to the `other` stem. Then the stems add back almost exactly and the files stay the same size. Measured with 16-bit output:

| | Song A | Song B |
|---|---|---|
| Add-back with leftover put into `other` | 80.4 dB | 82.0 dB |
| Highest `other` sample after | 0.989 | 0.627 |

Cost: whatever the model left out (about -29 dB for song B, so quiet; it may include bits of voice) would then play inside `other`, and so inside the accompaniment export. The check would then pass by construction and would no longer say anything about the model. I did **not** apply it. It needs the owner's call and a listen. Small change if wanted.

## 2. Headroom after key and tempo change

**Problem:** a plain mix is held to 0.97 of full scale, but the key and tempo step (a phase vocoder) made a few samples overshoot, and they were cut flat at full scale.

**Fix: a gentle limiter** (`soft_limit` in `choir_practice/dsp.py`, NumPy only, no new library). Samples below 0.85 are not touched. Louder ones bend smoothly (a tanh curve) toward 0.97 and never reach it. It runs on each block as the file is written, so memory stays flat and no second pass is needed.

**Why a limiter and not one gain trim:** the overshoots are rare (5 to 18 samples in 4 minutes). A trim would turn the whole song down for them. The limiter changes only those few samples.

Peak counts on the real exports (16-bit WAV, samples at full scale means 0.999 or more):

| Export | Peak before | Full-scale before | Over 0.97 before | Peak after | Full-scale after | Over 0.97 after |
|---|---|---|---|---|---|---|
| Song A, -2 semitones | 1.0000 | 6 | 21 | 0.9601 | 0 | 0 |
| Song A, 0.85x tempo | 1.0000 | 18 | 47 | 0.9643 | 0 | 0 |
| Song B, -2 semitones | 1.0000 | 5 | 10 | 0.9663 | 0 | 0 |
| Song B, 0.85x tempo | 1.0000 | 6 | 8 | 0.9614 | 0 | 0 |

Nothing else changed: lengths (241.32 s and 283.91 s for song A) and sample rate (44,100 Hz) are the same, sizes are the same (42.6 MB and 50.1 MB), and time is 3.3 s and 4.0 s (was 3.2 s and 3.7 s). Plain mixes were already at 0.97.

**Not checked:** how the limited samples sound (I cannot listen; with so few samples it should be hard to hear, but that is a guess). M4A export: AAC encoding can add small overshoots after this step. Not measured.

## Tests
Two new tests in `tests/test_dsp.py` (`Headroom`): the limiter leaves quiet samples exactly alone, keeps the sign, never gets louder and stays under 0.97; and a hot 6 s file run through -2 semitones and 0.85x tempo ends with no sample at full scale. All **46 tests pass** in the private `.venv` (2 skipped: the real-model tests that need `CHOIR_RUN_REAL=1`). The 39 in the milestone report ran on the system Python; it has no NumPy now, so the suite must run with `.venv/bin/python`.

## Next steps
1. Owner decides on the leftover-to-`other` option (section 1) after listening to the song B intro.
2. Listen to `transpose_minus2.wav` and `tempo_0.85x.wav` again (checklist in [real_song_run.md](real_song_run.md)).
3. Run the real-song script on the 8 GB Mac mini.

Reproduce: `scripts/addback_diag.py SONG_WAV LABEL`, `scripts/real_song_run.py mix OUT LABEL`, `scripts/peak_count.py FILE...`.
