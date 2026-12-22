// Turn 125 into "2:05", and 3725 into "1:02:05".
export function formatTime(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(s / 3600)
  const minutes = Math.floor((s % 3600) / 60)
  const seconds = String(s % 60).padStart(2, '0')
  if (hours > 0) return `${hours}:${String(minutes).padStart(2, '0')}:${seconds}`
  return `${minutes}:${seconds}`
}

// A link that opens the video at the right moment.
// YouTube reads ?t=125s; a plain video file reads #t=125.
export function videoLink(url: string, startSeconds: number): string {
  const s = Math.max(0, Math.floor(startSeconds))
  let parsed: URL
  try {
    parsed = new URL(url)
  } catch {
    return url
  }
  const host = parsed.hostname.replace(/^www\./, '')
  if (host === 'youtube.com' || host === 'm.youtube.com' || host === 'youtu.be') {
    parsed.searchParams.set('t', `${s}s`)
    return parsed.toString()
  }
  parsed.hash = `t=${s}`
  return parsed.toString()
}
