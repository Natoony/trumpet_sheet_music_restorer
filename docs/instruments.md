# How music moves between instruments

`instruments.json` is the only list of instruments. The server reads it through `instruments.py`, and the web app
imports it. Each entry has:

| Field | Meaning |
| --- | --- |
| `id`, `name`, `family`, `also` | How the instrument is stored, shown, grouped and searched for |
| `diatonic`, `chromatic`, `octave` | From the note it reads to the note that is heard, as in MusicXML's `<transpose>`. B♭ trumpet is −1, −2, 0 |
| `clefs` | The clef it normally reads, then others it may use |
| `range` | Lowest and highest note it reads, as MIDI numbers |
| `program` | General MIDI sound, counted from 1 |

Transpositions, clefs and ranges come from MuseScore's instrument list, with its professional ranges. Saxophones stop at F6, the top of its
amateur range, because the notes above need special technique. The tests compare
the transpositions with music21.

## Who does what

1. **Reading a page** gives the notes as they are written on the page. It knows which instrument the page is for
   (`written_for`), but only to tell which clefs are possible. It does not transpose.
2. **Listening to a recording** gives sounding pitch, on the server and in the browser. It knows nothing about instruments.
3. **`build_score(written_for=…)`** in `score_builder.py` joins the readings and saves one score at concert pitch.
4. **`arrange(score, instrument)`** in `instruments.py` is the only place on the server that transposes. Everything a
   person sees is made from the saved score. In the browser, `src/lib/instruments.ts` does the same for recordings.

Whatever the reader is unsure about, or leaves out, goes through `notice(text, bar)` in `score_builder.py`. It is kept
inside the saved MusicXML, and the app shows it above the finished score.

Scores saved by the first version are B♭ trumpet parts. They say so in their `<transpose>` element, so `arrange` handles them
without changing the database.
