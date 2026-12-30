/* Runs the listening engine off the screen thread so the app stays responsive. */
import { Engine } from './engine.js';

self.onmessage = e => {
  try {
    const result = Engine.transcribe(e.data, p => self.postMessage({ progress: p }));
    self.postMessage({ result });
  } catch (err) {
    self.postMessage({ error: String(err && err.message || err) });
  }
};
