# Splitter providers: what exists, what was verified, what was run

Read on 2026-12-22 from the public pages linked below. Prices and terms change; check again before spending. **No online provider was called. No key was used.**

## Local (this Mac)
| id | Status | Notes |
|---|---|---|
| `mock` | runs | Returns the known parts of the synthetic demo song. Not a separator. |
| `htdemucs` (default) | **run once**, 30 s synthetic clip | Weights from HuggingFace repo `adefossez/HTDemucs`, about 89 MB. Replicate's model page lists the default `htdemucs` at 9.00 dB SDR on MUSDB HQ ([source](https://replicate.com/cjwbw/demucs)). Weights licence: not checked. |
| `htdemucs_ft` | written (same adapter), **not run** | Fine-tuned; the Replicate page says about 4x the time and "might be a bit better". |
| `roformer` | empty slot, not built | BS-RoFormer / Mel-RoFormer, likely via the open-source `audio-separator` package. Needs the owner's OK to download weights, and a licence check of the chosen checkpoint. |

## Online (off by default, never called)
| id | What it is | Price found | Retention and terms found | Verified vs not verified |
|---|---|---|---|---|
| `replicate` | Hosted GPU. Demucs model `cjwbw/demucs` on an Nvidia T4 | "approximately $0.010" per run, "100 runs per $1", about 45 s typical ([model page](https://replicate.com/cjwbw/demucs)) | API inputs, outputs, files and logs are removed after one hour by default ([data retention](https://replicate.com/docs/topics/predictions/data-retention)). Token in the `Authorization: Bearer` header, read from `REPLICATE_API_TOKEN` ([HTTP reference](https://replicate.com/docs/reference/http)). Local files up to 100 MB through the client library ([input files](https://replicate.com/docs/topics/predictions/input-files)). | Verified from docs: auth, create-prediction request shape with a `version`, polling via `urls.get`, retention, price. **Not verified:** this model's input field names, its output shape, its version hash (you must set `REPLICATE_DEMUCS_VERSION`), and the `/v1/files` upload route. Replicate's terms of service were not read. |
| `lalal` | Commercial API: LALAL.AI v1 | **Unknown.** The API per-minute price was not on any page I could read. Set `LALAL_PRICE_PER_MIN_USD` yourself; unset means "unknown" and nothing is sent. Consumer plans list minutes (for example Lite 90 and Pro 250 fast-queue minutes a month) on [the pricing page](https://lalal.ai/pricing) but that is not API pricing. | Header `X-License-Key`, never in a URL; there is a `/delete/` call that removes the source file and results, which the adapter calls ([OpenAPI](https://www.lalal.ai/api/v1/openapi.json)). The older v0 docs say uploads are deleted after a day ([v0 help](https://www.lalal.ai/api/help/)). Terms of service not read. | Verified from the OpenAPI file: upload, `split/stem_separator` with `stem: vocals` and `encoder_format: wav`, `check`, `delete`, result tracks of type `stem` and `back`. One call returns vocals plus "everything else", exactly the two parts a choir teacher needs. |

## Documented only (not coded)
- **Music.AI (the developer platform of Moises).** Per-minute pricing page lists, for example, "Musical stems (Vocals)" at $0.07 a minute and "Instrumental stem" at $0.05 ([pricing](https://music.ai/pricing/)). API key in the `Authorization` header; jobs are created from a workflow slug and parameters ([API reference](https://music.ai/docs/api/reference/)). Workflow slug and parameters were not verified.
- **fal.ai.** A `fal-ai/demucs` model page exists ([page](https://fal.ai/models/fal-ai/demucs/api)). The page rendered no price or limits to me, so none is claimed.
- **OpenRouter is not a separator.** Its documented endpoints are for language models, embeddings, images, speech out and speech in ([quickstart](https://openrouter.ai/docs/quickstart)). I found no audio separation endpoint there.

## The rules online mode must follow (all tested with fake providers)
1. **Off by default.** Only `cloud.enabled: true` in `~/.choir-practice/settings.json` turns it on.
2. **The teacher sees and accepts a plain-words warning for each song** (a tick box). Wording is `CLOUD_WARNING` in `choir_practice/guard.py`.
3. **Key only from an environment variable** (`REPLICATE_API_TOKEN`, `LALAL_LICENSE_KEY`). Never in settings, code or URLs.
4. **Spend cap per song** (`max_usd_per_song`, default $0.25). Price unknown or over the cap: nothing is sent, and the local splitter runs.
5. **Only the one audio file is sent**, under the generic name `audio.wav`. Title and path never leave the Mac. The adapter sends no other data.
6. **Local fallback** when the call fails for any reason, with a plain notice.
7. **Audit log** `~/.choir-practice/cloud_audit.jsonl`: time, provider, song length, estimated price, cap, whether anything was sent, outcome. No audio, no file names.

Estimated, not billed: the guard compares the price estimate, not the real bill, to the cap. A real bill can differ.

## Comparing two providers
```
python -m choir_practice.compare SONG.wav htdemucs htdemucs_ft --out build/compare --reference TRUTH_STEMS_FOLDER
```
Writes `compare_report.md` with wall time, peak memory (each provider in its own process), stems written, how well the stems add back up to the song (dB), and, if reference stems exist, SDR per stem (dB). Online providers always show "not run" in this tool. It does not judge how the result sounds.
