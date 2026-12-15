const entries = new Map()

const DEFAULT_MAX_AGE_MS = 5 * 60 * 1000

export function readCache(key, maxAgeMs = DEFAULT_MAX_AGE_MS) {
  const entry = entries.get(key)
  if (!entry) return null
  if (Date.now() - entry.at > maxAgeMs) {
    entries.delete(key)
    return null
  }
  return entry.value
}

export function writeCache(key, value) {
  entries.set(key, { value, at: Date.now() })
  return value
}

export function clearCache(key) {
  if (key) {
    entries.delete(key)
    return
  }
  entries.clear()
}
