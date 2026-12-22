# Choir Practice 0.1.1 (early release)

This is an early version. Please treat it as a pre-release.

Choir Practice makes practice tracks from a song you own. Drop in an MP3, M4A or WAV file. It takes the singers out, makes them louder, repeats one part, slows the song down without changing the key, or changes the key without changing the speed. The songs stay on your Mac.

It is for personal practice use.

## What is new since 0.1.0
- The song-splitting model is no longer inside the app. The first time you split your own song, the app downloads it (about 80 MB, one time) from Hugging Face, the public model site. It shows a progress bar and a Cancel button. If you are offline it says so in plain words.
- The app is smaller (about 140 MB instead of 216 MB).
- The install guide now starts with how to download the app from this page.
- Notices now say plainly that the model has no licence granted (see "About the model" below).

## Who it is for
A choir teacher with songs she owns, on a Mac with an Apple chip (M1 or newer) and macOS 13 "Ventura" or newer.
- The app is **built for** macOS 13. It was **never run on macOS 13 to 25**. It was tested only on macOS 26.
- **Intel Macs are not supported.**

## You need the internet
Once to download the app, and once more for the model (first use only). After the model is saved on your Mac, splitting works without the internet.

## How to install
Download `ChoirPractice-0.1.1-arm64.dmg` and read **Install on your Mac mini.html** (also in this release). The app is not signed with a paid Apple account, so your Mac warns you. You confirm it once in System Settings, Privacy & Security, "Open Anyway". The guide has big-print steps.

To check the download is not damaged, compare the SHA-256 number in `SHA256SUMS.txt` with the one from `shasum -a 256 ChoirPractice-0.1.1-arm64.dmg` in Terminal. Teachers can skip this.

## About the model
The model (HTDemucs) was made by Meta and its authors. The app does not include it and is not made or endorsed by them. **No licence is granted for the model weights.** They were trained on data that may be limited to research use. That is why the app asks your Mac to download them yourself, for personal practice use. Do not use the app for business. Details: `THIRD_PARTY_NOTICES.md`.

## Honest limits
- The singers come out as **one group**. The app cannot split sopranos, altos, tenors and basses.
- Splitting takes a few minutes. On the developer's MacBook, a 4-minute song took about 45 seconds to 2 minutes. A Mac mini with 8 GB may take longer. It has not been timed on one.
- Close other apps first. With 8 GB of memory, the app asks you to close other apps if your Mac is too busy.
- Splitting leaves small leftovers of the voice or the band. The owner listened to two songs and said both sound decent (one person's ear, no formal test).
- No MP3 export (WAV and M4A only). MP3 and M4A import was tested with generated 12-second clips, not real songs.
- Not signed or notarized by Apple (see above).
- The first-run download was tested on the developer's Mac only.

## Not included
No songs or recordings. The demo song is made of generated tones.

Licences of all bundled software: `THIRD_PARTY_NOTICES.md`.
