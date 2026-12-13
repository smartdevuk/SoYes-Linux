"""Run a disposable copy of the native Linux app in a dedicated desktop session.

Usage: dbus-run-session -- /usr/bin/python3 -B tests/gtk_smoke.py PATH_TO_DEB
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import traceback
import wave
import base64

tmp = tempfile.TemporaryDirectory()
base = Path(tmp.name)
os.environ["XDG_CONFIG_HOME"] = str(base / "profile")
subprocess.run(["dpkg-deb", "-x", sys.argv[1], base], check=True)
sys.path.insert(0, str(base / "usr/lib/soyes"))
from launcher import GLib, SoYes, WebKit2, share_uri

assert share_uri("//NAS/Old #1/AB%CD") == "smb://NAS/Old%20%231/AB%25CD"
for path in ("//user@server/folder", "//host/../path", "//host/share/..", "https://example.com/"):
    try:
        share_uri(path)
        raise AssertionError("bad network path was accepted")
    except ValueError:
        pass
folder = base / "Music"
folder.mkdir()
with wave.open(str(folder / "Native Test.wav"), "wb") as wav:
    wav.setparams((1, 2, 44100, 0, "NONE", "NONE"))
    wav.writeframes(b"\x00\x00" * 44100 * 60)

app = SoYes()
# Exercise both directions of the GTK message bridge without opening a chooser.
app.choose_folder = lambda reply: reply({"path": str(folder)})
passed = False
step = 0
checks = [
    ("document.querySelector('.nav [title=Settings]')", "document.querySelector('.nav [title=Settings]').click()"),
    ("document.querySelector('.setup')", "clickText('Add music')"),
    ("document.querySelector('[title=\"Choose a folder\"]')", "document.querySelector('[title=\"Choose a folder\"]').click()"),
    ("document.querySelector('[aria-label=\"Folder path\"]')?.value.endsWith('/Music')", "clickText('Save & scan')"),
    ("document.querySelector('.setup')?.innerText.toLowerCase().includes('1 song')", "document.querySelector('.nav [title=Speakers]').click()"),
    ("document.querySelector('button.pc')", "document.querySelector('button.pc').click()"),
    ("document.querySelector('button.pc.lit')", "document.querySelector('.nav [title=Music]').click()"),
    ("button('Songs')", "clickText('Songs')"),
    ("document.querySelector('.row .rowplay')", "document.querySelector('.row .rowplay').click()"),
    ("document.querySelector('footer [title=Pause]') && document.querySelector('footer .time').innerText !== '0:00'", ""),
    ("document.querySelector('footer [title=Play]')", ""),
]


if os.environ.get("SOYES_VIDEO"):
    video = base64.b64encode(Path(os.environ["SOYES_VIDEO"]).read_bytes()).decode("ascii")
    engine = Path(__file__).with_name("gtk_video.js").read_text().replace("__MOVIE__", video)
    checks.extend([("true",engine), ("window.videoCheck === 'PASS'", ""),
                   ("window.videoCheck === 'Confirm room'", "document.querySelector('.videoSync .cue .primary').click()"),
                   ("window.videoCheck === 'ONLINE PASS'", "")])


def tick():
    if not (app.view and app.view.get_uri()):
        return True
    guard, action = checks[step]
    js = """(() => {
      const button = (text) => [...document.querySelectorAll('button')].find(b => b.innerText.trim() === text);
      const clickText = (text) => button(text).click();
      if (!(%s)) return false;
      %s
      return true;
    })()""" % (guard, action)
    app.view.evaluate_javascript(js, -1, None, None, None, result, None)
    return False


def result(view, response, _):
    global step, passed
    try:
        if view.evaluate_javascript_finish(response).to_boolean():
            if step == 9:
                assert app.player.status == "Playing", app.player.status
                app.control("pause", {})
            if step == 10:
                assert app.player.status == "Paused", app.player.status
            if step == 12:
                injected = WebKit2.UserScript.new(
                    Path(__file__).with_name("gtk_youtube.js").read_text(),
                    WebKit2.UserContentInjectedFrames.TOP_FRAME, WebKit2.UserScriptInjectionTime.START,
                    None, None)
                view.get_user_content_manager().add_script(injected)
                view.reload()
            if step == len(checks)-1:
                passed = True
                app.window.destroy()
                return
            step += 1
        GLib.timeout_add(230, tick)
    except Exception:
        traceback.print_exc()
        app.window.destroy()


def timeout():
    print("Timed out at step", step, flush=True)
    if app.view:
        def explain(view, response, _):
            print(view.evaluate_javascript_finish(response).to_string()[-850:])
            app.window.destroy()
        app.view.evaluate_javascript("window.videoCheck || document.body.innerText", -1, None, None, None, explain, None)
    else:
        app.window.destroy()


GLib.timeout_add(400, tick)
GLib.timeout_add_seconds(70, timeout)
app.run([])
assert passed and app.proc.poll() == 0, (step, app.proc.poll())
print("PASS packaged GTK/WebKit app, folder bridge, scan, WAV playback, desktop pause and shutdown")
if os.environ.get("SOYES_VIDEO"):
    print("PASS GTK WebKit MP4 playback, audio worklet, MP3 encoding and YouTube fixture with seek and Measure")
