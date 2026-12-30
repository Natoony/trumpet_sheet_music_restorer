import { useEffect, useRef, useState } from 'react'
import { Mic, ArrowLeft } from 'lucide-react'
import { Engine } from './js/engine.js'
import * as Score from './js/score.js'
import { render as renderScore } from './js/render.js'

const KEYS = ['G♭', 'D♭', 'A♭', 'E♭', 'B♭', 'F', 'C', 'G', 'D', 'A', 'E', 'B', 'F♯']

interface AudioScribeProps {
  onScoreCreated?: (xml: string, pdf: Blob | null) => void
}

export function AudioScribe({ onScoreCreated }: AudioScribeProps) {
  const [section, setSection] = useState<'start' | 'busy' | 'result'>('start')
  const [notes, setNotes] = useState<any[]>([])
  const [events, setEvents] = useState<any[]>([])
  const [bpm, setBpm] = useState(100)
  const [timeSig, setTimeSig] = useState('4/4')
  const [key, setKey] = useState(0)
  const [shortest, setShortest] = useState(3)
  const [triplets, setTriplets] = useState(true)
  const [swing, setSwing] = useState(false)
  const [expression, setExpression] = useState(true)
  const [title, setTitle] = useState('My tune')
  const [warning, setWarning] = useState('')
  const [playingScore, setPlayingScore] = useState(false)
  const [playingAudio, setPlayingAudio] = useState(false)
  const [speed, setSpeed] = useState(100)
  const [selectedNote, setSelectedNote] = useState(-1)
  const [isRecording, setIsRecording] = useState(false)
  const [audioBuffer, setAudioBuffer] = useState<AudioBuffer | null>(null)

  const ctxRef = useRef<AudioContext | null>(null)
  const recorderRef = useRef<MediaRecorder | null>(null)
  const playingRef = useRef<any>(null)

  const audioContext = () => {
    if (!ctxRef.current) {
      ctxRef.current = new (window.AudioContext || (window as any).webkitAudioContext)()
    }
    if (ctxRef.current.state === 'suspended') ctxRef.current.resume()
    return ctxRef.current!
  }

  const stop = () => {
    if (!playingRef.current) return
    clearTimeout(playingRef.current.timer)
    ;(playingRef.current.cues || []).forEach(clearTimeout)
    try {
      playingRef.current.out.disconnect()
      if (playingRef.current.source) playingRef.current.source.stop()
    } catch { /* ignore */ }
    playingRef.current.button.textContent = playingRef.current.label
    playingRef.current = null
  }

  const blobToMono = async (blob: Blob): Promise<{ samples: Float32Array; buffer: AudioBuffer }> => {
    const ctx = audioContext()
    const bytes = await blob.arrayBuffer()
    const buffer = await ctx.decodeAudioData(bytes)
    const Offline = window.OfflineAudioContext || (window as any).webkitOfflineAudioContext
    const off = new Offline(1, Math.ceil(buffer.duration * 22050), 22050)
    const source = off.createBufferSource()
    source.buffer = buffer
    source.connect(off.destination)
    source.start()
    const mono = await off.startRendering()
    return { samples: mono.getChannelData(0).slice(), buffer }
  }

  const runEngine = (samples: Float32Array) => {
    return new Promise<any>((resolve, reject) => {
      try {
        resolve(Engine.transcribe(samples))
      } catch (e) { reject(e) }
    })
  }

  const transcribe = async (load: () => Promise<{ samples: Float32Array; buffer: AudioBuffer }>, fileName: string) => {
    stop()
    setSection('busy')
    try {
      const { samples, buffer } = await load()
      setAudioBuffer(buffer)
      const result = await runEngine(samples)
      if (!result.notes.length) throw new Error('No notes were heard. Record a single clear melody.')
      setNotes(result.notes)

      const estimatedBpm = Score.estimateTempo(result.notes)
      setBpm(estimatedBpm)

      const quantized = Score.quantize(result.notes, estimatedBpm, { shortest, triplets, swing })
      setEvents(quantized)

      const meter = Score.detectMeter(quantized)
      setTimeSig(`${meter.beats}/${meter.beatType === 4 ? 4 : meter.beatType === 8 ? 8 : meter.beatType}`)

      setTitle(fileName.replace(/\.[^.]+$/, '').replace(/_+/g, ' '))
      setWarning('')
      setSection('result')
    } catch (err: any) {
      setSection('start')
      setWarning(err.message || 'Could not process that file.')
    }
  }

  const handleFile = (file: File) => {
    transcribe(() => blobToMono(file), file.name.replace(/\.[^.]+$/, ''))
  }

  const handleRecord = async () => {
    if (recorderRef.current) {
      recorderRef.current.stop()
      return
    }
    try {
      stop()
      ;(navigator as any).audioSession && ((navigator as any).audioSession.type = 'play-and-record')
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } })
      const chunks: Blob[] = []
      const rec = new MediaRecorder(stream)
      recorderRef.current = rec
      rec.ondataavailable = e => chunks.push(e.data)
      rec.onstop = () => {
        stream.getTracks().forEach(t => t.stop())
        recorderRef.current = null
        setIsRecording(false)
        const blob = new Blob(chunks, { type: rec.mimeType })
        transcribe(() => blobToMono(blob), 'My recording')
      }
      rec.start()
      setIsRecording(true)
    } catch {
      setWarning('Microphone not available. Record with your phone\'s voice memo app, then upload that file.')
    }
  }

  const rewrite = () => {
    const quantized = Score.quantize(notes, bpm, { shortest, triplets, swing })
    setEvents(quantized)
  }

  const drawScore = () => {
    const sheet = document.getElementById('sheet')
    if (!sheet) return
    const width = Math.max(Math.min(sheet.clientWidth || 700, 820), 330)
    const svg = renderScore(events, {
      fifths: key,
      beats: parseInt(timeSig.split('/')[0]),
      beatType: parseInt(timeSig.split('/')[1]),
      bpm,
      width,
      selected: selectedNote,
      swing,
      expression,
    })
    sheet.innerHTML = svg
  }

  useEffect(() => {
    if (section === 'result') drawScore()
  }, [events, bpm, key, timeSig, selectedNote, swing, expression, section])

  const exportXml = () => {
    const xml = Score.toMusicXML(events, {
      title, bpm, fifths: key,
      beats: parseInt(timeSig.split('/')[0]),
      beatType: parseInt(timeSig.split('/')[1]),
      swing, expression,
    })
    const blob = new Blob([xml], { type: 'application/vnd.recordare.musicxml+xml' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${title.replace(/[^\p{L}\p{N} _-]+/gu, '').trim() || 'score'}.musicxml`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
    onScoreCreated?.(xml, null)
  }

  const exportMidi = () => {
    const midi = Score.toMidi(events, bpm, { swing })
    const blob = new Blob([midi], { type: 'audio/midi' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${title.replace(/[^\p{L}\p{N} _-]+/gu, '').trim() || 'score'}.mid`
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
  }

  const exportPdf = async () => {
    const sheet = document.getElementById('sheet')
    if (!sheet) return
    const svg = sheet.querySelector('svg')
    if (!svg) return
    const svgData = new XMLSerializer().serializeToString(svg)
    const image = new Image()
    image.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svgData)
    await image.decode()

    const canvas = document.createElement('canvas')
    const [, , w, h] = svg.getAttribute('viewBox')!.split(' ').map(Number)
    const scale = 2
    canvas.width = Math.round(w * scale)
    canvas.height = Math.round(h * scale)
    const g = canvas.getContext('2d')!
    g.fillStyle = '#fff'
    g.fillRect(0, 0, canvas.width, canvas.height)
    g.drawImage(image, 0, 0, canvas.width, canvas.height)

    canvas.toBlob(blob => {
      if (!blob) return
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `${title.replace(/[^\p{L}\p{N} _-]+/gu, '').trim() || 'score'}.pdf`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 10000)
      onScoreCreated?.('', blob)
    }, 'image/png')
  }

  const playScore = () => {
    if (playingRef.current?.button) { stop(); return }
    const ctx = audioContext()
    const out = ctx.createGain()
    out.connect(ctx.destination)
    const label = 'Play score'
    const spb = 6000 / bpm / speed
    const t0 = ctx.currentTime + 0.1
    const when = (tick: number) => Score.heard(tick, swing) * spb
    const first = events.length ? when(events[0].pos) : 0
    const volume: Record<string, number> = { p: 0.3, mp: 0.55, mf: 1, f: 1.5, ff: 2 }
    let level = 1
    let end = 0
    const cues: any[] = []
    for (const [i, e] of events.entries()) {
      level = volume[e.dyn] || level
      const on = when(e.pos) - first
      const off = when(e.pos + e.len) - first
      const osc = ctx.createOscillator()
      const gain = ctx.createGain()
      const filter = ctx.createBiquadFilter()
      osc.type = 'sawtooth'
      osc.frequency.value = 440 * 2 ** ((e.midi - Score.TRANSPOSE - 69) / 12)
      filter.type = 'lowpass'
      filter.frequency.value = 2200
      const attack = Math.min(0.025, (off - on) / 4)
      gain.gain.setValueAtTime(0, t0 + on)
      gain.gain.linearRampToValueAtTime(0.14 * level, t0 + on + attack)
      gain.gain.setValueAtTime(0.12 * level, t0 + Math.max(off - 0.03, attack))
      gain.gain.linearRampToValueAtTime(0, t0 + Math.max(off - 0.005, attack + 0.01))
      osc.connect(filter).connect(gain).connect(out)
      osc.start(t0 + on)
      osc.stop(t0 + off + 0.05)
      cues.push(setTimeout(() => setSelectedNote(i), (on + 0.1) * 1000))
      end = Math.max(end, off)
    }
    setPlayingScore(true)
    playingRef.current = { button: { textContent: 'Stop', label }, out, cues, timer: setTimeout(() => { setPlayingScore(false); playingRef.current = null }, end * 1000 + 200) }
  }

  const playAudio = () => {
    if (!audioBuffer) return
    if (playingRef.current?.button) { stop(); return }
    const ctx = audioContext()
    const out = ctx.createGain()
    out.connect(ctx.destination)
    const source = ctx.createBufferSource()
    source.buffer = audioBuffer
    source.connect(out)
    source.start()
    setPlayingAudio(true)
    playingRef.current = { button: { textContent: 'Stop', label: 'Recording' }, out, source, cues: [], timer: setTimeout(() => { setPlayingAudio(false); playingRef.current = null }, audioBuffer.duration * 1000 + 200) }
  }

  const noteName = (midi: number) => {
    const p = Score.spell(midi, key)
    return `${'CDEFGAB'[p.step]}${p.alter === -1 ? '♭' : p.alter === 1 ? '♯' : ''}${p.octave}`
  }

  const VALVES = ['123', '13', '23', '12', '1', '2', '', '123', '13', '23', '12', '1', '2', '', '23', '12', '1', '2', '', '12', '1', '2', '', '1', '2', '', '23', '12', '1', '2', '', '12', '1', '2', '']
  const finger = (midi: number) => {
    const v = VALVES[midi - 54]
    return v ? [...v].map((n, i) => <i key={i} className={v.includes(String(i + 1)) ? 'scribe-down' : ''}>{n}</i>) : <i>—</i>
  }

  const handleEdit = (action: string) => {
    const e = events[selectedNote]
    if (!e) return
    if (action === 'close') { setSelectedNote(-1); return }
    if (action === 'prev') { setSelectedNote(Math.max(0, selectedNote - 1)); return }
    if (action === 'next') { setSelectedNote(Math.min(events.length - 1, selectedNote + 1)); return }

    const steps: Record<string, number> = { up: 1, down: -1, octaveUp: 12, octaveDown: -12 }
    if (steps[action] !== undefined) {
      e.midi = Math.max(48, Math.min(96, e.midi + steps[action]))
    }
    if (action === 'longer') { e.len = e.len * 2 }
    if (action === 'shorter') { e.len = Math.max(3, e.len / 2) }
    if (action === 'staccato') { e.staccato = !e.staccato }
    if (action === 'slur') { e.slur = !e.slur }
    if (action === 'add') {
      events.splice(selectedNote + 1, 0, { midi: e.midi, pos: e.pos + e.len, len: Score.Q, staccato: false, slur: false, dyn: '' })
      setSelectedNote(selectedNote + 1)
    }
    if (action === 'delete') {
      events.splice(selectedNote, 1)
      setSelectedNote(-1)
    }
    setEvents([...events])
    drawScore()
  }

  if (section === 'start') {
    return (
      <div className="min-h-screen bg-paper text-ink">
        <header className="flex items-center justify-between p-4 border-b border-line">
          <h1 className="font-serif font-semibold text-lg">Trumpet Scribe</h1>
        </header>
        <main className="max-w-xl mx-auto p-6">
          <p className="mb-6">Give it a recording of one trumpet part and it writes out the music.</p>
          <div className="flex flex-wrap gap-4 mb-6">
            <label className="flex-1 flex items-center justify-center border-2 border-dashed border-line rounded-xl p-4 cursor-pointer hover:bg-brass/10 transition">
              <input id="file" type="file" accept="audio/*,.wav,.mp3,.m4a,.aac,.ogg,.flac,.caf,.aif,.aiff" className="hidden" onChange={e => e.target.files && handleFile(e.target.files[0])} />
              <span>Choose a recording</span>
            </label>
            <button className="scribe-solid flex-1 flex items-center justify-center rounded-xl px-4 py-3 font-semibold" onClick={handleRecord}>
              {isRecording ? <Mic className="mr-2" /> : null} {isRecording ? 'Stop recording' : 'Record'}
            </button>
          </div>
          <p className="text-ink-soft text-xs">One note at a time. Your audio is processed in the browser — nothing is uploaded.</p>

          {warning && <div className="mt-4 p-3 border border-brass bg-brass/10 text-brass rounded">{warning}</div>}
        </main>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="flex items-center justify-between p-4 border-b border-line">
        <button className="scribe-ghost flex items-center gap-2" onClick={() => { setSection('start'); setEvents([]); setNotes([]) }}>
          <ArrowLeft className="w-5 h-5" /> New
        </button>
        <h1 className="font-serif font-semibold text-lg">Trumpet Scribe</h1>
      </header>

      {section === 'busy' && (
        <div className="flex flex-col items-center justify-center py-20">
          <p>Listening…</p>
          <progress className="w-full max-w-md mt-4" value={0} max={1} />
        </div>
      )}

      {section === 'result' && (
        <main className="max-w-4xl mx-auto p-4">
          <div className="mb-4">
            <input
              type="text"
              value={title}
              onChange={e => setTitle(e.target.value)}
              className="w-full border-b border-line bg-transparent text-xl font-serif text-center px-2 focus:border-brass"
              placeholder="Title"
            />
          </div>

          <div className="flex gap-2 mb-4">
            <label className="text-xs text-ink-soft uppercase tracking-wider">Tempo</label>
            <button className="px-2 py-1 border rounded text-sm" onClick={() => setBpm(bpm / 2)}>÷2</button>
            <input
              type="number"
              min="30" max="260"
              value={bpm}
              onChange={e => setBpm(Math.max(30, Math.min(260, parseInt(e.target.value) || bpm)))}
              className="w-20 text-center border rounded px-2"
            />
            <button className="px-2 py-1 border rounded text-sm" onClick={() => setBpm(bpm * 2)}>×2</button>
          </div>

          <div className="flex gap-4 mb-4">
            <label className="text-xs text-ink-soft uppercase tracking-wider flex items-center gap-1">
              Time <select value={timeSig} onChange={e => setTimeSig(e.target.value)} className="border rounded px-2 py-1 text-sm">
                <option value="4/4">4/4</option>
                <option value="3/4">3/4</option>
                <option value="2/4">2/4</option>
                <option value="6/8">6/8</option>
              </select>
            </label>
            <label className="text-xs text-ink-soft uppercase tracking-wider flex items-center gap-1">
              Key <select value={String(key)} onChange={e => setKey(parseInt(e.target.value))} className="border rounded px-2 py-1 text-sm">
                {KEYS.map((name, i) => <option key={i} value={i - 6}>{name}</option>)}
              </select>
            </label>
            <label className="text-xs text-ink-soft uppercase tracking-wider flex items-center gap-1">
              Shortest note <select value={String(shortest)} onChange={e => { setShortest(parseInt(e.target.value)); rewrite(); drawScore() }} className="border rounded px-2 py-1 text-sm">
                <option value="3">32nd</option>
                <option value="6">16th</option>
                <option value="12">8th</option>
              </select>
            </label>
          </div>

          <div className="flex gap-4 mb-4">
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={triplets} onChange={e => { setTriplets(e.target.checked); rewrite(); drawScore() }} /> Triplets</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={swing} onChange={e => { setSwing(e.target.checked); rewrite(); drawScore() }} /> Swing</label>
            <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={expression} onChange={e => { setExpression(e.target.checked); drawScore() }} /> Slurs, staccato, loudness</label>
          </div>

          <div id="sheet" className="bg-white border border-line mb-4 min-h-[200px]" />
          {warning && <div className="p-3 border border-brass bg-brass/10 text-brass rounded mb-4">{warning}</div>}

          <div className="flex gap-2 mb-6">
            <button className="flex-1 scribe-solid py-2 rounded font-semibold" onClick={exportPdf}>PDF</button>
            <button className="flex-1 scribe-solid py-2 rounded font-semibold" onClick={exportXml}>MusicXML</button>
            <button className="flex-1 scribe-solid py-2 rounded font-semibold" onClick={exportMidi}>MIDI</button>
          </div>

          <div className="border-t border-line pt-4">
            <div className="flex gap-4 mb-2">
              <button className="scribe-solid flex-1 py-2 rounded font-semibold" onClick={playScore}>
                {playingScore ? 'Stop' : 'Play score'}
              </button>
              <button className="px-4 py-2 rounded font-semibold" onClick={() => { setSpeed(speed === 100 ? 75 : speed === 75 ? 50 : 100) }}>
                {speed}%
              </button>
              <button className="scribe-solid flex-1 py-2 rounded font-semibold" onClick={playAudio}>
                {playingAudio ? 'Stop' : 'Recording'}
              </button>
            </div>
            {selectedNote >= 0 && events[selectedNote] && (
              <div className="mt-4">
                <div className="flex items-center gap-4 mb-2">
                  <div className="scribe-fingering">{finger(events[selectedNote].midi)}</div>
                  <strong>{noteName(events[selectedNote].midi)}</strong>
                </div>
                <div className="scribe-keys">
                  <button onClick={() => handleEdit('up')} className="border rounded py-1 text-xs">Higher</button>
                  <button onClick={() => handleEdit('down')} className="border rounded py-1 text-xs">Lower</button>
                  <button onClick={() => handleEdit('octaveUp')} className="border rounded py-1 text-xs">Octave ↑</button>
                  <button onClick={() => handleEdit('octaveDown')} className="border rounded py-1 text-xs">Octave ↓</button>
                  <button onClick={() => handleEdit('longer')} className="border rounded py-1 text-xs">Longer</button>
                  <button onClick={() => handleEdit('shorter')} className="border rounded py-1 text-xs">Shorter</button>
                  <button onClick={() => handleEdit('add')} className="border rounded py-1 text-xs">Add after</button>
                  <button onClick={() => handleEdit('delete')} className="border rounded py-1 text-xs">Delete</button>
                  <button onClick={() => handleEdit('staccato')} className="border rounded py-1 text-xs">Staccato</button>
                  <button onClick={() => handleEdit('slur')} className="border rounded py-1 text-xs">Slur</button>
                </div>
                <button onClick={() => handleEdit('close')} className="mt-2 text-sm text-ink-soft underline">Done</button>
              </div>
            )}
          </div>
        </main>
      )}
    </div>
  )
}
