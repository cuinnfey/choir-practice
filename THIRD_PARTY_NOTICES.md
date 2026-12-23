# Third-party notices

Choir Practice (the Mac app) contains the software below and downloads the model below on first use. Each keeps its own licence.
Full licence texts that the packages provide are copied into the app's `Resources/licenses` folder (one folder per package, including Python's own licence in `python-3.13`) and are available at the project links.
Versions are the ones in `requirements-build.txt`. Licence names are copied from each package's
own metadata, not judged by us. **A lawyer has not reviewed this list.**

## The splitting model

| Item | What it is | Licence | Where from |
|---|---|---|---|
| HTDemucs weights (`955717e8.safetensors`, 80 MB) | NO LICENCE IS GRANTED for these weights. The Demucs README says: "The license of the weights is not clear: MusDB contains some data that were only usable for research purpose. I sadly cannot help granting a license". The weights were trained on MUSDB18-HQ (academic use only) plus 800 songs of Meta's own data. They are **not inside the app**: the user's Mac downloads them from Hugging Face on first use, for personal and research use only. We make no claim that they are free for commercial use. | https://huggingface.co/adefossez/HTDemucs ; https://github.com/adefossez/demucs#license |
| demucs 4.1.0 | The code that runs the model. "Copyright (c) Meta Platforms, Inc. and affiliates." MIT licence; full text in `Resources/licenses/demucs`. | MIT | https://github.com/adefossez/demucs |

Demucs, HTDemucs and MUSDB18 are the work of their authors (Meta Platforms, Inc. and affiliates; Alexandre Defossez and co-authors; the SigSep MUSDB18 team). This app is not made or endorsed by them. Choir Practice is for personal practice use.

## Libraries inside the app

| Package | Version | Licence (from its metadata) |
|---|---|---|
| Python (runtime, python-build-standalone build 20261215, via uv) | 3.13.18 | PSF-2.0; the build statically includes OpenSSL (Apache-2.0), SQLite (public domain), zlib, xz, expat, libffi, mpdecimal and others under permissive licences |
| torch (PyTorch) | 2.10.0 | BSD-3-Clause, with Apache-2.0 and other parts; see torch's own licence file |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| einops | 0.8.2 | MIT |
| julius | 0.2.8 | MIT |
| sphn | 0.2.1 | Apache-2.0 |
| safetensors | 0.8.0 | Apache-2.0 |
| huggingface_hub | 2.8.0 | Apache-2.0 |
| hf-xet | 1.8.2 | Apache-2.0 |
| filelock | 4.7.0 | MIT |
| fsspec | 2026.9.0 | BSD-3-Clause |
| Jinja2 | 3.1.6 | BSD-3-Clause |
| MarkupSafe | 3.0.4 | BSD-3-Clause |
| mpmath | 1.3.0 | BSD |
| networkx | 3.7 | BSD-3-Clause |
| sympy | 1.14.0 | BSD |
| PyYAML | 6.0.5 | MIT |
| tqdm | 4.70.2 | MPL-2.0 AND MIT |
| typing_extensions | 4.16.0 | PSF-2.0 |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| anyio, h11, idna, click, httpx2, httpcore2, truststore | see `requirements-build.txt` | MIT or BSD-3-Clause |
| PyInstaller (the tool that packs the app; its small start-up loader is inside the app) | 6.22.3 | GPL-2.0-or-later **with an exception that allows programs of any licence** |

Libraries that come inside the wheels: LLVM OpenMP `libomp` (in torch; Apache-2.0 with LLVM exception) and OpenBLAS `libscipy_openblas64_` (in numpy; BSD-3-Clause).

The `lameenc` MP3 encoder (LGPL) is installed with Demucs when the app is built, but it is left out of the app: the app never writes MP3 files and the splitting code never loads it.

## Not included
No song, recording or sample audio is in the app. The demo song is made of generated tones.

## Main voice vs backing voices model, the karaoke model (downloaded on first use, NOT inside the app)
From version 0.1.3 every new song gets a second step that splits the main voice from the backing voices. The first time, the user's Mac downloads this model once (204 MB):
`karaoke_bs_roformer_anvuew.ckpt` and its 1,973-byte `.yaml`, from https://huggingface.co/anvuew/karaoke_bs_roformer (pinned revision, SHA-256 checked, checked against the model page on 2026-12-22).
- The model's Hugging Face card declares the licence **GPL-3.0** in its metadata and declares nothing else. No other licence text is given (the page is one line: "dataset by becruily").
- It is downloaded by the user's own Mac on first use, for personal use. It is not bundled in any dmg, and nothing is uploaded. If it cannot be downloaded, the song is still split the usual way.
- It is not made or endorsed by its authors, and not made or endorsed by this project's author.
- **A lawyer has not reviewed this.** Whether GPL-3.0 applies to model weights is unclear.
- The model code that runs it is `choir_practice/roformer.py`, written from MIT-licensed sources (plain PyTorch, no new package): the architecture in the MIT-licensed `BS-RoFormer` by Phil Wang (lucidrains) and ZFTurbo's `Music-Source-Separation-Training` (MIT). No new dependency is added.
