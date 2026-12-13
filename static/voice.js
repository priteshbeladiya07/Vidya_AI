// This second recording starts only after the learner explicitly selects Groq.
export function recordForTranscription({onStart, onStop, onError}) {
  let stream, context, processor, timer;
  let closed = false;
  const samples = new Int16Array(16000 * 120);
  let count = 0;
  function release() {
    closed = true;
    clearTimeout(timer);
    stream?.getTracks().forEach(track => track.stop());
    processor?.disconnect();
    context?.close();
  }
  function stop() {
    if (closed) return;
    release();
    if (!samples.subarray(0, count).some(sample => Math.abs(sample) > 100)) {
      onError('No speech detected. Try again or type.');
      return;
    }
    onStop(new Blob([samples.subarray(0, count)], {type:'audio/pcm'}));
  }
  async function start() {
    try {
      context = new AudioContext({sampleRate:16000});
      await context.resume();
      await context.audioWorklet.addModule('/static/voice-processor.js');
      if (closed) return;
      stream = await navigator.mediaDevices.getUserMedia({audio:true});
      if (closed) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      processor = new AudioWorkletNode(context, 'voice-processor');
      processor.port.onmessage = ({data}) => {
        if (closed) return;
        const block = data.subarray(0, samples.length - count);
        samples.set(block, count);
        count += block.length;
        if (count === samples.length) stop();
      };
      context.createMediaStreamSource(stream).connect(processor).connect(context.destination);
      timer = setTimeout(stop, 120000);
      onStart();
    } catch (error) {
      if (closed) return;
      release();
      onError(error.name === 'NotAllowedError' ? 'Allow microphone access to record, or type your answer.' :
        'This browser could not start the microphone. You can still type.');
    }
  }
  return {start, stop, abort:release};
}
