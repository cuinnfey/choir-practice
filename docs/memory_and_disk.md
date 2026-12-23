# Memory and disk budget (design target: Mac mini, 8 GB)

## Rules the code follows
| Rule | Where | Value |
|---|---|---|
| Read and write audio in blocks, never a whole song | `audio.py`, `mixer.py` | 10 s mix blocks |
| Key and speed work in chunks with a cross-fade | `dsp.py` | 20 s chunks, 1 s overlap |
| Real model works in chunks, streams each stem to disk | `separators.py` | 60 s chunks, 2 s overlap |
| Refuse to start the real model when memory is low | `check_memory_gate` | needs 2.5 GB free (0.1.3; was 3.0, then 2.0). Step 2 uses the Apple GPU only with 6.5 GB free (`harmony.MPS_MIN_FREE_GB`), else the CPU |
| Refuse a model download when disk is low | `check_disk_gate` | needs 25 GB free on `/System/Volumes/Data` (owner's rule) |
| Refuse to open a song with under 1.5 GB disk free | `server.py` | 1.5 GB |
| Scratch audio is removed after each export | `export.py` | tested |

"Free memory" is macOS's own free percentage (from `memory_pressure`) times installed memory. It counts memory the system can take back from caches.

## Measured on this MacBook (16 GB, Apple silicon, Python 3.9 + NumPy 2.0.2)
Mock pipeline on a synthetic 4-minute song (`scripts/measure_memory.py 240`, [raw file](results/memory_mock.json)). Peak is the highest resident memory so far.

| Step | Seconds | Peak MB so far | File size MB |
|---|---|---|---|
| Python + NumPy loaded | n/a | 24.8 | n/a |
| Make the synthetic song and its true parts | 2.0 | 115.1 | 211.7 |
| Mock split into 4 stems | 0.3 | 115.1 | 169.3 (4 stems) |
| Export backing track, whole song | 0.2 | 115.1 | 42.3 |
| Export backing, +2 steps, 80% speed, whole song | 7.0 | 336.9 | 52.9 |
| Export a 30 s loop, -3 steps, 60% speed | 0.8 | 380.7 | 8.8 |

Real HTDemucs, 30 s synthetic clip, this MacBook, CPU only: peak **1,650 to 1,670 MB**, wall time **10.5 to 14.7 s** (3 runs, 2 in the comparison harness). It was run only on a 30 s clip, so memory on a full 4-minute song is **not measured** (the 60 s chunking is meant to keep it flat). M1/M2 mini speed: **not measured**.

## Disk
| Item | Size |
|---|---|
| Private Python folder `.venv` (torch 2.16, demucs 4.1.0, numpy 2.5.5) | 783 MB |
| Downloads: torch wheel 125 MB; other packages about 15 MB in total (numpy 5.5 MB, sympy 6.3 MB, networkx 2.1 MB, rest small) | not kept; no pip cache |
| HTDemucs weights (HuggingFace cache grew by about 89 MB) | about 89 MB |
| One 4-minute stereo 16-bit WAV | 42 MB |
| Its 4 stems | 169 MB |
| Space while exporting with key/speed change | about 2 extra copies of the exported range, removed afterwards |

Real stems for a 3 to 5 minute song: about 130 to 210 MB (four stems of 32 to 53 MB). The original song file is kept in the project folder too. Only one song is kept at a time; opening another replaces it.

## Not measured
Real model on an 8 GB Mac mini; real model on songs longer than 30 s; `htdemucs_ft`; Apple GPU (MPS) path; memory while the browser and the app both run.
