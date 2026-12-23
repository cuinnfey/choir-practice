# Choir Practice 0.1.3

Choir Practice makes practice tracks from a song you own. Drop in an MP3, M4A or WAV file. It takes the singers out, makes them louder, repeats one part, slows the song down without changing the key, or changes the key without changing the speed. The songs stay on your Mac.

It is for personal practice use.

## What is new in 0.1.3
- **The main voice and the backing voices are now split for every new song.** One progress bar shows two steps: "Step 1 of 2: splitting the band from the singers", then "Step 2 of 2: splitting the main voice from the backing voices". New buttons: **Only the main voice**, **Only the backing voices**, **Main voice louder, backing voices quieter**, and a slider for each. The old buttons still work.
- **Time:** about 1.3 times the song's length in total (a 4-minute song took about 5 minutes on the developer's Mac, step 2 about 3.4 minutes). Step 2 runs on the processor, not the Apple graphics chip: the chip was only about 10% faster and needed about 2.6 times the memory.
- **Two helper files are downloaded the first time** (about 284 MB in all, checked, with a Cancel button), before step 1 starts, with one progress bar and a free-space check (25 GB). Downloads only use https from huggingface.co and its own download hosts. If the second one cannot be downloaded or step 2 cannot run (no internet, no space, Cancel, not enough memory), the song still gets the usual split, the app says so, and the question "Split the main voice ...?" offers "Yes, split them" to try again for that song.
- **Songs made with an older version** ask once: "Split the main voice from the backing voices for this song?"
- **Make all practice tracks** now saves 12 files for a song with the new split (8 for an older song).
- Fixed: a tiny error in the last two seconds of some songs, when the song's length left a very short last piece in the first step.
- Updates: this is the first real update for the in-app updater. If you have 0.1.2, press **Check for updates**.

## Who it is for
A choir teacher with songs she owns, on a Mac with an Apple chip (M1 or newer) and macOS 13 "Ventura" or newer.
- The app is **built for** macOS 13. It was **never run on macOS 13 to 25**. It was tested only on macOS 26.
- **Intel Macs are not supported.**

## You need the internet
Once to download the app, and once more for the two helper files (first use only). After they are saved on your Mac, splitting works without the internet.

## How to install
Download `ChoirPractice-0.1.3-arm64.dmg` and read **Install on your Mac mini.html** (also in this release). The app is not signed with a paid Apple account, so your Mac warns you. You confirm it once in System Settings, Privacy & Security, "Open Anyway". The guide has big-print steps. If you already have 0.1.2, press **Check for updates** instead.

To check the download is not damaged, compare the SHA-256 number in `SHA256SUMS.txt` with the one from `shasum -a 256 ChoirPractice-0.1.3-arm64.dmg` in Terminal. Teachers can skip this.

## About the two models
- **Band and singers (HTDemucs)** was made by Meta and its authors. **No licence is granted for these weights.** They were trained on data that may be limited to research use.
- **Main voice and backing voices (a karaoke model, `anvuew/karaoke_bs_roformer`)**: its Hugging Face card declares **GPL-3.0** and nothing else. A lawyer has not reviewed this, and it is unclear whether GPL-3.0 applies to model weights. The model's code in this app is written from MIT-licensed sources.
- The app includes neither. Your Mac downloads them on first use, for personal practice use. The app is not made or endorsed by their authors. Do not use it for business. Details: `THIRD_PARTY_NOTICES.md`.

## Honest limits
- The singers come out as a **main voice** and **all the backing singers together**. The app cannot split sopranos, altos, tenors and basses.
- The split is not perfect. On thick harmonies some of the main voice stays in the backing voices. When the lead is doubled, or sung very quietly, the model can get it wrong.
- On a slow Mac it takes longer. When the main voice cannot be found (very quiet or doubled lead), the app says so and hides the three main-voice buttons. A Mac mini with 8 GB has not been timed. With little memory the app asks you to close other apps.
- No MP3 export (WAV and M4A only).
- Not signed or notarized by Apple (see above).
- The first-run downloads and the update were tested on the developer's Mac only.

## Not included
No songs or recordings. The demo song is made of generated tones, and it is not split into main and backing voices.

Licences of all bundled software: `THIRD_PARTY_NOTICES.md`.
