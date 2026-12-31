import { useCallback, useEffect, useMemo, useRef, useState, type ChangeEvent, type KeyboardEvent } from 'react'
import { FileUp, Mic, Play, Square } from 'lucide-react'
import { Check, Choice, Field } from '../components/Fields'
import { InstrumentPicker } from '../components/InstrumentPicker'
import { messageOf, Notice } from '../components/Notice'
import { ScoreView } from '../components/ScoreView'
import { StaffProgress } from '../components/StaffProgress'
import { OutOfRange } from '../components/ToCheck'
import { arrange, CONCERT, instrumentOf, moveKey, noteName, outOfRange, sounds, type Instrument } from '../lib/instruments'
import { partFilename, saveFile } from '../lib/platform'
import { decode, listen, playRecording, playScore, record, type Recorder, type Recording } from '../lib/scribe/audio'
import { editScore, type Edit } from '../lib/scribe/edit'
import * as Music from '../lib/scribe/score.js'
import type { HeardNote, ScoreEvent } from '../lib/scribe/types'

interface Rhythm {
  bpm: number
  swing: boolean
  shortest: number
  triplets: boolean
}

interface Take {
  notes: HeardNote[]
  recording: Recording
  title: string
}

const write = (notes: HeardNote[], { bpm, ...rhythm }: Rhythm): ScoreEvent[] => Music.quantize(notes, bpm, rhythm)

export default function Transcribe() {
  const [take, setTake] = useState<Take | null>(null)
  const [progress, setProgress] = useState<number | null>(null)
  const [recorder, setRecorder] = useState<Recorder | null>(null)
  const [error, setError] = useState('')
  const live = useRef<Recorder | null>(null)
  const open = useRef(true)

  useEffect(() => {
    open.current = true
    return () => {
      open.current = false
      live.current?.cancel()
    }
  }, [])

  const hear = async (blob: Blob, title: string) => {
    setError('')
    setProgress(0)
    try {
      const recording = await decode(blob)
      const notes = await listen(recording.samples, (done) => open.current && setProgress(done * 100))
      if (!notes.length) throw new Error('No notes were heard. Play one clear melody, close to the microphone.')
      setTake({ notes, recording, title })
    } catch (problem) {
      setError(messageOf(problem))
    }
    setProgress(null)
  }

  const pick = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (file) void hear(file, file.name.replace(/\.[^.]+$/, '').replace(/_+/g, ' '))
  }

  const toggleRecording = async () => {
    if (recorder) {
      setRecorder(null)
      live.current = null
      return hear(await recorder.stop(), 'My recording')
    }
    setError('')
    try {
      const started = await record()
      if (!open.current) return started.cancel()
      live.current = started
      setRecorder(started)
    } catch (problem) {
      setError(messageOf(problem))
    }
  }

  if (take) return <Editor take={take} onLeave={() => setTake(null)} />

  return (
    <div className="max-w-[720px]">
      <h1>Transcribe</h1>
      <p className="mt-3 max-w-prose text-ink-soft">
        Play or sing one melody, alone, and it is written out at concert pitch. You can then transpose it for any
        instrument. This happens on your device, so the recording is not uploaded.
      </p>
      {error && <div className="mt-6"><Notice>{error}</Notice></div>}
      {progress !== null ? (
        <div className="mt-8">
          <StaffProgress percent={progress} label="Listening" />
          <p className="mt-3 font-semibold" role="status">Listening for notes</p>
        </div>
      ) : (
        <>
          <div className="mt-8 flex flex-wrap gap-3">
            <button className="btn btn-primary" onClick={toggleRecording}>
              {recorder ? <Square size={16} fill="currentColor" aria-hidden /> : <Mic size={18} aria-hidden />}
              {recorder ? 'Stop and write it out' : 'Record'}
            </button>
            {!recorder && (
              <label className="btn btn-secondary cursor-pointer focus-within:outline focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-brass">
                <FileUp size={18} aria-hidden />
                Choose a recording
                <input type="file" className="sr-only" accept="audio/*,.mp3,.wav,.m4a,.flac,.ogg" onChange={pick} />
              </label>
            )}
          </div>
          {recorder && <Elapsed />}
        </>
      )}
    </div>
  )
}

function Elapsed() {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const started = Date.now()
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500)
    return () => clearInterval(timer)
  }, [])
  return (
    <p className="mt-4 font-semibold tabular-nums" role="timer">
      Recording, {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}
    </p>
  )
}

const KEY_NAMES = ['G♭', 'D♭', 'A♭', 'E♭', 'B♭', 'F', 'C', 'G', 'D', 'A', 'E', 'B', 'F♯']
/** The twelve keys at concert pitch, named as the instrument reads them. */
const keysFor = (instrument: Instrument) =>
  KEY_NAMES.slice(1).map((_, index) => {
    const concert = index - 5
    return [concert, `${KEY_NAMES[moveKey(concert, -sounds(instrument)) + 6]} major`] as const
  })
const METERS = ['4/4', '3/4', '2/4', '6/8', '2/2'].map((meter) => [meter, meter] as const)
const SHORTEST = [[24, 'Quarter notes'], [12, 'Eighth notes'], [6, 'Sixteenth notes'], [3, 'Thirty-second notes']] as const
const SPEEDS = [[1, 'Full speed'], [0.75, 'Three quarters'], [0.5, 'Half speed']] as const

function Editor({ take, onLeave }: { take: Take; onLeave: () => void }) {
  const [rhythm, setRhythm] = useState<Rhythm>(() => {
    const bpm = Music.estimateTempo(take.notes)
    return { bpm, swing: Music.detectSwing(take.notes, bpm), shortest: 6, triplets: true }
  })
  const [first] = useState(() => {
    const written = write(take.notes, rhythm)
    const meter = Music.detectMeter(written)
    return {
      events: written.map((event) => ({ ...event, pos: event.pos + meter.shift })),
      shift: meter.shift,
      meter: `${meter.beats}/4`,
      fifths: Music.detectKey(written),
    }
  })
  const [history, setHistory] = useState([first.events])
  const [fifths, setFifths] = useState(first.fifths)
  const [meter, setMeter] = useState(first.meter)
  const [expression, setExpression] = useState(true)
  const [title, setTitle] = useState(take.title)
  const [instrument, setInstrument] = useState(CONCERT)
  const [selected, setSelected] = useState(-1)
  const [speed, setSpeed] = useState(1)
  const [playing, setPlaying] = useState<'score' | 'recording' | null>(null)
  const [error, setError] = useState('')
  const stopPlaying = useRef(() => {})

  const events = history[history.length - 1]
  const [beats, beatType] = meter.split('/').map(Number)
  // The score itself stays at concert pitch. This is how the chosen instrument reads it.
  const part = useMemo(() => arrange(events, fifths, instrument), [events, fifths, instrument])
  const drawing = useMemo(
    () => ({ bpm: rhythm.bpm, swing: rhythm.swing, fifths: part.fifths, clef: part.clef, beats, beatType, expression }),
    [rhythm.bpm, rhythm.swing, part.fifths, part.clef, beats, beatType, expression],
  )
  const settings = { ...drawing, instrument, title: title.trim() || 'My recording' }

  const stop = useCallback(() => {
    stopPlaying.current()
    stopPlaying.current = () => {}
    setPlaying(null)
  }, [])
  useEffect(() => () => stopPlaying.current(), [])

  const changeRhythm = (change: Partial<Rhythm>) => {
    if (history.length > 1 && !window.confirm('This writes the rhythm out again and drops your corrections. Go on?')) return
    stop()
    const next = { ...rhythm, ...change }
    setRhythm(next)
    setHistory([write(take.notes, next).map((event) => ({ ...event, pos: event.pos + first.shift }))])
    setSelected(-1)
  }

  const change = (edit: Edit) => {
    const next = editScore(events, selected, edit)
    if (next === events) return
    stop()
    setHistory([...history, next])
    if (edit === 'add') setSelected(selected + 1)
    if (edit === 'delete') setSelected(Math.min(selected, next.length - 1))
  }

  const play = (what: 'score' | 'recording') => {
    if (playing) stop()
    if (playing === what) return
    stopPlaying.current =
      what === 'score'
        ? playScore(events, rhythm, speed, setSelected, stop)
        : playRecording(take.recording.buffer, stop)
    setPlaying(what)
  }

  const save = async (kind: 'pdf' | 'musicxml' | 'mid') => {
    setError('')
    try {
      const file =
        kind === 'pdf'
          ? await (await import('../lib/scribe/pdf')).scorePdf(part.events, settings)
          : kind === 'musicxml'
            ? new Blob([Music.toMusicXML(part.events, settings)], { type: 'application/vnd.recordare.musicxml+xml' })
            : new Blob([Music.toMidi(events, rhythm.bpm, { swing: rhythm.swing, program: instrument.program })], { type: 'audio/midi' })
      await saveFile(file, partFilename(settings.title, instrument, kind))
    } catch (problem) {
      setError(messageOf(problem))
    }
  }

  const onKeyDown = (event: KeyboardEvent) => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[event.key]
    const edit = ({ ArrowUp: 'up', ArrowDown: 'down', Delete: 'delete' } as Record<string, Edit>)[event.key]
    if (move) setSelected(Math.min(Math.max(selected + move, 0), events.length - 1))
    else if (edit) change(edit)
    else return
    event.preventDefault()
  }

  const leave = () => {
    if (window.confirm('Start again? This score is not kept unless you have saved it.')) onLeave()
  }

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0 flex-1 basis-64">
          <h1 className="sr-only">{settings.title}</h1>
          <Field label="Title" value={title} maxLength={120} onChange={(event) => setTitle(event.target.value)} />
        </div>
        <button className="btn btn-quiet -ml-3 sm:ml-0" onClick={leave}>New recording</button>
      </div>
      <div className="mt-6 max-w-sm">
        <InstrumentPicker
          label="Show for"
          value={instrument.id}
          onChange={(id) => setInstrument(instrumentOf(id)!)}
          hint={instrument === CONCERT ? 'Concert pitch is the notes as they sound. Choose an instrument to transpose them.' : undefined}
        />
      </div>
      <div className="mt-5 flex flex-wrap gap-3">
        <button className="btn btn-primary" onClick={() => save('pdf')} disabled={!events.length}>Save PDF</button>
        <button className="btn btn-secondary" onClick={() => save('musicxml')} disabled={!events.length}>Save MusicXML</button>
        <button className="btn btn-secondary" onClick={() => save('mid')} disabled={!events.length}>Save MIDI</button>
      </div>
      <div className="mt-5 space-y-5">
        {error && <Notice>{error}</Notice>}
        <OutOfRange notes={outOfRange(part.events, part.fifths, instrument, beats, beatType)} instrument={instrument} />
      </div>

      <div className="sheet mt-8 px-3 pb-2 pt-4 sm:px-8 sm:pt-6">
        <div tabIndex={0} role="group" aria-label="Score. Use the left and right arrows to choose a note, and up and down to change it." onKeyDown={onKeyDown}>
          <ScoreView events={part.events} settings={drawing} selected={selected} onSelect={setSelected} />
        </div>
      </div>

      <NoteBar
        note={part.events[selected]}
        fifths={part.fifths}
        instrument={instrument}
        canUndo={history.length > 1}
        onEdit={change}
        onUndo={() => {
          stop()
          setHistory(history.slice(0, -1))
        }}
      />

      <div className="mt-8 flex flex-wrap items-end gap-3">
        <button className="btn btn-secondary" onClick={() => play('score')} disabled={!events.length}>
          {playing === 'score' ? <Square size={16} aria-hidden /> : <Play size={16} aria-hidden />}
          {playing === 'score' ? 'Stop' : 'Play the score'}
        </button>
        <button className="btn btn-secondary" onClick={() => play('recording')}>
          {playing === 'recording' ? <Square size={16} aria-hidden /> : <Play size={16} aria-hidden />}
          {playing === 'recording' ? 'Stop' : 'Play the recording'}
        </button>
        <div className="basis-44">
          <Choice label="Score speed" options={SPEEDS} value={speed} onChange={(event) => { stop(); setSpeed(Number(event.target.value)) }} />
        </div>
      </div>

      <div className="staff-rule my-10" aria-hidden />

      <h2>How it is written</h2>
      <div className="mt-5 grid gap-5 sm:grid-cols-2">
        <Tempo bpm={rhythm.bpm} onChange={(bpm) => changeRhythm({ bpm })} />
        <Choice label="Key" options={keysFor(instrument)} value={fifths} onChange={(event) => setFifths(Number(event.target.value))} />
        <Choice label="Time signature" options={METERS} value={meter} onChange={(event) => setMeter(event.target.value)} />
        <Choice label="Shortest note" options={SHORTEST} value={rhythm.shortest} onChange={(event) => changeRhythm({ shortest: Number(event.target.value) })} />
      </div>
      <div className="mt-3">
        <Check label="Allow triplets" checked={rhythm.triplets} onChange={(event) => changeRhythm({ triplets: event.target.checked })} />
        <Check label="Swing the eighth notes" checked={rhythm.swing} onChange={(event) => changeRhythm({ swing: event.target.checked })} />
        <Check label="Show slurs, dots and loudness" checked={expression} onChange={(event) => setExpression(event.target.checked)} />
      </div>
    </>
  )
}

/** Keeps the typed text apart from the tempo, so the rhythm is not rewritten after every digit. */
function Tempo({ bpm, onChange }: { bpm: number; onChange: (bpm: number) => void }) {
  const [text, setText] = useState(String(bpm))
  useEffect(() => setText(String(bpm)), [bpm])
  const commit = () => {
    const wanted = Math.round(Number(text))
    if (wanted >= 30 && wanted <= 300 && wanted !== bpm) onChange(wanted)
    setText(String(bpm))
  }
  return (
    <Field
      label="Tempo"
      hint="Quarter notes a minute. If every note looks twice too long or too short, halve or double it."
      type="number"
      inputMode="numeric"
      min={30}
      max={300}
      value={text}
      onChange={(event) => setText(event.target.value)}
      onBlur={commit}
      onKeyDown={(event) => event.key === 'Enter' && commit()}
    />
  )
}

// Valves for each written note from F sharp 3 up. Every instrument marked `valves` shares them.
const VALVES = [
  '123', '13', '23', '12', '1', '2', '', '123', '13', '23', '12', '1', '2', '', '23', '12', '1', '2', '',
  '12', '1', '2', '', '1', '2', '', '23', '12', '1', '2', '', '12', '1', '2', '',
]

const EDITS: [Edit, string, string][] = [
  ['up', 'Higher', 'Half a step higher'],
  ['down', 'Lower', 'Half a step lower'],
  ['octaveUp', '8va up', 'An octave higher'],
  ['octaveDown', '8va down', 'An octave lower'],
  ['longer', 'Longer', 'Longer'],
  ['shorter', 'Shorter', 'Shorter'],
  ['slur', 'Slur', 'Slur to the next note'],
  ['staccato', 'Staccato', 'Staccato'],
  ['add', 'Add after', 'Add a note after this one'],
  ['delete', 'Delete', 'Delete this note'],
]

const describeValves = (valves: string) =>
  valves === '' ? 'no valves' : valves.length === 1 ? `valve ${valves}` : `valves ${valves.split('').join('-')}`

function NoteBar({ note, fifths, instrument, canUndo, onEdit, onUndo }: {
  note?: ScoreEvent
  fifths: number
  instrument: Instrument
  canUndo: boolean
  onEdit: (edit: Edit) => void
  onUndo: () => void
}) {
  if (!note) {
    return (
      <div className="mt-4 flex min-h-[44px] flex-wrap items-center gap-3 text-ink-soft">
        <p>Tap a note to correct it{instrument.valves && ' or see its fingering'}.</p>
        {canUndo && <button className="btn btn-quiet" onClick={onUndo}>Undo</button>}
      </div>
    )
  }
  const [low, high] = instrument.range
  const valves = instrument.valves ? VALVES[note.midi - 54] : undefined
  const about = note.midi < low || note.midi > high ? 'outside the usual range' : valves !== undefined && describeValves(valves)
  return (
    <div className="mt-4">
      <p aria-live="polite"><span className="text-lg font-semibold">{noteName(note.midi, fifths)}</span>{about && `, ${about}`}</p>
      <div className="mt-2 grid grid-cols-2 gap-2 min-[420px]:flex min-[420px]:flex-wrap">
        {EDITS.map(([edit, label, title]) => (
          <button
            key={edit}
            className="btn btn-secondary px-3"
            aria-label={title}
            aria-pressed={edit === 'slur' ? note.slur : edit === 'staccato' ? note.staccato : undefined}
            onClick={() => onEdit(edit)}
          >
            {label}
          </button>
        ))}
        {canUndo && <button className="btn btn-quiet" onClick={onUndo}>Undo</button>}
      </div>
    </div>
  )
}
