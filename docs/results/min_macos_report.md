# Minimum macOS report

Date: 2026-12-22. Built on a MacBook Pro (macOS 26.3, Apple silicon). **No older macOS was available, so nothing here was run on macOS 13 to 25.** "Built for 13" means the app's declared and measured minimum is 13. It does not mean tested on 13.

## Before and after
| | Before (first build) | After (this build) |
|---|---|---|
| `LSMinimumSystemVersion` (what Finder enforces) | 26.0 | **13.0** |
| Highest `minos` of any binary | **26.0** | 13.0 (the Swift window app). One exception: `libomp.dylib` says 14.0 (see below) |
| Count of binaries by `minos` | 26.0: 62, 14.0: 23, 13.0: 3, 11.0: 8 | 11.0: 88, 13.0: 1, 14.0: 1 |
| dmg | 254 to 257 MB | **206 MB** (215,775,996 bytes) |
| App on disk | 624 MB | 456 MB |
| SHA-256 of the dmg | f28c2ab1...3d89f | `d65b44e0ff3419cb31c5ec00bdb947e803b9cd405bad9e2a9f958a7fc50c08fe` (file `dist/SHA256SUMS.txt`) |

`minos` was read with `vtool -show-build` on every `.dylib`, `.so` and executable in the app (90 files in the new build).

## Which files set the old minimum (first build)
1. **Python 3.13 from Homebrew** (the interpreter, `libpython`, every `lib-dynload/*.so`, `libsqlite3`, `liblzma`): all **26.0**, because Homebrew builds for the macOS it runs on. This was the highest.
2. The **Swift window app**: 26.0 (default target = this Mac).
3. **torch 2.16** (`libtorch*.dylib`, `_C.so`): 14.0, and **numpy 2.5.5**'s default wheel (`macosx_14_0`): 14.0.
4. Homebrew OpenSSL and `libmpdec`: 13.0.

## What was changed
| Part | Change |
|---|---|
| Swift window app | `swiftc -target arm64-apple-macos13.0`, `MACOSX_DEPLOYMENT_TARGET=13.0` (variable `MIN_MACOS` in `scripts/build_app.sh`). Now `minos 13.0`. 12 was possible technically but I did not claim it: the request said 13, and I cannot test either. |
| Python | Replaced Homebrew Python with the **python-build-standalone 3.13.18** build, fetched by `uv`. **Download 23 MB, 63 MB installed** (well under the 500 MB limit). All 70 of its native files say `minos 11.0`. It is kept in `build/python` during the build and removed after. |
| torch | 2.16.0 to **2.10.0**. 2.16 on PyPI only has a `macosx_14_0` wheel; 2.10.0 has `macosx_11_0_arm64` (79 MB). Versions 2.11 to 2.16 had no such wheel when I looked. |
| numpy | Same version 2.5.5, but the **`macosx_11_0_arm64` wheel** is installed on purpose (pip prefers the 14.0 one). It brings its own OpenBLAS (`libscipy_openblas64_.dylib`, BSD-3-Clause, added to the notices). |
| Build guard | The build now **stops** if any binary needs more than `MIN_MACOS` and prints the highest one. It already stopped once on `libomp`. |
| Docs | Info.plist, README, install guide, release notes, notices and the first packaging report updated. |

## The one exception: `torch/lib/libomp.dylib` = 14.0
It is the OpenMP library shipped inside **every** torch wheel I checked (2.7.1, 2.8.0, 2.9.1, 2.10.0: all 14.0), so a lower torch does not fix it. I did **not** edit it. Evidence it is safe to load on 13: `dyld_info -imports` shows it links only `libSystem` and imports plain C functions (pthread, mmap, malloc, sysctlbyname, and similar, long available). The 14.0 is a build tag, not a feature need. As far as I know, macOS enforces a minimum version for the app (via Info.plist) and not for each library. **Not verified on a real macOS 13.** If it fails there, the error would be in the engine at the first split, and the guide would show "Something went wrong". Fallback: set `MIN_MACOS=14.0`; nothing else changes.

## Checks run on the new build
| Check | Result |
|---|---|
| Unit tests (`.venv/bin/python`, torch 2.16 there) | 46 run, OK, 2 skipped. Note: the tests use the dev venv, not the build's torch 2.10 |
| Smoke test on the built app (`env -i`, fresh home, 30 s clip) | PASS, run 3 times: split 13.7 to 17.8 s, peak memory 1,648 to 1,708 MB, no non-loopback socket, no process left, exit code 0 |
| Smoke test, 240 s clip | PASS, split 102 s (host load average was about 16, so not comparable with the earlier 43.6 s), peak 2,037 MB (earlier build 2,058 MB). The 2.0 GB memory gate is unchanged |
| `codesign --verify --deep --strict`, `hdiutil verify`, `shasum -c` | all OK |
| Info.plist | `LSMinimumSystemVersion` = 13.0 |

## Gatekeeper steps for macOS 13 (verified against Apple)
- Apple, "Open a Mac app from an unidentified developer", macOS 13 version: https://support.apple.com/guide/mac-help/mh40616/13.0/mac/13.0 . It says: Control-click the app in Finder, choose **Open**, click **Open**. It adds: "You can also grant an exception ... by clicking the **Open Anyway** button in Privacy & Security settings. This button is available for about an hour after you try to open the app." The path is Apple menu, System Settings, Privacy & Security, then Security. The 14.0 version of the page says the same.
- Apple, macOS 15 and 26 page https://support.apple.com/guide/mac-help/mh40617/26/mac/26 : System Settings, Privacy & Security, Security, Open Anyway, enter password. So **Open Anyway is the same on 13 and later**, which matches your note. The Control-click shortcut is documented for 13 and 14 only.
- The install guide still uses the Open Anyway steps, adds the Control-click shortcut for 13 and 14, and now **begins with how to check the macOS version** (About This Mac) and what to do if it is below 13 (Software Update).
- Small difference I could not see on a real Ventura: Ventura's System Settings sidebar and wording may differ slightly from Tahoe's.

## Not tested
- Any run on macOS 13 to 25 (the main gap), including `libomp.dylib` loading and the Swift app's window under 13.
- Whether torch 2.10 gives the same quality as 2.16: speed and stems were only smoke-tested, not re-judged by ear and not re-run on the two real songs. The model weights are identical, so a big change is not expected, but it is not measured.
- The speed difference from a lower numpy wheel (11.0 instead of 14.0) and torch 2.10: the numbers above were taken on a busy host.
- Real Gatekeeper on a downloaded file, the real 8 GB mini (same as the first report).

## Risks
1. `libomp` tag 14.0 (above).
2. torch 2.10 is older than the version the dev venv uses; a library bug fixed later would not be in this build.
3. A standalone Python from `uv` is not signed by Apple; it is covered by the ad-hoc signature of the whole app.
4. The Apple pages differ per macOS; wording on the mini may not match word for word.

## Commands
`./scripts/build_app.sh` (needs `uv` on PATH or `PY=/path/to/python3.13`; `MIN_MACOS=13.0` is the default). Quick rebuild: `REUSE_VENV=1 KEEP_SCRATCH=1 ./scripts/build_app.sh`.
