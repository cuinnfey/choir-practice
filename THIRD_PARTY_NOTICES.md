# Third-party notices

Choir Practice (the Mac app) contains the software and model below. Each keeps its own licence.
Full licence texts that the packages provide are copied into the app's `Resources/licenses` folder (one folder per package) and are available at the project links.
Versions are the ones in `requirements-build.txt`. Licence names are copied from each package's
own metadata, not judged by us. **A lawyer has not reviewed this list.**

## The splitting model

| Item | What it is | Licence | Where from |
|---|---|---|---|
| HTDemucs weights (`955717e8.safetensors`, 80 MB) | The trained model that splits a song | The Demucs project (code and its published models) is MIT, copyright Meta Platforms, Inc. and affiliates. The Hugging Face page for these weights names no separate licence. **Owner: confirm before sharing widely.** | https://huggingface.co/adefossez/HTDemucs |
| demucs 4.1.0 | The code that runs the model | MIT | https://github.com/adefossez/demucs |

## Libraries inside the app

| Package | Version | Licence (from its metadata) |
|---|---|---|
| Python (runtime, python-build-standalone build 20261215, via uv) | 3.13.18 | PSF-2.0; the build statically includes OpenSSL (Apache-2.0), SQLite (public domain), zlib, xz, expat, libffi, mpdecimal and others under permissive licences |
| torch (PyTorch) | 2.10.0 | BSD-3-Clause, with Apache-2.0 and other parts; see torch's own licence file |
| numpy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 |
| einops | 0.8.2 | MIT |
| julius | 0.2.8 | MIT |
| lameenc | 1.9.0 | **LGPL-3.0-or-later** (see below) |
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

### About lameenc (LGPL)
`lameenc` wraps the LAME MP3 encoder (LGPL). The app never encodes MP3 (it writes WAV and M4A), but the library is
bundled because Demucs imports it. It is a separate file in the app (`lameenc.cpython-313-darwin.so`), so it can be
replaced. Source: https://github.com/chrisstaite/lameenc . If this is a concern, a later build can drop it.

## Not included
No song, recording or sample audio is in the app. The demo song is made of generated tones.
