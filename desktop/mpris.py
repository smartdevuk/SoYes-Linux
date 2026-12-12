"""MPRIS 2 controls for the output selected in SoYes. Runs on GTK's main loop."""

from hashlib import sha256
from math import isfinite

from gi.repository import Gio, GLib

ROOT = "org.mpris.MediaPlayer2"
PLAYER = ROOT + ".Player"
BUS_NAME = ROOT + ".SoYes"
PATH = "/org/mpris/MediaPlayer2"
PROPERTIES = "org.freedesktop.DBus.Properties"
SECOND = 1_000_000
V = GLib.Variant

NODE = Gio.DBusNodeInfo.new_for_xml(f"""
<node>
  <interface name="{ROOT}">
    <method name="Raise"/>
    <method name="Quit"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="{PLAYER}">
    <method name="Next"/>
    <method name="Previous"/>
    <method name="Pause"/>
    <method name="PlayPause"/>
    <method name="Stop"/>
    <method name="Play"/>
    <method name="Seek"><arg type="x" name="Offset" direction="in"/></method>
    <method name="SetPosition">
      <arg type="o" name="TrackId" direction="in"/>
      <arg type="x" name="Position" direction="in"/>
    </method>
    <method name="OpenUri"><arg type="s" name="Uri" direction="in"/></method>
    <signal name="Seeked"><arg type="x" name="Position"/></signal>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="Rate" type="d" access="readwrite"/>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="Metadata" type="a{{sv}}" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="Position" type="x" access="read">
      <annotation name="org.freedesktop.DBus.Property.EmitsChangedSignal" value="false"/>
    </property>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
</node>
""")

APP = {
    "CanQuit": V("b", True),
    "CanRaise": V("b", True),
    "HasTrackList": V("b", False),
    "Identity": V("s", "SoYes"),
    "DesktopEntry": V("s", "soyes"),
    "SupportedUriSchemes": V("as", []),
    "SupportedMimeTypes": V("as", []),
}


def _number(value):
    return value if isinstance(value, (int, float)) and 0 <= value < 2**43 else 0


def _metadata(item, length):
    # The session bus is shared. Never export a URI, relay token, artwork URL,
    # library path or raw Sonos ID. Some IDs are reused across stations.
    def label(field):
        text = item.get(field)
        if not isinstance(text, str) or "://" in text:
            return ""
        return text.replace("\0", "")[:1024].encode("utf-8", "replace").decode()

    title, artist, album = map(label, ("title", "artist", "album"))
    identity = "\0".join((str(item.get("id") or ""), title, artist, album))
    if not identity.strip("\0"):
        return None, {}
    track = "/SoYes/track/" + sha256(identity.encode("utf-8", "replace")).hexdigest()
    tags = {"mpris:trackid": V("o", track)}
    if title:
        tags["xesam:title"] = V("s", title)
    if artist:
        tags["xesam:artist"] = V("as", [artist])
    if album:
        tags["xesam:album"] = V("s", album)
    if length:
        tags["mpris:length"] = V("x", length)
    return track, tags


class Player:
    def __init__(self, window, command):
        self.window, self.command = window, command
        self.bus = self.owner = self.track = None
        self.registrations = []
        self.props = {}
        self.status = "Stopped"
        self.position = self.length = 0
        self.update({})
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            register = getattr(self.bus, "register_object_with_closures2", self.bus.register_object)
            for interface in NODE.interfaces:
                self.registrations.append(register(PATH, interface, self._call, self._get, self._set))
            self.owner = Gio.bus_own_name_on_connection(
                self.bus, BUS_NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, None)
        except GLib.Error:
            # Minimal Linux containers may have no session bus.
            self.close()

    def close(self):
        if self.owner:
            Gio.bus_unown_name(self.owner)
            self.owner = None
        for registration in self.registrations:
            self.bus.unregister_object(registration)
        self.registrations.clear()
        self.bus = None  # Gio shares the connection with GTK.

    def _position(self):
        if self.status == "Playing" and self.length:
            return min(self.length, self.position + GLib.get_monotonic_time() - self.timestamp)
        return self.position

    def update(self, state):
        """Publish state confirmed by the UI, including changes made on other controllers."""
        previous, expected = self.track, self._position()
        item = state.get("item")
        item = item if isinstance(item, dict) else {}
        self.length = int(_number(state.get("duration")) * SECOND)
        self.position = min(self.length, int(_number(state.get("position")) * SECOND))
        self.timestamp = GLib.get_monotonic_time()
        self.track, tags = _metadata(item, self.length)
        self.status = {"PLAYING": "Playing", "PAUSED_PLAYBACK": "Paused"}.get(
            state.get("state"), "Stopped") if self.track else "Stopped"
        volume = 0 if state.get("mute") else min(_number(state.get("volume")), 100)
        can_play = bool(self.track)
        can_skip = can_play and item.get("kind") not in ("radio", "tv", "lineIn")
        props = {
            "PlaybackStatus": V("s", self.status),
            "Metadata": V("a{sv}", tags),
            "Volume": V("d", volume / 100),
            "Rate": V("d", 1),
            "MinimumRate": V("d", 1),
            "MaximumRate": V("d", 1),
            "CanPlay": V("b", can_play),
            "CanPause": V("b", can_play),
            "CanSeek": V("b", can_skip and self.length > 0),
            "CanGoNext": V("b", can_skip),
            "CanGoPrevious": V("b", can_skip),
            "CanControl": V("b", True),
        }
        changed = {k: v for k, v in props.items() if self.props.get(k) != v}
        self.props = props
        if not self.bus:
            return
        try:
            if changed:
                self.bus.emit_signal(None, PATH, PROPERTIES, "PropertiesChanged",
                                     V("(sa{sv}as)", (PLAYER, changed, [])))
            # Speaker updates are rounded to seconds and may include network lag.
            if self.track and previous == self.track and abs(self.position - expected) > 1.5 * SECOND:
                self.bus.emit_signal(None, PATH, PLAYER, "Seeked", V("(x)", (self.position,)))
        except GLib.Error:
            self.close()

    def _get(self, connection, sender, path, interface, name):
        if interface == ROOT:
            return APP[name]
        if name == "Position":
            return V("x", self._position())
        return self.props[name]

    def _set(self, connection, sender, path, interface, name, value):
        n = value.unpack()
        if name == "Volume" and isfinite(n):
            self.command("volume", {"value": round(max(0, min(n, 1)) * 100)})
            return True
        if name == "Rate" and n == 0 and self.status == "Playing":
            self.command("pause", {})
        return name == "Rate" and n in (0, 1)

    def _call(self, connection, sender, path, interface, method, params, invocation):
        if method == "OpenUri" or (method == "PlayPause" and not self.track):
            invocation.return_dbus_error("org.freedesktop.DBus.Error.NotSupported",
                                         "Select media in SoYes first.")
            return
        if interface == ROOT:
            invocation.return_value(None)
            if method == "Raise":
                self.window.present()
            else:
                self.window.close()
            return
        if method == "PlayPause":
            method = "Pause" if self.status == "Playing" else "Play"
        if method in ("Seek", "SetPosition") and self.props["CanSeek"].unpack():
            if method == "Seek":
                target = max(0, self._position() + params.unpack()[0])
                if target > self.length:
                    self.command("next", {})
                else:
                    self.command("seek", {"seconds": target // SECOND})
            else:
                track, target = params.unpack()
                if track == self.track and 0 <= target <= self.length:
                    self.command("seek", {"seconds": target // SECOND})
        elif method in ("Next", "Previous") and self.props["CanGo" + method].unpack():
            self.command(method.lower(), {})
        elif ((method == "Play" and self.track and self.status != "Playing")
              or (method == "Pause" and self.status == "Playing")
              or (method == "Stop" and self.status != "Stopped")):
            self.command(method.lower(), {})
        invocation.return_value(None)
