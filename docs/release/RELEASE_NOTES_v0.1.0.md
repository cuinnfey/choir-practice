# Choir Practice 0.1.0 (first release)

Choir Practice makes practice tracks from a song you own. Drop in an MP3, M4A or WAV file. It takes the singers out, makes them louder, repeats one part, slows the song down without changing the key, or changes the key without changing the speed. Everything happens on your Mac. Nothing is sent to the internet.

## Who it is for
A choir teacher with songs she owns, on a Mac with an Apple chip (M1 or newer) and macOS 13 "Ventura" or newer. The app is **built for** macOS 13; it was tested only on macOS 26, not on 13 or 14. **Intel Macs are not supported.**

## How to install
Download `ChoirPractice-0.1.0-arm64.dmg` and read **Install on your Mac mini.html** (also in this release). The app is not signed with a paid Apple account, so your Mac asks you to confirm it once in System Settings, Privacy & Security, "Open Anyway". The guide has big-print steps.

To check the download is not damaged, compare the SHA-256 number in `SHA256SUMS.txt` with the one from `shasum -a 256 ChoirPractice-0.1.0-arm64.dmg` in Terminal. Teachers can skip this.

## What you get
- A window with big buttons. Drop a song or choose one.
- A progress bar with a time estimate, and a Cancel button.
- Practice tracks saved in Music, in "Choir Practice", with a button that opens that folder.
- Works with no internet. The splitting model is inside the app.

## Honest limits
- The singers come out as **one group**. The app cannot split sopranos, altos, tenors and basses.
- Splitting a song takes a few minutes. On the developer's MacBook, a 4-minute song took about 45 seconds. A Mac mini with 8 GB may take longer. It has not been timed on one yet.
- Close other apps first. With 8 GB of memory, the app asks you to close other apps if your Mac is too busy.
- Splitting leaves small leftovers of the voice or the band. It was judged by ear on two songs only.
- No MP3 export (WAV and M4A only).
- Not signed or notarized by Apple (see above).

## Not included
No songs or recordings. The demo song is made of generated tones.

Licences of all bundled software: `THIRD_PARTY_NOTICES.md`.
