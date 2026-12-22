# Milestone 1 report: Choir Practice

Date: 2026-12-22. Machine: MacBook Pro, Apple silicon, 16 GB, macOS 26.3. Not the target Mac mini.

## Summary
The full practice-track workflow works end to end on synthetic audio: split (mock), mix, loop, change key, change speed, export, in a browser page for a non-technical teacher. 39 tests exist; 38 run by default and pass, plus 1 real-model test that passes when asked for. The real HTDemucs model was installed and run **once on a 30-second synthetic clip** (owner approval, 2026-12-22). **How it sounds on real music was not judged**: no real song was available and none was searched for.

## What ran
| Item | Result | Evidence |
|---|---|---|
| Separator interface with providers | mock, htdemucs, htdemucs_ft (same adapter), roformer (slot), replicate, lalal | `choir_practice/separators.py`, `cloud.py` |
| Mock separator on a synthetic 4-part song | stems add back to the song at 81.4 dB | `docs/results/compare_mock_vs_htdemucs_30s_synthetic.md` |
| Stem mixer: mute, solo, volume | tested, including solo + mute = silent | `tests/test_mix_export_sep.py` |
| Loop by time range | exported length equals the range exactly (5.5 s range gives 5.5 s) | test `test_loop_section_length` |
| Key change (semitones) | pure 440 Hz tone: +2 steps gives 493.88 Hz, -5 gives 329.63 Hz, both 0.0 cents off (limit in test: 10 cents) | `tests/test_dsp.py` |
| Speed change without changing key | 0.5 speed: 4.000 s becomes 8.000 s, still 440.00 Hz; 1.25: 3.200 s; both together 5.000 s | `tests/test_dsp.py` |
| Chunked processing | 25 s tone in 10 s chunks: length right, pitch right, no loudness dip over 20% at the seams | `test_chunked_file_has_right_length_pitch_and_no_dropout_at_seams` |
| Export WAV and M4A | WAV tested; M4A via macOS `afconvert`, tested | tests |
| MP3 export | **not offered** (no MP3 encoder on macOS; would need a new install) | README |
| One-command start | `./start.sh` / `./stop.sh` run and stop; only the saved process number is killed | run by hand |
| Browser UI | opened in a real browser, demo song loaded | `docs/demo/ui_top.png` |
| Server security | rejects other Host names and POSTs without the `X-Choir` header; export outside the home folder refused | `tests/test_server_compare.py` |
| Docs | README, teacher guide, demo script, providers, memory and disk, this report | `README.md`, `docs/` |

Tests: `PYTHONPATH=. python3 -m unittest discover -s tests`: **39 tests, OK, 1 skipped** (system Python 3.9.6, NumPy 2.0.2). In the private `.venv` (Python 3.13, NumPy 2.5.5): 39 tests, OK, 2 skipped. The real-model test ran separately with `CHOIR_RUN_REAL=1` and passed (2 runs).

### Quality of key and speed changes
The numbers above are for pure sine tones, which is the easiest case. **Not measured:** how choir recordings sound after a change. Known limits: drums get slightly soft; shifts beyond about 6 steps are rougher; each chunk seam may move timing by up to about 23 ms (the code lines the waves up there).

## Real model run (owner approval 2026-12-22)
Gates checked first: disk free 51 GB (needed 25 GB); memory free 6.4 GB by the macOS free percentage (needed 4 GB).

| Item | Number |
|---|---|
| Install | Python 3.13 venv inside the repo (`.venv`, **783 MB** on disk). torch 2.16 wheel **125 MB** download. Other packages about 15 MB in total. `pip --no-cache-dir`; no pip cache exists. Logs: `build/scratch/pip_*.log` |
| Model | `htdemucs` only, from HuggingFace `adefossez/HTDemucs`; HF cache grew by about **89 MB** (5,136,420 KB to 5,227,148 KB). The existing HF cache at `~/.cache/huggingface` was reused; no new model cache created. `~/.cache/torch` does not exist. |
| Test clip | 30 s synthetic 4-part clip made by `synth.py` (sine melody, bass, chords, drum noise). No music files were searched for or used |
| Wall time, CPU only | **10.5 s** and **14.7 s** in the comparison harness; 12.7 s and 21.3 s for the whole test (includes model loading and checks) |
| Peak memory | **1,650 to 1,670 MB** (`ru_maxrss`, child process of the harness) |
| Stems add back up to the input | **38.1 dB** (pass threshold 30 dB in the test) |
| SDR vs the synthetic "true" parts | drums 15.0 dB, bass 24.0 dB, other -0.1 dB, vocals 0.0 dB. **These say nothing about musical quality.** A sine melody is not a voice, so the model rightly does not call it vocals |
| 8 GB Mac mini choices | 60 s chunks, 2 s cross-fade; refuses to start under 3.0 GB free memory; HTDemucs runs on CPU; weights check and offline mode so no network call after the first download |
| M1/M2 mini speed | **not measured** |
| Musical quality | **not judged**. Next step: the owner supplies one real 30 s song clip |

Side-by-side file: `docs/results/compare_mock_vs_htdemucs_30s_synthetic.md`.

## Provider options and the comparison tool (owner steering)
- Local slots: HTDemucs (default, run once), `htdemucs_ft` (same adapter, **not run**), RoFormer (empty slot, **not built**).
- Online adapters written from public docs and **never called**: Replicate (hosted GPU, Demucs) and LALAL.AI (commercial API). Music.AI/Moises and fal.ai are documented only. OpenRouter is not a separator (no audio separation endpoint found in its docs). Prices, terms and what was and was not verified, with links: `docs/providers.md`.
- Online-mode rules, all tested with fake providers and no network: off by default, plain-words warning accepted per song, key only from an environment variable, spend cap per song (default $0.25), unknown price means nothing is sent, only one file sent under the name `audio.wav`, local fallback, audit log without file names.
- Real online calls: **not run** (needs a key and spend the owner has not approved). LALAL.AI per-minute API price: **not found**. Replicate model input names, output shape and version hash: **not verified**.
- Comparison tool: `python -m choir_practice.compare SONG A B --reference TRUTH`. It runs each provider in its own process and reports time, peak memory, stems written, add-back dB and SDR per stem. Online providers show "not run". `htdemucs_ft` vs `htdemucs`: **not run**.

## Mock pipeline memory (4-minute synthetic song)
Peak **381 MB** for the heaviest step (30 s loop, -3 steps, 60% speed); **337 MB** for a whole-song key and speed change; 115 MB for split and plain export. Whole-song key and speed change took 7.0 s. Full table: `docs/memory_and_disk.md`, raw: `docs/results/memory_mock.json`. Stems for 4 minutes: 169 MB; one 4-minute WAV: 42 MB.

## Limits
- Vocals come out as one group. No soprano, alto, tenor, bass split; SATB from a mixed choir is research-grade and not promised.
- No transcription (sheet music, MIDI). Later stretch; would need correction and confidence labels.
- Real songs need the real engine, which exists but was only run on synthetic audio.
- Real stems are hundreds of MB; exports go to a folder the teacher chooses (inside her home folder).
- No MP3 export. No Windows or Intel Mac support tested.
- Model weights licence not checked. Code licence not chosen.
- Not tested: opening a real MP3 or M4A song (the converter is `afconvert`; only synthetic M4A export was tested), a real iPhone or other browsers, a real teacher using it.

## What needs the owner
1. **One real 30-second song clip** (rights-cleared) to judge splitting quality by ear, and to give a first real SDR-free listening test.
2. **Mac mini specs** (model, 8 or 16 GB) and a chance to run `scripts/measure_memory.py` and the real model there for M1/M2 speed and memory.
3. Decision on `htdemucs_ft` and a RoFormer model (each needs a download; `htdemucs_ft` is about 4x slower per Replicate's page).
4. Whether to ever switch on an online provider (needs a key and a spend cap) and check its terms.
5. Licence choice for the code; check the model weights' licence before sharing.

## Cleanup done
Scratch audio (clip, stems, comparison outputs, test project folders) deleted; temp wheel folder removed; no pip cache; server stopped by its saved process number only. Kept: `.venv` (783 MB, git-ignored), the HTDemucs weights (about 89 MB in the HuggingFace cache), and install logs in `build/scratch/` (git-ignored).

## Owner rules followed
No iPhone/Continuity microphone, no osascript, no `find` on `/` or `/Volumes`, no pkill by pattern, no search of the disk for music, no cloud calls. Files were written with file tools.
