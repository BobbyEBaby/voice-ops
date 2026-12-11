// Collects microphone audio into packets of 16-bit samples (the AudioContext runs at 16 kHz: 1600 = 100 ms).
class MicPackets extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const n = (options && options.processorOptions && options.processorOptions.packet) || 1600;
    this.buf = new Int16Array(n);
    this.n = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        const s = Math.max(-1, Math.min(1, ch[i]));
        this.buf[this.n++] = s < 0 ? s * 32768 : s * 32767;
        if (this.n === this.buf.length) {
          const out = this.buf.slice(0);
          this.port.postMessage(out.buffer, [out.buffer]);
          this.n = 0;
        }
      }
    }
    return true;
  }
}
registerProcessor("mic-packets", MicPackets);
