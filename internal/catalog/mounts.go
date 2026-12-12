package catalog

import (
	"fmt"
	"os"
	"strings"
)

func (r root) network() bool {
	return r.Share != "" || r.Path == "/mnt/chromeos" || strings.HasPrefix(r.Path, "/mnt/chromeos/")
}

// Mount points survive remounts and reboots better than device or mount IDs.
// Store only the mount directory, never credentials, sources or options.
func (c *Catalog) checkMounts(roots []root, previous map[string]string) (map[string]string, map[string]bool) {
	mounts := make(map[string]string)
	failed := make(map[string]bool)
	info, err := os.ReadFile("/proc/self/mountinfo")
	for _, source := range roots {
		if !source.network() {
			continue
		}
		path := source.Path
		old := previous[path]
		current := enclosingMount(path, string(info))
		if err != nil {
			// Procfs may be unavailable in a sandbox. In that case rely on
			// scan errors and the empty-library check.
			current = old
		}
		if len(old) > len(current) {
			// The old mount is missing. Even a nonempty directory here
			// belongs to the underlying filesystem, not the NAS.
			failed[pathKey(path)] = true
			c.report(fmt.Errorf("mount %s unavailable. Kept the previous index for %s", old, path))
			current = old
		}
		if current != "" {
			mounts[path] = current
		}
	}
	return mounts, failed
}

var unescapeMount = strings.NewReplacer(`\040`, " ", `\011`, "\t", `\012`, "\n", `\134`, `\`)

func enclosingMount(path, info string) string {
	best := ""
	for line := range strings.SplitSeq(info, "\n") {
		fields := strings.Fields(line)
		if len(fields) < 5 {
			continue
		}
		dir := unescapeMount.Replace(fields[4])
		if len(dir) > len(best) && (dir == path || strings.HasPrefix(path, dir+"/")) {
			best = dir
		}
	}
	return best
}
