import { call } from './shared'

const bridge = window.webkit?.messageHandlers?.soyes
export const native = Boolean(bridge)
let next = 1
const pending = new Map()
window.addEventListener('soyes-result', ({ detail: { id, data, error } }) => {
  const promise = pending.get(id)
  if (!promise) return
  pending.delete(id)
  if (error) promise.reject(Error(error))
  else promise.resolve(data)
})

export function desktop(op, args = {}) {
  if (!native) throw Error('Choose a mounted Linux folder, or launch the desktop app to connect to SMB.')
  return new Promise((resolve, reject) => {
    const id = next++
    pending.set(id, { resolve, reject })
    bridge.postMessage(JSON.stringify({ op, id, ...args }))
  })
}

export function publish({ state, position, duration, volume, mute, item }) {
  if (!native) return
  const { id, title, artist, album, kind } = item || {}
  bridge.postMessage(
    JSON.stringify({
      op: 'state',
      state,
      position,
      duration,
      volume,
      mute,
      item: { id, title, artist, album, kind },
    }),
  )
}

export const networkPath = (value) => /^(?:smb:)?\/\//i.test(value) || value.startsWith('\\\\')
export async function connectFolders(roots, auto = false) {
  const resolved = []
  for (const r of roots) {
    let path = r.path.trim()
    let share = r.share?.trim() || ''
    const reconnect = native && share && path.includes('/gvfs/smb-share:')
    if (networkPath(path) || reconnect) {
      try {
        const result = await call('catalog.parseShare', { path: reconnect ? share : path })
        share = result.share
        const mount = await desktop('mount', { share })
        path = mount.path
      } catch (e) {
        if (!auto) throw e
        window.dispatchEvent(new CustomEvent('notice', { detail: e.message }))
      }
    }
    resolved.push({ kind: r.kind, path, share })
  }
  return resolved
}

export function privateIP(raw) {
  const a = raw.split('.')
  if (a.length !== 4 || a.some((v) => !/^(0|[1-9]\d{0,2})$/.test(v) || Number(v) > 255)) return false
  return (
    a[0] === '10' || (a[0] === '192' && a[1] === '168') || (a[0] === '172' && a[1] >= 16 && a[1] <= 31)
  )
}
