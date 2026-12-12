"""Run with dbus-run-session -- /usr/bin/python3 -B tests/test_mpris.py."""

import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from desktop import mpris
from gi.repository import Gio, GLib

V = GLib.Variant
TRACK = {
    "state": "PAUSED_PLAYBACK", "position": 37, "duration": 165, "volume": 21,
    "item": {"title": "Águas", "artist": "Sons", "album": "Mar", "kind": "track",
             "id": "server/private-name?", "uri": "https://example.org/private-token"},
}


class NoSession(unittest.TestCase):
    def test_without_a_bus(self):
        with patch.object(Gio, "bus_get_sync", side_effect=GLib.Error("No session")):
            player = mpris.Player(Mock(), Mock())
        self.assertIsNone(player.bus)
        player.update(TRACK)
        player.close()


@unittest.skipUnless(os.environ.get("DBUS_SESSION_BUS_ADDRESS"), "Use dbus-run-session")
class MediaKeys(unittest.TestCase):
    def setUp(self):
        self.window = Mock()
        self.commands = []
        self.player = mpris.Player(self.window,
                                   lambda action, args: self.commands.append((action, args)))
        self.addCleanup(self.player.close)
        bus = self.player.bus
        self.assertIsNotNone(bus)
        # Never send play/stop/quit to another running SoYes.
        owner = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus",
                              "org.freedesktop.DBus", "GetNameOwner", V("(s)", (mpris.BUS_NAME,)),
                              None, Gio.DBusCallFlags.NONE, 2000, None)
        self.assertEqual(owner.unpack()[0], bus.get_unique_name())
        self.destination = bus.get_unique_name()
        self.client = Gio.DBusConnection.new_for_address_sync(
            os.environ["DBUS_SESSION_BUS_ADDRESS"],
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
            Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        self.addCleanup(self.client.close_sync, None)
        self.player.update(TRACK)

    def call(self, method, params=None, interface=mpris.PLAYER):
        loop = GLib.MainLoop()
        replies = []

        def done(connection, result):
            replies.append(result)
            loop.quit()

        self.client.call(self.destination, mpris.PATH, interface, method, params, None,
                         Gio.DBusCallFlags.NONE, 2000, None, done)
        loop.run()
        return self.client.call_finish(replies[0]).unpack()

    def properties(self, interface=mpris.PLAYER):
        return self.call("GetAll", V("(s)", (interface,)), mpris.PROPERTIES)[0]

    def test_window_and_cleanup(self):
        self.assertEqual(self.properties(mpris.ROOT)["Identity"], "SoYes")
        self.call("Raise", interface=mpris.ROOT)
        self.call("Quit", interface=mpris.ROOT)
        self.window.present.assert_called_once_with()
        self.window.close.assert_called_once_with()
        self.player.close()
        with self.assertRaises(GLib.Error):
            self.properties()

    def test_metadata_and_idle(self):
        props = self.properties()
        tags = props["Metadata"]
        self.assertNotIn("private", str(tags))
        self.assertEqual(tags["xesam:title"], "Águas")
        self.assertEqual(tags["xesam:artist"], ["Sons"])
        self.assertEqual(tags["xesam:album"], "Mar")
        self.assertEqual(tags["mpris:length"], 165_000_000)
        self.assertEqual(props["PlaybackStatus"], "Paused")
        self.assertEqual(props["Position"], 37_000_000)
        self.assertEqual(props["Volume"], 0.21)
        self.player.update({})
        props = self.properties()
        self.assertFalse(props["CanPlay"])
        self.assertEqual(props["Metadata"], {})
        self.assertEqual(props["PlaybackStatus"], "Stopped")

    def test_transport(self):
        self.call("PlayPause")
        self.player.update(dict(TRACK, state="PLAYING"))
        self.call("PlayPause")
        self.call("Next")
        self.call("Previous")
        self.call("Stop")
        with self.assertRaises(GLib.Error):
            self.call("OpenUri", V("(s)", ("file:///tmp/some.mp3",)))
        self.assertEqual(self.commands, [(key, {}) for key in
                                         ("play", "pause", "next", "previous", "stop")])

    def test_seek_validates_track_and_microseconds(self):
        track = self.properties()["Metadata"]["mpris:trackid"]
        self.call("Seek", V("(x)", (-10_000_000,)))
        self.call("Seek", V("(x)", (-50_000_000,)))
        self.call("Seek", V("(x)", (150_000_000,)))
        self.call("SetPosition", V("(ox)", (track, 99_000_000)))
        self.call("SetPosition", V("(ox)", (track, 166_000_000)))
        self.call("SetPosition", V("(ox)", ("/stale", 20_000_000)))
        self.player.update(dict(TRACK, item={"kind": "radio", "title": "Live"}, duration=0))
        self.assertFalse(self.properties()["CanSeek"])
        self.call("Seek", V("(x)", (1_000_000,)))
        self.assertEqual(self.commands, [("seek", {"seconds": 27}), ("seek", {"seconds": 0}),
                                         ("next", {}), ("seek", {"seconds": 99})])

    def test_volume(self):
        self.player.update(dict(TRACK, mute=True))
        self.assertEqual(self.properties()["Volume"], 0)
        for n in (0.46, -0.2, 1.5):
            self.call("Set", V("(ssv)", (mpris.PLAYER, "Volume", V("d", n))), mpris.PROPERTIES)
        self.assertEqual(self.commands, [("volume", {"value": n}) for n in (46, 0, 100)])

    def test_partial_updates_and_seeked(self):
        events = []

        def record(bus, sender, path, interface, signal, params, data=None):
            events.append((signal, params.unpack()))

        subscription = self.client.signal_subscribe(
            self.destination, None, None, mpris.PATH, None, Gio.DBusSignalFlags.NONE, record)
        self.addCleanup(self.client.signal_unsubscribe, subscription)
        self.properties()  # Ensure the match rule reached the bus first.
        self.player.update(TRACK)
        self.player.update(dict(TRACK, position=61, volume=34))
        self.properties()
        self.assertEqual(events, [
            ("PropertiesChanged", (mpris.PLAYER, {"Volume": 0.34}, [])),
            ("Seeked", (61_000_000,)),
        ])


if __name__ == "__main__":
    unittest.main()
