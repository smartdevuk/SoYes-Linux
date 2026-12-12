package catalog

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestParseShare(t *testing.T) {
	for input, want := range map[string]string{
		`\\NAS\Music\Pop\`:              "//NAS/Music/Pop",
		"//nas.local/100% #1 + %20":     "//nas.local/100% #1 + %20",
		"smb://192.168.0.8/Audio/Books": "//192.168.0.8/Audio/Books",
		"SMB://NAS/Hi%20Fi/%23%2520+":   "//NAS/Hi Fi/#%20+",
	} {
		if got, ok := ParseShare(input); !ok || got != want {
			t.Errorf("ParseShare(%q) = %q, %v, want %q", input, got, ok, want)
		}
	}
	for _, input := range []string{
		"", "//", "///", "//NAS", "//NAS/", "//NAS/..", "//NAS/./audio", "//NAS/Music//Pop",
		"//user@NAS/share", "//nas:999/share", "smb://user:pass@nas/music", "smb://nas:445/music",
		"smb://nas/music#user", "smb://nas/music?user=x", "smb://nas/music/%2e%2e", "smb://nas/Pop%2Fsecret",
		"smb://nas/music/%5C", "smb://nas/Bad%00Name", "smb://nas/music%", "//127.0.0.1/Music",
		"//8.8.8.8/Music", "//NAS/Music\n", `\\?\UNC\NAS\Music`, "http://nas/Music", "/mnt/music",
	} {
		if got, ok := ParseShare(input); ok {
			t.Errorf("accepted %q as %q", input, got)
		}
	}
}

func TestLinuxSourceValidation(t *testing.T) {
	c := New(t.TempDir())
	for _, roots := range [][]root{
		{{Path: "//NAS/Music"}}, {{Path: `\\NAS\Music`}}, {{Path: "smb://NAS/Music"}},
		{{Path: "music"}}, {{Path: "/mnt/music", Share: "smb://user:secret@nas/music"}},
		{{Path: "/mnt/a", Share: "//NAS/Music"}, {Path: "/mnt/b", Share: `\\nas\music`}},
	} {
		data, _ := json.Marshal(map[string]any{"roots": roots})
		_, err := c.Call("catalog.scan", data)
		if err == nil || strings.Contains(err.Error(), "secret") {
			t.Fatalf("invalid or sensitive validation result for %v: %v", roots, err)
		}
	}
}

func TestGVFSSuggestion(t *testing.T) {
	c := New(t.TempDir())
	const mount = "/run/user/1000/gvfs/smb-share:"
	for path, want := range map[string]string{
		mount + "server=nas,share=My%20Music,user=me/A + %20": "//nas/My Music/A + %20",
		mount + "domain=work,share=Books,server=nas.local":    "//nas.local/Books",
		mount + "server=nas,share=Music,port=1445":            "",
		mount + "server=nas,share=Music%2FSecret":             "",
		mount + "server=nas,share=..":                         "",
		mount + "server=nas,server=other,share=Music":         "",
		mount + "share=Music":                                 "",
		"/mnt/chromeos/MyFiles/Music":                         "",
	} {
		suggested := call(t, c, "catalog.suggestShare", map[string]string{"path": path}).(map[string]string)
		if suggested["share"] != want {
			t.Errorf("suggested %q for %q, want %q", suggested["share"], path, want)
		}
	}
	dir := filepath.Join(t.TempDir(), "gvfs", "smb-share:server=nas,share=Music", "Pop")
	write(t, dir, "One.mp3", nil)
	if st := scan(t, c, []root{{Path: dir}}); st.Roots[0].Share != "//nas/Music/Pop" || st.Tracks != 1 {
		t.Fatal(st)
	}
	if st := scan(t, c, []root{{Path: dir, Share: "//other/Audio"}}); st.Roots[0].Share != "//other/Audio" {
		t.Fatal(st)
	}
}

func TestMappedRootsRoundTripAndPlaylists(t *testing.T) {
	state, dir := t.TempDir(), t.TempDir()
	books := filepath.Join(dir, "Books")
	track := write(t, dir, "A & B/#1 + 100%20.mp3", nil)
	book := write(t, books, "Story/01.m4b", nil)
	literalSlash := write(t, dir, `A\B.mp3`, nil)
	write(t, dir, "Mix.m3u8", []byte(`\\NAS\Audio\A & B\#1 + 100%20.mp3
smb://nas/Audio/A%20%26%20B/%231%20%2B%20100%2520.mp3
//other/Audio/A & B/#1 + 100%20.mp3
//NAS/Audio/../Audio/A & B/#1 + 100%20.mp3
`))
	roots := []root{{Path: dir, Share: `\\NAS\Audio`}, {Path: books, Share: "smb://nas/Audio/Stories", Kind: "book"}}
	c := New(state)
	st := scan(t, c, roots)
	if st.Tracks != 2 || st.Books != 1 || st.Playlists != 1 || len(st.Errors) != 0 {
		t.Fatal(st)
	}
	c = New(state)
	if got := c.getStatus().Roots[0].Share; got != "//NAS/Audio" {
		t.Fatalf("canonical share missing after restart: %q", got)
	}
	for local, want := range map[string]string{
		track: "//NAS/Audio/A & B/#1 + 100%20.mp3",
		book:  "//nas/Audio/Stories/Story/01.m4b",
	} {
		unc, ok := c.ShareFile(localID(local))
		if !ok || unc != want {
			t.Fatalf("mapped %q to %q, want %q", local, unc, want)
		}
		if got, ok := c.FindFile(strings.Replace(unc, "NAS", "nas", 1)); !ok || got.ID != localID(local) {
			t.Fatalf("reverse mapping failed for %q", unc)
		}
	}
	for _, unc := range []string{"//nas/Audio/Books/Story/01.m4b", "//nas/Audio/Stories2/Story/01.m4b", "//nas/Audio/../Audio/Stories/Story/01.m4b"} {
		if _, ok := c.FindFile(unc); ok {
			t.Errorf("accepted unindexed share path %q", unc)
		}
	}
	if _, ok := c.ShareFile(localID(literalSlash)); ok {
		t.Fatal("backslash in filename must not become a separator")
	}
	playlist := call(t, c, "catalog.list", query{View: "playlists"}).(page).Items[0]
	if p := call(t, c, "catalog.list", query{Parent: playlist.ID}).(page); p.Total != 2 || p.Items[0].ID != localID(track) {
		t.Fatal(p)
	}
	roots[0].Share = "//new/Music"
	if st := scan(t, c, roots); st.Playlists != 0 {
		t.Fatalf("stale entries after remapping: %+v", st)
	}
}

func TestDisconnectedMountPreservesIndex(t *testing.T) {
	state, dir := t.TempDir(), t.TempDir()
	file := write(t, dir, "One.mp3", nil)
	c := New(state)
	before := scan(t, c, []root{{Path: dir, Share: "//nas/Music"}})
	if err := os.Remove(file); err != nil {
		t.Fatal(err)
	}
	check := func() {
		t.Helper()
		if st := scan(t, c, nil); st.Tracks != 1 || st.Updated != before.Updated || len(st.Errors) == 0 {
			t.Fatalf("lost cached index or warning: %+v", st)
		}
		if _, ok := c.FindFile("//nas/Music/One.mp3"); !ok {
			t.Fatal("lost direct reference")
		}
	}
	check()
	// Simulate a disappeared mount with an unrelated audio file now visible
	// in the directory underneath. Do not index or relay the fallback file.
	db, err := load(c.file)
	if err != nil {
		t.Fatal(err)
	}
	db.Mounts = map[string]string{dir: dir}
	if err := save(c.file, db); err != nil {
		t.Fatal(err)
	}
	write(t, dir, "Unrelated.mp3", nil)
	c = New(state)
	check()
	if st := scan(t, c, []root{}); st.Tracks != 0 || len(st.Errors) != 0 {
		t.Fatal(st)
	}
}

func TestChromeOSAndEscapedMountPaths(t *testing.T) {
	info := `1 0 0:1 / / rw - ext4 /dev/sda1 rw
2 1 0:2 / /mnt/chromeos rw - 9p chromeos rw
3 2 0:3 / /mnt/chromeos/My\040Music rw - cifs //nas/music rw`
	for path, want := range map[string]string{
		"/mnt/chromeos/My Music/Pop": "/mnt/chromeos/My Music",
		"/mnt/chromeos/My Music2":    "/mnt/chromeos",
		"/mnt/chromeos2":             "",
	} {
		if got := enclosingMount(path, info); got != want {
			t.Fatalf("%q: got %q", path, got)
		}
	}
}
