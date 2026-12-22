# GitHub release prep, v0.1.1 (prepared, NOT published)

Nothing was pushed, tagged or sent to GitHub. Tag `v0.1.0` was not touched. Commit author email is the no-reply address.

## What changed
- **Model download on first use** (`choir_practice/model_download.py`). The app no longer contains the weights. Before the first split of a real song, if the weights are not in the app's own folder, the window says: "First time only: getting the song-splitting model. About 80 MB. This takes a minute or two and needs the internet.", with the progress bar and Cancel button. Offline it says: "I could not get the model. Please connect to the internet and try again."
  - Source: `https://huggingface.co/adefossez/HTDemucs/resolve/cbc8a9b1a87023b7fd74e7b3412e6321c0eab003/<file>` (the same repo and revision the build used). The model is then loaded with `hf://`, never a fallback to another server. The engine sets `HF_HUB_OFFLINE=1`, so this download is the only network use.
  - Stored in `~/Library/Application Support/Choir Practice/models/` (Hugging Face cache layout). Reused offline afterwards.
  - Checked against SHA-256 values in the code. How computed: `shasum -a 256` on the two files in the build Mac's cache (the files v0.1.0 bundled): `955717e8.safetensors` = `d9fa14133cfcc034a6758923bb3a8ca9f8dfd0b582134643bbf83f72c17576dd` (84,025,440 bytes); `htdemucs.yaml` = `239c445d0b14454d541ad8bd9bb271c9e536d267e8a4625208744cbb2e7bb66c` (21 bytes). Size and hash are checked; a bad, cancelled or failed download deletes its partial file and `refs/main` is written last.
  - Setting `allow_model_download` now defaults to on.
- **Build** (`scripts/build_app.sh`): weights no longer copied; version default 0.1.1; BUILD_INFO has the git hash and "model weights: not included".
- **Notices and README**: the weights row uses the replacement text from `weights_licence.md` (no licence granted; downloaded by the user's Mac on first use; personal and research use; not made or endorsed by the authors). Every "models are MIT" and "works without internet from the first launch" claim is gone; the text says "needs the internet once, for the model download". The app window, README and guides say it is for personal practice use.
- **Guide** (`docs/INSTALL_ON_MAC.html`, also in `dist/` and the dmg): Part 0 now says Safari, `https://github.com/cuinnfey/choir-practice/releases/latest`, the file ending in `.dmg` under Assets. Top line: needs the internet the first time. First-use steps include the model download. Teacher guide has the same notes.
- **Owner steer applied**: no blanks, names or numbers anywhere. `docs/guide_values.txt`, the fill script, its test and the build refusal rule were removed. The guide says "Stuck? Ask the person who gave you this app." and the safe, password, older-macOS and photo lines point to that person. **The owner owes no values.**
- **Release prep**: `docs/release/RELEASE_NOTES_v0.1.1.md`, `docs/release/PUBLISH.md` (exact Terminal lines, `--prerelease`, not run).
- **Smoke test** (`scripts/smoke_app.py`) now has `--online` (first-run download rehearsal) and `--home DIR`.

## Sizes and checksums
| What | Value |
|---|---|
| dmg | `dist/ChoirPractice-0.1.1-arm64.dmg`, 138,714,338 bytes (about 139 MB, 132 MiB; was 216 MB) |
| SHA-256 | `4b222358a68bd7c8780be360c36c220bb55417a3df2cb8b168211c96bca7b6ac` (in `dist/SHA256SUMS.txt`) |
| app unpacked | about 376 MB |
| BUILD_INFO | version 0.1.1, commit 8033c60, built for macOS 13.0, no weights (0 `.safetensors` files in the app) |

Expected 130 MB; the real size is about 139 MB, so the guide and notes say "about 140 MB".

## Tests
| Check | Result |
|---|---|
| Unit tests (`.venv/bin/python -m unittest discover -s tests`) | 69 run, OK, 2 skipped (real model, needs `CHOIR_RUN_REAL=1`) |
| New download tests (`tests/test_model_download.py`, fake server) | success, offline, connection dropped, bad hash, cancel, second call uses no network, separator wiring: all pass |
| Smoke run 1, `env -i`, fresh HOME, empty model folder, `--online` | PASS. Really downloaded 80 MB once from Hugging Face (2 HTTPS sockets seen), hash passed, "First time only" message shown, 30 s clip split in 21.7 s, export, MP3 and M4A import ok, peak memory 1711 MB, no processes left |
| Smoke run 2, same HOME | PASS. No message, no outside sockets, split in 13.1 s from the cache, peak 1678 MB |
| `hdiutil verify`, `shasum -c` | OK |
| `codesign --verify --deep --strict` (build, and a copy from the mounted dmg) | OK |
| `lipo -archs` (window and engine) | arm64 only |
| Guide in dmg, in dist and in docs | identical; no `{{`, `____`, names or numbers |

## Publish lines
See `docs/release/PUBLISH.md`. In short: `git tag v0.1.1`, `git push origin main`, `git push origin v0.1.1`, then `gh release create v0.1.1 <dmg> SHA256SUMS.txt THIRD_PARTY_NOTICES.md "Install on your Mac mini.html" --repo cuinnfey/choir-practice --notes-file docs/release/RELEASE_NOTES_v0.1.1.md --prerelease`.

**Conflict to decide:** the guide sends her to `/releases/latest`, and GitHub's "latest" skips pre-releases. With `--prerelease` that page will not show v0.1.1. Either publish as a normal release (drop `--prerelease`), or change the guide address to `.../releases`. PUBLISH.md explains both.

## Could not be tested
- macOS 13 to 25 (the app is built for 13, run only on macOS 26). Torch's `libomp.dylib` is tagged 14.0; fallback is `MIN_MACOS=14.0`.
- Offline failure with a real network: the network sandbox is not available in this environment, so the "second run with the network blocked" was checked by watching sockets (none seen), not by a real block. The "could not get the model" message was tested with a fake offline source only. Slow or flaky real connections were not tested.
- An 8 GB Mac mini, Gatekeeper dialogs and button names on other macOS versions, a real song (only synthetic clips), the download page and `/releases/latest` (nothing is published).
- Window look of the progress text was not viewed; the same bar and Cancel button as other jobs are reused.
- Model licence is still unresolved legally: no lawyer has reviewed it.
- `dist/` still holds the old `ChoirPractice-0.1.0-arm64.dmg` (not published from this folder; the old tag is untouched).
