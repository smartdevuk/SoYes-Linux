"""Create installable Linux packages for both 64-bit Chromebook architectures."""
from hashlib import sha256
from pathlib import Path
import os
import json
import shutil
import subprocess
import re

os.chdir(Path(__file__).resolve().parents[1])
version = json.loads(Path('package.json').read_text())['version']
out = Path('out')
downloads = Path('downloads')
for path in (out, downloads):
    path.mkdir(exist_ok=True)

os.environ.setdefault("SOURCE_DATE_EPOCH", "1797033600")


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def notice(text, license):
    return '\n\n' + text + '\n' + ('=' * len(text)) + '\n\n' + license.read_text(encoding='utf8').strip()

def licenses():
    data = 'SoYes ' + version + ' • Open source licences\n\n' + Path('LICENSE').read_text(encoding='utf8') + '\nThird-party notices'
    go = Path(subprocess.check_output(['go', 'env', 'GOROOT'], text=True).strip())
    data += notice('Go runtime and standard library', go / 'LICENSE')
    for dep in re.findall(r'^\s*([^\s]+) v[0-9].*$', Path('go.mod').read_text(), flags=re.M):
        module = Path(subprocess.check_output(['go', 'list', '-m', '-f', '{{.Dir}}', dep], text=True).strip())
        path = next(p for p in (module/'LICENSE', module/'UNLICENSE', module/'LICENSE.txt',module/'LICENSE.md') if p.exists())
        data += notice(dep, path)
    for dep in ['react','react-dom','scheduler','qrcode.react','lucide-react','media-captions','@fontsource-variable/inter',
                '@fontsource-variable/space-grotesk','@fontsource/ibm-plex-mono']:
        data += notice(dep, Path('node_modules')/dep/'LICENSE')
    data += '\n\nQR Code generator library (TypeScript)\nCopyright (c) Project Nayuki. MIT licence as reproduced above.\n'
    data += notice('LAME / @breezystack/lamejs 1.2.7 (LGPL) · https://lame.sourceforge.io/',Path('node_modules/@breezystack/lamejs/LICENSE'))
    data += '\nThe unmodified encoder is a separate script. To replace it, see third_party/README.md in the source repository.\n'
    data += notice('GNU Lesser General Public License v3', Path('third_party/LGPL-3.0.txt'))
    data += notice('GNU General Public License v3', Path('third_party/GPL-3.0.txt'))
    Path('NOTICES.txt').write_text(data + '\n', encoding='utf8')

def build(arch):
    pkg = out / ('pkg-' + arch)
    if pkg.exists():
        shutil.rmtree(pkg)
    doc = pkg / 'usr/share/doc/soyes'
    lib = pkg / 'usr/lib/soyes'
    (pkg / 'DEBIAN').mkdir(parents=True)
    lib.mkdir(parents=True)
    doc.mkdir(parents=True)
    env = {**os.environ, 'GOARCH': arch, 'GOOS': 'linux', 'CGO_ENABLED': '0'}
    core = lib / 'soyes-core'
    run('go', 'build', '-buildvcs=false', '-trimpath', '-ldflags', '-s -w', '-o', core, '.', env=env)
    core.chmod(0o755)
    for src, dest in [
        ('desktop/soyes', pkg / 'usr/bin/soyes'),
        ('desktop/launcher.py', lib / 'launcher.py'),
        ('desktop/mpris.py', lib / 'mpris.py'),
        ('desktop/soyes.desktop', pkg / 'usr/share/applications/soyes.desktop'),
        ('desktop/soyes.png', pkg / 'usr/share/icons/hicolor/256x256/apps/soyes.png'),
        ('web/logo.svg', pkg / 'usr/share/icons/hicolor/scalable/apps/soyes.svg'),
        ('GUIDE.md', doc / 'GUIDE.md'),
        ('NOTICES.txt', doc / 'copyright'),
    ]:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        dest.chmod(0o755 if dest.name == 'soyes' else 0o644)
    size = sum((f.stat().st_size+1023)//1024 for f in pkg.rglob('*') if f.is_file())
    (pkg / 'DEBIAN/control').write_text(f"""Package: soyes
Version: {version}~preview1
Architecture: {arch}
Section: sound
Priority: optional
Maintainer: smartdevuk <smartdevuk@users.noreply.github.com>
Homepage: https://github.com/smartdevuk/SoYes-Linux
Installed-Size: {size}
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-3.0, gir1.2-webkit2-4.1 (>= 2.40), gstreamer1.0-plugins-base, gstreamer1.0-plugins-good, gstreamer1.0-libav, gvfs-backends, gvfs-fuse, ca-certificates, xdg-utils
Recommends: gstreamer1.0-pulseaudio, gstreamer1.0-plugins-bad, dbus-user-session
Description: Local music library and independent multi-room Sonos controller
 Play music, podcasts, radio and audiobooks. Browse mounted shares,
 group speakers and move playback from a Linux desktop or Chromebook.
""", encoding='utf-8')
    package = downloads / f'soyes_{version}_{arch}.deb'
    run('dpkg-deb', '--root-owner-group', '-Zxz', '-z6', '--build', pkg, package)
    run('dpkg-deb', '--info', package, stdout=subprocess.DEVNULL)
    return sha256(package.read_bytes()).hexdigest() + '  ' + package.name + '\n'


run('npm', 'run', 'build')
run('go', 'test', './...')
if shutil.which('desktop-file-validate'):
    run('desktop-file-validate', 'desktop/soyes.desktop')
licenses()
checks = ''.join(build(arch) for arch in ('amd64', 'arm64'))
(downloads / 'SHA256SUMS').write_text(checks, encoding='ascii')
print(checks)
