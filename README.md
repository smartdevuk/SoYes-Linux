# SoYes for Linux

[SoYes website](https://soyes.app/) · [Screenshots](https://soyes.app/#screenshots) · [All downloads](https://soyes.app/#downloads)

**Your whole music library, in any room.** Pick a mix, group speakers or move the music to your next room without leaving the player. SoYes runs on Linux desktops and in the Linux environment on ChromeOS.

[![SoYes with Quick Play, room volumes, the queue and recently played media](docs/home.png)](docs/home.png)

## Download · 0.1.0 preview

| Linux architecture | Installer |
| --- | --- |
| Intel or AMD 64-bit · `amd64` | **[Download soyes_0.1.0_amd64.deb](https://github.com/smartdevuk/SoYes-Linux/releases/download/v0.1.0-preview/soyes_0.1.0_amd64.deb)** |
| ARM 64-bit · `arm64` | **[Download soyes_0.1.0_arm64.deb](https://github.com/smartdevuk/SoYes-Linux/releases/download/v0.1.0-preview/soyes_0.1.0_arm64.deb)** |

[Release notes](https://github.com/smartdevuk/SoYes-Linux/releases/tag/v0.1.0-preview) · [Package mirror](downloads/) · [Checksums](downloads/SHA256SUMS) · [Setup and troubleshooting](GUIDE.md) · [Windows edition](https://github.com/smartdevuk/SoYes)

Run `dpkg --print-architecture` in Terminal if unsure. The packages target Debian 12 and 13 with a graphical session and current security updates. Both packages are unsigned. Installation needs internet access for the desktop and audio dependencies.

**Chromebook** — Enable the Linux development environment, open the matching file in the Files app and choose **Install with Linux**. Open **SoYes** from the Linux apps launcher.

**Debian desktop** — From the folder containing the downloaded package, run the following command.

```sh
sudo apt install "./soyes_0.1.0_$(dpkg --print-architecture).deb"
```

## First listen

1. Open **Speakers** and choose a room. If discovery comes up empty on ChromeOS, enter the private IPv4 address of one Sonos speaker and click **Discover**. SoYes remembers successful connections. Choose **This device** to play locally.
2. In **Settings → Add music**, enter `//NAS/Music` using your server and share names, or select a mounted folder. Click **Save & scan**. Linux handles the sign-in prompt. Add audiobooks in a separate folder.
3. If Sonos already has access to the same share, leave **Let Sonos read network shares directly** enabled. For a folder mounted at `/mnt/music`, fill in its equivalent **Sonos path**. For playback through a Chromebook, see [the optional media relay](GUIDE.md#chromebook-streaming).
4. Check the room volume and click a **Quick Play** mix. Right-click it to see the selection or save a playlist.

[![Linux library settings showing a folder mapped to a Sonos network path](docs/settings.png)](docs/settings.png)

### A library beyond the speaker index

SoYes scans the folders itself. It can find music beyond the [65,000-track limit of the Sonos music library](https://support.sonos.com/en-gb/article/missing-tracks-or-albums-in-sonos-music-library). Browse during a scan, reuse unchanged tags on the next pass and keep cached results when the NAS is offline. No Plex server or new account is required.

- **Quick Play** rotates artists across up to 24 tracks. Try Indie, UK indie, Rock, Pop, Classical and All songs. Summer and Christmas appear in season when matching music is available.
- **Recently played** brings songs, stations, mixes, playlists, episodes and books back to the home screen. Playback positions and bookmarks stay on this device.
- **Podcasts** supports show search, RSS or Atom addresses, OPML import and export, episode notes and published chapters. Transfer subscriptions from SoYes for Android using OPML.
- **Radio** combines stations saved on Sonos with local favourites, direct streams and the Radio Browser directory.
- **Queue** supports play next, append, drag to reorder, remove and save. Play now replaces the current music queue. A live stream can play separately from it.
- **Linux media controls** use MPRIS to control the selected output on compatible desktops. ChromeOS decides which system keys reach Linux.

### Group, move or switch

Click a room name to control it. Click **+** to have it join the playing group. Click **Group & move → Move here** to move the sound out of the selected room and into another. The other rooms in the original group keep playing. Save regular room combinations as presets.

[![The room mixer with individual volumes and Move here controls](docs/rooms.png)](docs/rooms.png)

### System controls

Adjust bass, treble, balance, loudness, sleep timers, crossfade and alarms. Rename a room, view speaker details and refresh or schedule the Sonos library index. Compatible speakers expose additional settings for TV, line-in, speech enhancement, night sound, an existing Trueplay profile, subwoofers and surrounds.

[![System view showing the selected speaker, sound controls, alarms and library tools](docs/system.png)](docs/system.png)

### What to expect from this preview

Screenshots show the interface with fictional rooms and listening data. Tests cover a synthetic 95,001-track catalogue, simulated Sonos commands, audio streaming, seeking and desktop controls. The extracted amd64 package ran on Debian 13 with GTK, WebKit and generated WAV audio in a virtual display. The arm64 controller passed the interface smoke test under QEMU. Physical Chromebooks, audio output, NAS authentication, live speaker playback and the ChromeOS forwarding path still need hardware verification.

SoYes controls an existing household. Keep the official Sonos app for adding products, stereo or home cinema setup, firmware, Wi-Fi, Trueplay measurement, service accounts, music share credentials and ownership changes. Service catalogues, DRM, model restrictions and speaker queue or codec limits still apply. Listening history and playlists stay on this device.

**Shortcuts** · Ctrl K searches · G opens rooms · Q opens the queue · Space plays or pauses · ? shows the full list.

[Build, test and package](BUILD.md) · [Third-party notices](NOTICES.txt)

SoYes is an independent project. It is unaffiliated with Sonos, Inc.
