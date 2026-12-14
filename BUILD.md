# Building SoYes for Linux

Use a Linux host with Go 1.25.5 or newer, Node.js 22 or newer, npm, Python 3.11+, dpkg-deb and xz. The Linux launcher uses the system Python, GTK 3 and WebKitGTK 4.1. Dependencies are listed in [the packaging script](tools/package.py). Desktop-file-utils provides optional launcher validation.

## Package both architectures

Run in the project root.

```sh
npm ci
python3 tools/package.py
(cd downloads && sha256sum -c SHA256SUMS)
```

The script bundles the fonts and React UI, runs Go tests and builds static Go controllers for amd64 and arm64. It combines each one with the same GTK launcher, MPRIS module, icon, notices, guide and desktop entry. No maintainer scripts are required. The unsigned packages are in `downloads`. The Debian package version is `3.5.1`.

## Run from source and test

Install the dependencies of the matching package. Use an isolated desktop session for integration tests so the test player has a separate D-Bus name.

```sh
npm run build
go build -o out/soyes-dev .
go test -race ./...
go vet ./...
dbus-run-session -- /usr/bin/python3 -B tests/test_mpris.py
dbus-run-session -- /usr/bin/python3 -B tests/gtk_smoke.py "downloads/soyes_3.5.1_$(dpkg --print-architecture).deb"
```

The GTK smoke test needs a graphical display. It extracts the package to a temporary folder and supplies a generated file through a simulated folder choice. It exercises the real message bridge, playback, metadata, pause and controller shutdown. Use `out/pkg-amd64/usr/bin/soyes` or `out/pkg-arm64/usr/bin/soyes` to launch the corresponding staged desktop build.

For browser-based UI checks, install Playwright and Chromium in a Python environment.

```sh
python3 -m pip install playwright
python3 -m playwright install chromium
python3 tests/smoke.py ./out/soyes-dev
python3 tests/browser.py
```

Set `CHROME_BIN` to an existing Chromium executable if required. The browser harness uses fictional listening data, regenerates screenshots, checks desktop layouts and exercises room and queue actions. The smoke test uses generated WAV files, a disposable library and the real controller. The Go suite includes simulated Sonos responses, relay access checks and large catalogue tests.

`./out/soyes-dev -serve -data /path/to/test-profile` prints a private loopback URL for development. Keep the URL private. The browser-only session omits GTK folder selection, automatic SMB mounting and MPRIS. Optional waveform analysis for additional formats can use `SOYES_FFMPEG=/usr/bin/ffmpeg` with a trusted local installation.

## Rooms, sharing and video checks

Build the UI and `out/soyes-dev` first. The guest tests open an isolated loopback listener and use simulated playback. They exercise two separate links, voting, transport, the volume ceiling, disconnection and layouts from phone to tablet. Point `SOYES_BROWSER_TEST` at a Python executable with Playwright installed. Install Chromium or set `CHROME_BIN`. For WebKit, install the Playwright WebKit browser and set `SOYES_WEBKIT=1`.

```sh
node --test tests/*.mjs
SOYES_BROWSER_TEST="$(command -v python3)" go test -count=1 -v ./internal/party
ffmpeg -v error -f lavfi -i testsrc2=size=480x270:rate=25 -f lavfi -i sine=frequency=480:sample_rate=48000 -t 12 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -g 25 -c:a aac -ac 2 out/sample.mp4
SOYES_VIDEO="$PWD/out/sample.mp4" python3 tests/browser.py film.py
```

The video test uses generated sound and a simulated receiver. It checks the encoded notes, silence and soundtrack, calibration, pause, seek and cleanup. FFmpeg is used in this test, and the application uses its own [replaceable encoder](third_party/README.md). Physical speaker latency depends on the household.


### Video player regression checks

Run `tests/browser.py player.py` with the same Python environment as `film.py` for the built-in clip, single seek on release, room volume, subtitles, fullscreen frame checks and the tab-player controls. The source and speaker endpoints are simulated.

For a real encoder and decoder test, set `SOYES_WATCH_BROWSER` to the path to Python with Playwright, set `CHROME_BIN` to Chrome and make FFmpeg available. Run `go test -run TestWatch -v -count=1 .` in the repository root. Add `SOYES_TEST_CHROME_TAB=1` to share a generated clock and tone between two isolated headless Chrome tabs. This test measures picture delay, decodes the MP3 and verifies shutdown.

### Integrated YouTube player

Run `python tests/browser.py online_browser.py` to check search, retry, room confirmation, both media clocks, seeking, Measure and a timestamped link with simulated speakers. Set `SOYES_PLAYER_SHOTS` to an empty directory for screenshots. The fixture uses the bundled MP4. `go test ./internal/youtube` checks input parsing, format selection, track bounds and expired or closed session keys.

Set `SOYES_LIVE_VIDEO=1` only for an optional network check. This sends a query for the public Blender Foundation test film to YouTube, then loads and seeks the recording signed out. An unavailable video or connection can fail this check. The continuous integration tests use a local recording.

The packaged GTK smoke test with `SOYES_VIDEO` set also opens a local YouTube fixture, verifies MP3 output and picture movement, seeks and opens Measure.
