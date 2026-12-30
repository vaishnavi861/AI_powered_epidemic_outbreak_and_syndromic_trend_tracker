// Plain-language "What does this mean?" lines, shared by the Home
// alert feed and the Alerts screen. One line per alert level, in
// words a non-field person can read. Bed alerts get a bed line.
export function alertMeaning(level: string, beds?: { hospital: string } | null): string {
  if (beds) {
    return `What does this mean? Free beds at ${beds.hospital} are low — check capacity before sending patients there.`
  }
  if (level === 'high') {
    return 'What does this mean? Cases here are above the alert level — the district team should check this week and be ready.'
  }
  if (level === 'watch') {
    return 'What does this mean? Cases are higher than usual — keep watching, no action needed yet.'
  }
  return 'What does this mean? Cases are low — routine weekly checks only.'
}
