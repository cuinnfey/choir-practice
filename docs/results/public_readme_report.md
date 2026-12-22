# Public README report

## What changed (README.md only)
- New top: 2-sentence pitch, a mermaid pipeline diagram (song in, split into 4 parts, mixer, export), the app screenshot, "Demo video: coming soon".
- Results table with limits: split time and peak memory for the two real songs (from `real_song_run.md`, "owner's MacBook Pro 16 GB, two songs"), "owner's ear, informal", 8 GB Mac mini "not measured", macOS 13 "built for, never run on 13 to 25".
- Sheet music stated as not built, planned after the first app works on a real Mac mini.
- Licence paragraph: code is MIT, built app shared privately for now because the weights licence is unconfirmed. Links to LICENSE, THIRD_PARTY_NOTICES.md, docs/failure-cases.md, docs/next-steps.md, docs/demo-script.md.
- Wording fixes: removed "once the owner publishes it", "Install on your Mac mini" (now "Install guide"), "not yet published" in the status line, and the old "I cannot listen, so quality is not judged".
- The screenshot moved to the top (one copy). The rest of the README is unchanged.

## Claims I could not source (left out)
- No claim of how it sounds beyond the owner's "decent".
- "Sheet music planned after the first app works on a real Mac mini" comes from the owner's instruction in this task; the repo only says "later stretch, not built".
- The 8 GB Mac mini time guess (1.5 to 3 minutes) is not in the new top, because it rests on an assumption in `real_song_run.md`. It is still in the older body text.
- Not checked: the older body sections still say "Song B 29.6 dB" (first run); `addback_headroom_fix.md` measured 29.4 dB in later runs.

## Commit
Tag `v0.1.0` was not moved or added to. Nothing pushed. Final commit hash: see `git log -1` (recorded in the work report).
