// Sends the mic to live.ts as 16-bit sound, a tenth of a second at a time.
registerProcessor("mic", class extends AudioWorkletProcessor {
  constructor() {
    super();
    this.part = new Int16Array(sampleRate / 10);
    this.full = 0;
  }
  process([[channel]]) {
    for (const x of channel ?? []) {
      this.part[this.full++] = Math.max(-1, Math.min(1, x)) * 32767;
      if (this.full === this.part.length) {
        this.port.postMessage(this.part.slice().buffer);
        this.full = 0;
      }
    }
    return true;
  }
});
