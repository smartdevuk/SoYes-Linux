#!/usr/bin/python3
"""SoYes Linux shell. Only the bundled app can request native actions."""
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
from urllib.parse import quote, urlsplit

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gio, GLib, Gtk, WebKit2, Gdk
from mpris import Player

HERE = Path(__file__).resolve().parent


def share_uri(path):
    """Encode a canonical //server/share path without interpreting credentials."""
    host, sep, tail = path[2:].partition("/")
    if not path.startswith("//") or not sep or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", host):
        raise ValueError("Enter a network folder without login details.")
    if any(part.strip() in ("", ".", "..") for part in tail.split("/")) or "\\" in tail:
        raise ValueError("Invalid folder in network path.")
    return "smb://" + host + "/" + quote(tail, safe="/")


class SoYes(Gtk.Application):
    def __init__(self, server=HERE / "soyes-core"):
        super().__init__(application_id="uk.smartdev.SoYes")
        self.server = server
        self.window = self.proc = self.player = self.view = None
        self.origin = ""
        self.closing = False

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        self.window = Gtk.ApplicationWindow(application=self, title="SoYes")
        self.window.set_icon_name("soyes")
        self.window.set_default_size(1230, 775)
        self.window.set_size_request(780, 550)
        self.window.maximize()
        self.window.connect("destroy", self.shutdown_window)
        self.window.connect("window-state-event", self.movie_state)
        self.window.add(Gtk.Label(label="Starting SoYes…"))
        self.window.show_all()
        try:
            self.proc = subprocess.Popen([self.server, "-desktop"], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except OSError as error:
            self.fail(str(error))
            return
        threading.Thread(target=self.read_backend, daemon=True).start()

    def read_backend(self):
        line = self.proc.stdout.readline().strip()
        if re.fullmatch(r"http://127\.0\.0\.1:[0-9]+/\?session=[a-f0-9]{64}", line):
            GLib.idle_add(self.open_app, line)
        err = self.proc.stderr.read()
        self.proc.wait()
        GLib.idle_add(self.fail, err[:500] or "The SoYes controller stopped. Reopen the app to reconnect.")

    def fail(self, reason):
        if self.closing:
            return
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE, text="SoYes could not continue")
        dialog.format_secondary_text(reason)
        dialog.run()
        dialog.destroy()
        self.window.destroy()

    def open_app(self, link):
        if self.closing:
            return
        self.origin = link.partition("/?")[0] + "/"
        context = WebKit2.WebContext.new_ephemeral()
        self.view = WebKit2.WebView.new_with_context(context)
        dark = Gdk.RGBA()
        dark.parse("#090c11")
        self.view.set_background_color(dark)
        self.view.get_settings().set_media_playback_requires_user_gesture(False)
        self.view.connect("decide-policy", self.policy)
        self.view.connect("context-menu", lambda *args: True)
        self.view.connect("web-process-terminated", lambda *args: self.fail("The interface stopped. Reopen SoYes."))
        manager = self.view.get_user_content_manager()
        manager.connect("script-message-received::soyes", self.message)
        manager.register_script_message_handler("soyes")
        self.player = Player(self.window, self.control)
        self.window.get_child().destroy()
        self.window.add(self.view)
        self.window.show_all()
        self.view.load_uri(link)
        self.view.grab_focus()

    def policy(self, view, decision, kind):
        if kind == WebKit2.PolicyDecisionType.NEW_WINDOW_ACTION:
            decision.ignore()
            return True
        if kind == WebKit2.PolicyDecisionType.NAVIGATION_ACTION:
            uri = decision.get_navigation_action().get_request().get_uri()
            if not uri.startswith(self.origin) or urlsplit(uri).path != "/":
                decision.ignore()
                return True
        return False

    def dispatch(self, name, data):
        if not self.closing and (self.view.get_uri() or "").startswith(self.origin):
            script = "window.dispatchEvent(new CustomEvent(" + json.dumps(name) + ", {detail:" + json.dumps(data) + "}))"
            self.view.evaluate_javascript(script, -1, None, None, None, None, None)

    def movie_state(self, _window, event):
        if self.view and event.changed_mask & Gdk.WindowState.FULLSCREEN:
            self.dispatch("soyes-fullscreen", bool(event.new_window_state & Gdk.WindowState.FULLSCREEN))
        return False

    def control(self, action, args):
        self.dispatch("soyes-control", {"action": action, "args": args})

    def message(self, manager, result):
        if self.closing or not (self.view.get_uri() or "").startswith(self.origin):
            return
        request = json.loads(result.get_js_value().to_string())
        op = request["op"]
        if op == "state":
            self.player.update(request)
            return

        def reply(data=None, error=None):
            self.dispatch("soyes-result", {"id": request["id"], "data": data, "error": error})

        try:
            if op == "movieScreen":
                mode = request.get("mode")
                if mode == "enter":
                    self.window.fullscreen()
                elif mode == "leave":
                    self.window.unfullscreen()
                active = bool(self.window.get_window().get_state() & Gdk.WindowState.FULLSCREEN)
                reply(active if mode == "query" else mode == "enter")
            elif op == "mount":
                self.mount(share_uri(request["share"]), reply)
            elif op == "folder":
                self.choose_folder(reply)
            elif op == "opml":
                self.save_opml(request["xml"], reply)
            else:
                reply(error="Unknown desktop action.")
        except (GLib.Error, ValueError, OSError) as error:
            reply(error=str(error))

    def choose_folder(self, reply):
        dialog = Gtk.FileChooserDialog(title="Choose a library folder", transient_for=self.window,
                                       action=Gtk.FileChooserAction.SELECT_FOLDER)
        dialog.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Select", Gtk.ResponseType.OK)
        dialog.set_local_only(False)
        try:
            if dialog.run() != Gtk.ResponseType.OK:
                return reply()
            file = dialog.get_file()
            if file and file.get_path():
                return reply({"path": file.get_path()})
            if file and file.has_uri_scheme("smb"):
                return self.mount(file.get_uri(), reply)
            reply(error="Select a folder accessible from Linux.")
        finally:
            dialog.destroy()

    def mount(self, uri, reply):
        source = Gio.File.new_for_uri(uri)
        operation = Gtk.MountOperation.new(self.window)

        def ready(file, result):
            try:
                file.mount_enclosing_volume_finish(result)
            except GLib.Error as err:
                if not err.matches(Gio.io_error_quark(), Gio.IOErrorEnum.ALREADY_MOUNTED):
                    return reply(error="Couldn’t mount the share. " + err.message + " Try its LAN IP or choose a mounted folder.")
            # Give the user's GVfs FUSE bridge time to expose the mount.
            def resolve(retries=15):
                path = Gio.File.new_for_uri(uri).get_path()
                if path:
                    reply({"path": path})
                elif retries:
                    GLib.timeout_add(200, resolve, retries - 1)
                else:
                    reply(error="Linux can’t see this share as a folder. Restart Linux after installing GVfs, or choose a mounted folder.")
                return False
            resolve()

        source.mount_enclosing_volume(Gio.MountMountFlags.NONE, operation, None, ready)

    def save_opml(self, xml, reply):
        dialog = Gtk.FileChooserDialog(title="Export subscriptions", transient_for=self.window,
                                       action=Gtk.FileChooserAction.SAVE)
        dialog.add_buttons("_Cancel", Gtk.ResponseType.CANCEL, "_Save", Gtk.ResponseType.OK)
        dialog.set_do_overwrite_confirmation(True)
        dialog.set_current_name("SoYes-subscriptions.opml")
        try:
            if dialog.run() != Gtk.ResponseType.OK:
                return reply(False)
            destination = dialog.get_file()
            destination.replace_contents(xml.encode("utf-8"), None, False,
                                         Gio.FileCreateFlags.PRIVATE | Gio.FileCreateFlags.REPLACE_DESTINATION, None)
            reply(True)
        finally:
            dialog.destroy()

    def shutdown_window(self, *args):
        self.closing = True
        if self.player:
            self.player.close()
        if self.proc:
            self.proc.stdin.close()
            try:
                self.proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                self.proc.wait(timeout=2)


if __name__ == "__main__":
    GLib.set_prgname("soyes")
    GLib.set_application_name("SoYes")
    sys.exit(SoYes().run(sys.argv))
