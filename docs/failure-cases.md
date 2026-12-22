# Failure cases and known limits

Copied from the README and `docs/results/`. Nothing here is new.

- The singers come out as one blob. There is no soprano, alto, tenor, bass split.
- Quality was judged by one person's ear on two songs. There was no formal listening test.
- The app was tested only on macOS 26. It was never run on macOS 13 to 25.
- Intel Macs are not supported.
- Speed and memory were measured on a 16 GB MacBook, not on an 8 GB Mac mini. The 2.0 GB free-memory limit is a reasoned number, not a measured one.
- MP3 and M4A import were tested only with generated 12 s clips.
- Not tested: Cancel timing in the window, drag and drop onto the window, the real Gatekeeper dialogs.
- The app is ad-hoc signed and not notarized, so first launch needs the "Open Anyway" steps.
- The app uses the network only for the one-time model download. The first-run download was tested on the developer's Mac only; a slow or flaky connection was simulated with fakes, not a real bad network.
- No MP3 export.
- The online separator adapters (Replicate, LALAL.AI) were never called.

Details: [packaging report](results/packaging_report.md), [real song run](results/real_song_run.md).
