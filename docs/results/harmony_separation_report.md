# Main voice vs backing voices: report (2026-12-22)

Songs are called **song A** (241 s) and **song B** (262 s). They are the owner's private test songs. Nothing from them is in the repo.

## How to try it now (from source, no dmg)

In Terminal:

```
cd /Users/cuinnfey/Documents/workplace/choir-practice
./start.sh
```

1. Open **http://127.0.0.1:8765** in a browser.
2. Tick **"Also split the main voice from the backing voices"**, then press **Choose a song from my Mac…** and pick a song.
   The first time, it downloads 204 MB (a few minutes at most, internet needed once). Then it splits.
3. Or, for a song already open: press **"Also split the main voice from the backing voices"** under step 2. This does not redo the first split.
4. New buttons: **Only the main voice**, **Only the backing voices**, **Main voice louder, backing voices quieter**. The two new sliders are **Main voice** and **Backing voices**.
5. **Listen to this** to hear it. **Make all practice tracks** now writes 12 files instead of 8. Files go to `~/Music/Choir Practice/<song name>/`.
6. Stop with `./stop.sh` (from another Terminal window), or Control-C in the first one.

The model is saved in `~/.choir-practice/models/karaoke_bs_roformer/` (already there from my test). Delete that folder to try the first-use download again.
`./start.sh` and `./stop.sh` were checked: start writes `build/choir.pid`, the page answered, `./stop.sh` stopped only that process and removed the file.

My test copies are in `/Users/cuinnfey/Documents/workplace/choir-practice-samples/out/harmony/` (see "Files for listening").

## What was built

| Part | File | Note |
|---|---|---|
| One-time download | `choir_practice/harmony_download.py` | Same pattern as the HTDemucs one: pinned revision, SHA-256 on both files, plain progress message, Cancel, partial file deleted on any failure, friendly offline message, disk gate. No other network use. |
| Model code | `choir_practice/roformer.py` | About 150 lines, plain PyTorch. `load_state_dict(strict=True)` loaded all 699 weights, so the layout is right. |
| Split step | `choir_practice/harmony.py` | Works on the `vocals` stem. 4 s pieces, 2 s cross-fade, streamed to disk. |
| Server | `choir_practice/server.py` | `POST /api/voices` (later step on an open song), `voices=1` on upload. Project keeps `vocals.wav`, the mixer list swaps `vocals` for the two new parts. |
| Page | `choir_practice/static/index.html` | Off-by-default tick box, later-step button with minutes, 3 preset buttons, lit logic, names. |
| Presets, Make all | `choir_practice/export.py` | Old presets treat both new parts as "the singers". |
| Tests | `tests/test_harmony.py` | 20 tests with a fake model and fake server. Whole suite: 173 pass, 2 skipped (as before). |
| Bench | `scripts/harmony_bench.py` | Private runs; writes only outside the repo. |

**Inference choice.** I wrote the model (about 150 lines of PyTorch) instead of installing a package. Reason: `bs-roformer` from PyPI would add librosa, numba, scikit-learn, scipy, soundfile and others (about 30 packages), and its newest version may not match this checkpoint. `python-audio-separator` is heavier still. Extra install size: **0 MB, no new dependency** (uses torch, numpy and PyYAML, which Demucs already needs). The architecture is Phil Wang's MIT `BS-RoFormer` and ZFTurbo's MIT training code; credit is in the file and in `THIRD_PARTY_NOTICES.md`.

**Safe loading.** `torch.load(..., weights_only=True)` works on this file, so no pickled code can run. The SHA-256 check is a second guard. The yaml is read with PyYAML's SafeLoader (plus one rule for its `!!python/tuple` lists).

**How the sum check works.** For each piece: main = model output, backing = piece minus main, both cross-faded the same way. So main + backing equals the singers' part by construction. After writing, the three 16-bit files are read back and the leftover is measured; above 1% (-40 dB) the result is refused. Real leftovers: 0.006% to 0.009% (only 16-bit rounding).

**Device.** Apple GPU (MPS) works and is used when present; if one piece fails there, it retries once on the CPU. CPU works too.

**Cancel.** Cancel stops between pieces. Nothing is left: results go into a hidden temp folder and are moved in only at the end. When the step was chosen at song-open time, the song stays open (split the usual way) and the message says so.

## Numbers per song (this Mac: 16 GB, Apple silicon)

Memory is the "peak memory footprint" macOS reports (what Activity Monitor calls Memory; it includes GPU memory). I first measured only RSS, which hid the GPU part.

| | Song A | Song B |
|---|---|---|
| Length | 241 s | 262 s |
| HTDemucs split (as before) | 42 s, 2.16 GB RSS | 46 s, 2.33 GB RSS |
| **Extra: main voice step, Apple GPU** | **82 s**, 2.07 GB | **85 s**, 2.02 GB |
| Extra: same step, CPU only | 210 s, 1.55 GB | 232 s, 1.73 GB |
| Add-back error (main + backing vs singers, RMS) | 0.0065% | 0.0087% |
| Level: singers / main / backing | -17.2 / -17.7 / -33.5 dB | -22.8 / -33.1 / -24.1 dB |
| File sizes (each of main, backing, singers) | 42.6 MB | 46.2 MB |
| End to end through the app (download + both splits, song A) | 142 s | not run |

**Chunk size matters for memory.** 12 s pieces held 4.2 GB on the GPU. 8 s: 3.2 GB. 6 s: 3.1 GB. 4 s: 2.0 GB, same speed. I chose 4 s. Shorter pieces change the result a little (the main voice differs from the 12 s version by about -16 to -23 dB relative level, with no ground truth to say which is better). I cannot hear it. A 12 s version of song A's main voice is in the listening folder for you to compare.

**What the levels say (not hearing).**
- Song A: the main voice file carries nearly all of the singers' level; the backing file is 16 dB quieter overall and comes in loud in bursts (around 2:00 to 2:30 it is only 6 to 10 dB below the main voice). That looks like a sensible split.
- Song B: **the main voice file is mostly almost silent** (about -48 dB in most sections; -28 to -34 dB near 3:30 to 4:30), and the backing file holds nearly everything. The model decided that most of the singing is not "the lead". Changing the input level changed nothing; feeding mono or one channel changed the result a lot and unpredictably. I expect song B to fail the pass bar for the main-voice part. The cause is the model, not the add-back or the plumbing (song A runs through the same code and looks right). I did not try to tune it.

**Against the proposed pass bar** (both parts 3 or more on both songs; under 3 extra minutes; under 3 GB on the 8 GB mini):

| Check | Result |
|---|---|
| Both parts 3+ on both songs | **Not tested: I cannot listen.** Song B is likely to fail (see above). |
| Under 3 extra minutes | GPU: yes (82 s and 85 s). CPU only: **no** (210 s and 232 s). |
| Under 3 GB | Yes on this Mac (2.0 GB GPU, 1.5 to 1.7 GB CPU). The mini is not measured. |

**Guess for the 8 GB mini (labelled guess, not measured):** about 0.35 of the song length on the GPU (a 4 minute song: about 1.4 min here, so 1 to 3 minutes on a slower chip); about 0.9 of the song length on CPU. Memory should be about the same, 2 GB. The mini's chip and macOS version were not available to test.

## Files for listening

In `/Users/cuinnfey/Documents/workplace/choir-practice-samples/out/harmony/`, per song (`songA_...`, `songB_...`):
`main_voice.wav`, `backing_voices.wav`, `vocals_original.wav`, and the three mixes: `mix_main voice only.wav`, `mix_backing voices only.wav`, `mix_singers louder, backing quieter.wav` (main voice 100%, backing voices 40%, band 35%).
Extra: `songA_main_voice_EXTRA_12s_pieces_for_comparison.wav`.

## Listening checklist (about 2 minutes per song, score 1 to 5; 1 = bad, 5 = very good)

I could not listen, so none of this is scored yet. For the owner and their mother:

1. Play `main_voice.wav`. Can you follow the **words** and the **tune**? ___
2. Play `backing_voices.wav`. Is the **main voice still audible** in it? Where (which part of the song)? ___ (5 = not audible, 1 = loud)
3. Play `main_voice.wav` and `backing_voices.wav` together (two players). Does it sound like **the original** (`vocals_original.wav`)? ___
4. Any **bubbling or watery sounds**, or **missing syllables**? Where? ___
5. Hard spots: a **chorus with 3 or more voices**. Does the split still make sense there? ___
6. Play the three mixes. Is "main voice louder, backing voices quieter" something you would practise with? ___

Proposed pass bar: items 1 and 3 score 3 or more and item 2 scores 3 or more, on both songs; under 3 extra minutes; under 3 GB on the 8 GB mini.

## Licence notes

- Model: `anvuew/karaoke_bs_roformer`. I checked the page's API on 2026-12-22: `license: gpl-3.0` in the metadata, README is one line ("dataset by becruily"), revision `0d4423d42e12cf2ba39ae09171028507b8a2a7be`, ckpt 204,486,925 bytes with SHA-256 `206d0475...ea3ae4` (the page's own hash, and what the app downloaded matched), yaml 1,973 bytes. No other licence is stated.
- It is downloaded by the user's Mac, for personal use, never bundled, not made or endorsed by its authors. A lawyer has not reviewed it. Whether GPL-3.0 reaches model weights is unclear. This is written in `THIRD_PARTY_NOTICES.md` and `README.md`.
- No new software dependency. The re-written model code follows MIT code (lucidrains BS-RoFormer, ZFTurbo Music-Source-Separation-Training). Credit is in `roformer.py` and the notices.

## Risks

- **Quality is unverified by ear.** Song B's main voice is mostly silent per the levels. The step may disappoint on songs like it.
- **Lead leaks into backing** on thick harmonies (published backing score is only about 4.5 to 5.5 dB).
- **Doubled leads or unison** cannot be told apart by the model.
- GPU memory is large with long pieces; I set 4 s. Another Mac's driver may behave differently. If the GPU fails once, the retry on CPU is slow (3.5 to 4 minutes per song).
- The 204 MB file comes from Hugging Face; if the repo changes or disappears, the download fails with a plain message and the rest of the app works.
- A found, existing flaw (not changed): the HTDemucs split code in `separators.py` has the same "last piece shorter than the 2 s cross-fade" mismatch that I fixed in the new step. It affects at most the final 2 seconds of a song, only when the song length leaves a very short last piece (song B hit this in my first voice run: the last 1.5 s of main + backing was off by up to 0.009 on a signal peaking near 0.2; add-back error 0.12% overall before the fix). Worth a small fix later.

## Packaging into the dmg (later item, not done)

- **Size:** none from the weights (downloaded on first use). The new Python code adds a few KB. No new package, so the PyInstaller build needs no new hidden import beyond `choir_practice.roformer` (found by import) and PyYAML (already there via Demucs). The dmg should not grow by more than a few KB.
- **Build:** `torch.stft`/`istft`, `scaled_dot_product_attention` and the MPS GPU path are already in the torch the app ships. One thing to check: `torch.mps.empty_cache()` in the frozen app.
- **macOS 13:** my code uses torch's own MPS support, not `python-audio-separator`, so the "macOS 14+" limit of that package does not apply. Whether torch's MPS is stable on macOS 13 with these ops is **not tested**; if it fails, the code falls back to the CPU (about 3.5 minutes per song).
- First-use download works the same as for HTDemucs.
- The notices text must be in the dmg's notices file (done in `THIRD_PARTY_NOTICES.md`).

## What I could not test

- Listening (any score above).
- The 8 GB Mac mini (speed and memory).
- macOS 13 to 25 (this Mac only).
- The window program UI (only the page served by `./start.sh`, through its API; I did not click the buttons in a browser, and the node test checks the lit-button logic only).
- Cloud-provider songs with this step (code path is the same; not run).
- A Cancel pressed in the middle of the real model (tested with the fake model only).
- Song B on the real end-to-end path (song A only).
