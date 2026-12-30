/** What the server accepts, by extension. Browsers disagree about the types of audio files. */
const TYPES: Record<string, { mime: string; kind: 'image' | 'audio' }> = {
  png: { mime: 'image/png', kind: 'image' },
  jpg: { mime: 'image/jpeg', kind: 'image' },
  jpeg: { mime: 'image/jpeg', kind: 'image' },
  tif: { mime: 'image/tiff', kind: 'image' },
  tiff: { mime: 'image/tiff', kind: 'image' },
  bmp: { mime: 'image/bmp', kind: 'image' },
  pdf: { mime: 'application/pdf', kind: 'image' },
  mp3: { mime: 'audio/mpeg', kind: 'audio' },
  wav: { mime: 'audio/wav', kind: 'audio' },
  flac: { mime: 'audio/flac', kind: 'audio' },
  ogg: { mime: 'audio/ogg', kind: 'audio' },
  m4a: { mime: 'audio/mp4', kind: 'audio' },
}

const MAX_MB = 100

// Listed one by one: asking for JPEG makes iPhones convert their HEIC photos.
export const ACCEPT = Object.entries(TYPES)
  .flatMap(([extension, { mime }]) => [`.${extension}`, mime])
  .join(',')

export interface Upload {
  file: File
  kind: 'image' | 'audio'
}

/** Checks a picked file and gives it the type the server expects. Throws a message for the player. */
export function prepareUpload(file: File): Upload {
  const type = TYPES[file.name.split('.').pop()?.toLowerCase() ?? '']
  if (!type) throw new Error('That file type will not work. Use a JPEG, PNG, TIFF or PDF page, or an MP3, WAV, FLAC, OGG or M4A recording.')
  if (!file.size) throw new Error('That file is empty.')
  if (file.size > MAX_MB * 1024 * 1024) throw new Error(`That file is over ${MAX_MB} MB. Try a smaller scan.`)
  return { file: new File([file], file.name, { type: type.mime }), kind: type.kind }
}
