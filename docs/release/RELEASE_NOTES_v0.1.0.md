# Choir Practice 0.1.0 (first release)

Choir Practice makes practice tracks from a song you own. Drop in an MP3, M4A or WAV file. It takes the singers out, makes them louder, repeats one part, slows the song down without changing the key, or changes the key without changing the speed. Everything happens on your Mac. In our tests no outside connection was seen.

## Who it is for
A choir teacher with songs she owns, on a Mac with an Apple chip (M1 or newer) and macOS 13 "Ventura" or newer. The app is **built for** macOS 13; it was never run on macOS 13 to 25 (tested only on macOS 26). **Intel Macs are not supported.**

## How to install
Download `ChoirPractice-0.1.0-arm64.dmg` and read **Install on your Mac mini.html** (also in this release). The app is not signed with a paid Apple account, so your Mac asks you to confirm it once in System Settings, Privacy & Security, "Open Anyway". The guide has big-print steps.

To check the download is not damaged, compare the SHA-256 number in `SHA256SUMS.txt` with the one from `shasum -a 256 ChoirPractice-0.1.0-arm64.dmg` in Terminal. Teachers can skip this.

## What you get
- A window with big buttons. Drop a song or choose one.
- A progress bar with a time estimate, and a Cancel button (how fast Cancel reacts in the window was not tested).
- Practice tracks saved in Music, in "Choir Practice", with a button that opens that folder.
- The splitting model is inside the app, so it needs no download. No outside connection was seen in tests. To check on your own Mac: turn Wi-Fi off, open the app and split the demo song.

## Honest limits
- The singers come out as **one group**. The app cannot split sopranos, altos, tenors and basses.
- Splitting a song takes a few minutes. On the developer's MacBook, a 4-minute song took about 45 seconds to 2 minutes (the slower time was while the computer was busy). A Mac mini with 8 GB may take longer. It has not been timed on one yet.
- Close other apps first. With 8 GB of memory, the app asks you to close other apps if your Mac is too busy.
- Splitting leaves small leftovers of the voice or the band. The owner listened to two songs and said both sound decent (one person's ear, no formal test).
- No MP3 export (WAV and M4A only). Importing MP3 and M4A files was tested with generated 12-second clips in the packaged engine, not with real songs.
- Not signed or notarized by Apple (see above).

## Not included
No songs or recordings. The demo song is made of generated tones.

Licences of all bundled software: `THIRD_PARTY_NOTICES.md`.
