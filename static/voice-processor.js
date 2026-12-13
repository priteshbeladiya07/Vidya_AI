// Collect short PCM blocks so the server can bound the recording by sample count.
class VoiceProcessor extends AudioWorkletProcessor {
  process(inputs) {
    const channel = inputs[0]?.[0];
    if (channel) {
      const samples = Int16Array.from(channel, value => Math.round(Math.max(-1, Math.min(1, value)) * 32767));
      this.port.postMessage(samples, [samples.buffer]);
    }
    return true;
  }
}

registerProcessor('voice-processor', VoiceProcessor);
