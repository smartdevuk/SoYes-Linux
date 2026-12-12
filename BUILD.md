# Building SoYes for Linux

Use a Linux host with Go 1.25.5 or newer, Node.js 22 or newer, npm, Python 3.11+, dpkg-deb and xz. The Linux launcher uses the system Python, GTK 3 and WebKitGTK 4.1. Dependencies are listed in [the packaging script](tools/package.py). Desktop-file-utils provides optional launcher validation.

## Package both architectures

Run in the project root.

```sh
npm ci
python3 tools/package.py
(cd downloads && sha256sum -c SHA256SUMS)
```

The script bundles the fonts and React UI, runs Go tests and builds static Go controllers for amd64 and arm64. It combines each one with the same GTK launcher, MPRIS module, icon, notices, guide and desktop entry. No maintainer scripts are required. The unsigned packages are in `downloads`. The Debian package version is `0.1.0~preview1`.

## Run from source and test

Install the dependencies of the matching package. Use an isolated desktop session for integration tests so the test player has a separate D-Bus name.

```sh
npm run build
go build -o out/soyes-dev .
go test -race ./...
go vet ./...
dbus-run-session -- /usr/bin/python3 -B tests/test_mpris.py
dbus-run-session -- /usr/bin/python3 -B tests/gtk_smoke.py "downloads/soyes_0.1.0_$(dpkg --print-architecture).deb"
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
