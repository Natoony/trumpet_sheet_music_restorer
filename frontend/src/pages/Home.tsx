import { Link } from 'react-router-dom'
import { ScoreView } from '../components/ScoreView'
import type { ScoreEvent } from '../lib/scribe/types'

// "Ode to Joy" in D major: pitch and length in ticks.
const TUNE = [
  [66, 24], [66, 24], [67, 24], [69, 24], [69, 24], [67, 24], [66, 24], [64, 24],
  [62, 24], [62, 24], [64, 24], [66, 24], [66, 36], [64, 12], [64, 48],
]
const SAMPLE = TUNE.reduce<ScoreEvent[]>((events, [midi, len]) => {
  const last = events[events.length - 1]
  return [...events, { midi, len, pos: last ? last.pos + last.len : 0, staccato: false, slur: false, dyn: '' }]
}, [])
const SETTINGS = { bpm: 108, fifths: 2, beats: 4, beatType: 4, swing: false, expression: true, clef: 'treble' as const }

export function Home() {
  return (
    <>
      <section className="grid items-center gap-10 md:grid-cols-[1fr_1.05fr] md:gap-14">
        <div>
          <h1 className="text-[2.25rem] leading-[1.08] tracking-[-0.02em] sm:text-[2.75rem]">Worn page in, clean part out, for any instrument</h1>
          <p className="mt-5 max-w-prose text-lg leading-relaxed text-ink-soft">
            Photograph an old part, or record the tune. You get it back freshly engraved at concert pitch,
            or transposed for the instrument you play, ready to print or to open in your notation program.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link className="btn btn-primary" to="/sign-up">Create an account</Link>
            <Link className="btn btn-secondary" to="/transcribe">Transcribe a recording</Link>
          </div>
        </div>
        <figure className="sheet px-5 pb-5 pt-6 sm:px-7">
          <ScoreView events={SAMPLE} settings={SETTINGS} narrowest={540} />
          <figcaption className="mt-2 text-[0.9375rem] text-ink-soft">“Ode to Joy”, drawn by Transcribe</figcaption>
        </figure>
      </section>

      <div className="staff-rule my-14" aria-hidden />

      <section className="grid gap-x-14 gap-y-10 md:grid-cols-2">
        <div>
          <h2>Restore a page</h2>
          <p className="mt-3 max-w-prose">
            A photo, a scan or a PDF. It is straightened, sharpened and read note by note, then engraved again. Reading
            takes a few minutes a page, and you can close the app while it works.
          </p>
          <p className="mt-3 max-w-prose text-ink-soft">
            Works best on printed music with one part on each staff. Only one line is kept, so chords and piano left hands
            are left out. Handwritten parts are usually misread.
          </p>
        </div>
        <div>
          <h2>Transcribe a recording</h2>
          <p className="mt-3 max-w-prose">
            Play into the microphone or choose a file. The notes, rhythm, key and tempo are worked out on your own device,
            so the recording never leaves it, and you need no account.
          </p>
          <p className="mt-3 max-w-prose text-ink-soft">
            It hears one melody at a time. A band recording will not work. Fix any wrong note by tapping it.
          </p>
        </div>
      </section>
    </>
  )
}
