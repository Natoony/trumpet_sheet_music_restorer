declare module './js/engine.js' {
  export const Engine: { SR: number; transcribe: (samples: Float32Array, onProgress?: (p: number) => void) => { notes: any[]; tuningCents: number; duration: number; clarity: number } }
}

declare module './js/score.js' {
  export const TRANSPOSE: number
  export const Q: number
  export function estimateTempo(notes: any[]): number
  export function detectSwing(notes: any[], bpm: number): boolean
  export function quantize(notes: any[], bpm: number, opts?: any): any[]
  export function detectMeter(events: any[]): { beats: number; shift: number }
  export function detectKey(events: any[]): number
  export function spell(midi: number, fifths: number): { step: number; alter: number; octave: number }
  export function keyAlter(step: number, fifths: number): number
  export function layoutBars(events: any[], beats?: number, beatType?: number): { bars: any[][]; barLen: number; beat: number }
  export function toMusicXML(events: any[], opts?: any): string
  export function toMidi(events: any[], bpm: number, opts?: any): Uint8Array
  export function heard(tick: number, swing: boolean): number
}

declare module './js/render.js' {
  export function render(events: any[], opts: any): string
}
