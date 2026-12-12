package audio

import (
	"encoding/binary"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"net/netip"
	"net/url"
	"os"
	"strings"
	"testing"
	"time"

	"soyes/internal/model"
)

// Keep the fixed port isolated from other test processes on this machine.
func loopbackRoute(netip.Addr) (netip.Addr, error) {
	pid := os.Getpid()
	return netip.AddrFrom4([4]byte{127, 42, byte(pid >> 8), byte(pid)}), nil
}

func TestRelayConfiguration(t *testing.T) {
	e := New(nil)
	defer e.Close()
	host := netip.MustParseAddr("192.168.12.9")
	if err := e.ConfigureRelay("  " + host.String() + "  "); err != nil {
		t.Fatal(err)
	}
	for _, bad := range []string{
		"0.0.0.0", "127.0.0.1", "1.1.1.1", "255.255.255.255", "169.254.10.2", "100.115.92.202",
		"::1", "fd00::7", "::ffff:192.168.1.1", "router.lan", "192.168.12.9:8787", "http://192.168.12.9", "192.168.12.9/a",
	} {
		if err := e.ConfigureRelay(bad); err == nil || e.relayHost != host {
			t.Errorf("bad relay host did not preserve settings: %s", bad)
		}
	}
	e.route = loopbackRoute
	for _, dest := range []string{"127.0.0.1", "1.1.1.1", "100.115.92.194", host.String()} {
		if _, err := e.listen(dest); err == nil {
			t.Errorf("accepted invalid speaker %s", dest)
		}
	}
	if len(e.servers) != 0 {
		t.Fatal("configuring the relay must not open any ports")
	}
	e.Close()
	if err := e.ConfigureRelay(""); err != errClosed {
		t.Fatal(err)
	}
}

func TestCrostiniForwarding(t *testing.T) {
	const host, speaker = "192.168.22.33", "192.168.22.72"
	e, item := library(t)
	e.route = loopbackRoute
	if err := e.ConfigureRelay(host); err != nil {
		t.Fatal(err)
	}
	// Preserve the original Host, as a TCP port forward does. Loopback is
	// authorised only here to stand in for a real Sonos on the test network.
	local, _ := loopbackRoute(netip.Addr{})
	e.peers[netip.MustParseAddr("127.0.0.1")] = true
	e.peers[local] = true
	client := &http.Client{Transport: &http.Transport{}, Timeout: 3 * time.Second}
	defer client.CloseIdleConnections()
	const advertised = host + ":8787"
	destination := netip.AddrPortFrom(local, RelayPort).String()
	prepare := func() *url.URL {
		t.Helper()
		out, err := e.Prepare(speaker, []model.Item{item}, false, true)
		if err != nil {
			t.Fatal(err)
		}
		u, err := url.Parse(out[0].URI)
		if err != nil || u.Host != advertised || u.Scheme != "http" || len(u.Path) != len("/.mp3")+48 {
			t.Fatalf("unexpected advertised URL %v", u)
		}
		if got := e.Restore(model.Item{URI: u.String()}); got.ID != item.ID {
			t.Fatal("forwarded item lost catalogue ID")
		}
		return u
	}
	check := func(host, path string, want int) {
		t.Helper()
		req, err := http.NewRequest(http.MethodGet, "http://"+destination+path, nil)
		if err != nil {
			t.Fatal(err)
		}
		req.Host = host
		req.Header.Set("Range", "bytes=2-5")
		res, err := client.Do(req)
		if err != nil {
			t.Fatal(err)
		}
		defer res.Body.Close()
		b, err := io.ReadAll(res.Body)
		if err != nil || res.StatusCode != want || want == 206 && string(b) != "2345" {
			t.Fatalf("GET %s %s returned %d %q (%v)", host, path, res.StatusCode, b, err)
		}
	}
	first := prepare()
	check(advertised, first.Path, 206)
	check(destination, first.Path, 404)
	for _, bad := range []string{"/", "/api", "/audio/" + item.ID, "/cover/" + item.ID, "/etc/passwd", first.Path + "?more=1"} {
		check(advertised, bad, 404)
	}
	if err := e.ConfigureRelay(host); err != nil || prepare().Path != first.Path {
		t.Fatal("saving unchanged settings invalidated working URLs")
	}
	stale, err := e.listen(speaker)
	if err != nil {
		t.Fatal(err)
	}
	if err = e.ConfigureRelay(""); err != nil {
		t.Fatal(err)
	}
	if _, err = e.issue(stale, item.ID, ".mp3"); err == nil {
		t.Fatal("issued a track on an expired listener")
	}
	if original := e.Restore(model.Item{URI: first.String()}); original.ID == item.ID {
		t.Fatal("expired listener still recognised after disabling relay")
	}
	if conn, err := net.DialTimeout("tcp4", destination, time.Second); err == nil {
		conn.Close()
		t.Fatal("fixed port stayed open")
	}
	desktop, err := e.listen(speaker)
	if err != nil || desktop.addr == destination || desktop.host != local {
		t.Fatal("did not return to automatic routing", err)
	}
	if err = e.ConfigureRelay(host); err != nil {
		t.Fatal(err)
	}
	second := prepare()
	check(advertised, first.Path, 404)
	check(advertised, second.Path, 206)
}

func TestCrostiniGateway(t *testing.T) {
	route := func(ip string) string {
		b := netip.MustParseAddr(ip).As4()
		return fmt.Sprintf("eth0 00000000 %08X 0003 0 0 0 00000000 0 0 0\n", binary.NativeEndian.Uint32(b[:]))
	}
	routes := route("100.115.92.193") + route("100.115.92.241") +
		route("100.115.92.65") + route("100.115.92.113") +
		route("100.115.92.33") + route("100.115.92.129") + route("192.168.1.1")
	for ip, want := range map[string]string{
		"100.115.92.201": "100.115.92.193", "100.115.92.246": "100.115.92.241",
		"100.115.92.76": "100.115.92.65", "100.115.92.120": "100.115.92.113",
		"100.115.92.37": "", "100.115.92.133": "", "100.115.93.201": "", "192.168.1.15": "",
		"100.115.92.215": "", "100.115.92.193": "",
	} {
		got := guestGateway(netip.MustParseAddr(ip), routes)
		if got.IsValid() != (want != "") || got.IsValid() && got.String() != want {
			t.Errorf("gateway for %s = %v, want %s", ip, got, want)
		}
	}
	e, item := library(t)
	guest := netip.MustParseAddr("100.115.92.203")
	for _, rows := range []string{"", "not a route", strings.ReplaceAll(routes, "0003", "0001"), strings.ReplaceAll(routes, "00000000", "00000001")} {
		if guestGateway(guest, rows).IsValid() {
			t.Fatal("authorised proxy without a valid default route")
		}
	}
	e.route = func(netip.Addr) (netip.Addr, error) { return guest, nil }
	if _, err := e.listen("192.168.1.14"); err == nil || !strings.Contains(err.Error(), "8787") {
		t.Fatal("automatic routing should not advertise the guest's shared address", err)
	}
	if err := e.ConfigureRelay("192.168.1.18"); err != nil {
		t.Fatal(err)
	}
	// Use a synthetic listener to exercise source checks for the real
	// Crostini subnet without needing a ChromeOS interface in CI.
	srv := &endpoint{host: e.relayHost, addr: "192.168.1.18:8787", gateway: guestGateway(guest, routes)}
	e.servers[srv.host] = srv
	defer delete(e.servers, srv.host)
	e.Allow("192.168.1.14")
	path, err := e.issue(srv, item.ID, ".mp3")
	if err != nil {
		t.Fatal(err)
	}
	for _, c := range []struct {
		peer, host, path string
		want             int
	}{
		{"192.168.1.14", srv.addr, path, 200},
		{"192.168.1.15", srv.addr, path, 404},
		{"100.115.92.193", srv.addr, path, 200},
		{"100.115.92.193", "", path, 404},
		{"100.115.92.193", srv.addr, "/audio/" + item.ID, 404},
		{"100.115.92.194", srv.addr, path, 404},
		{"100.115.92.209", srv.addr, path, 404},
		{"8.8.8.8", srv.addr, path, 404},
	} {
		req := httptest.NewRequest(http.MethodHead, c.path, nil)
		req.Host, req.RemoteAddr = c.host, c.peer+":54010"
		req.Header.Set("X-Forwarded-For", "192.168.1.14")
		w := httptest.NewRecorder()
		e.serve(srv, w, req)
		if w.Code != c.want {
			t.Fatalf("peer %s host %q path %s got %d, want %d", c.peer, c.host, c.path, w.Code, c.want)
		}
	}
}
