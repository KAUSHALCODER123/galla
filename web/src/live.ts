// A live call with Sarvam's voice agent. The agent listens and speaks. Galla's server decides every sentence:
// what the agent hears goes to the server first, and its voice is played only when it repeats the server's words.
import type { LiveCall } from "./api";
import { hush } from "./voice";

const RATE = 16_000;
const OPEN_MS = 10_000;
// Sarvam can send one answer twice, "Haan" and then "Haan, likh do". Taken as two, the second yes would
// answer the next question. So wait a moment and take them together.
const SETTLE_MS = 900;

type Listener = {
  /** The shopkeeper's words. Resolves with what the server wants said. */
  heard: (words: string) => Promise<{ speech: string; ended: boolean }>;
  /** The agent said something else. Say this in our own voice instead. */
  sayInstead: (speech: string) => void;
  /** The line closed. `finished` is true when the evening check itself was over. */
  closed: (finished: boolean) => void;
};
type FromSarvam = { type: string; role?: string; content?: string; audio_base64?: string; sample_rate?: number };

const bare = (text: string) => text.normalize("NFC").toLowerCase().replace(/[\p{P}\p{S}\s]/gu, "");
export const repeats = (agent: string, server: string): boolean => !!bare(agent) && bare(server).includes(bare(agent));
export const together = (before: string, now: string): string =>
  !before || bare(now).startsWith(bare(before)) ? now : bare(before).startsWith(bare(now)) ? before : `${before} ${now}`;

export async function goLive(call: LiveCall, on: Listener): Promise<{ stop: () => void }> {
  hush();
  const mic = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true, autoGainControl: true },
  });
  const sound = new AudioContext({ sampleRate: RATE });
  const line = new WebSocket(`${call.url}${call.url.includes("?") ? "&" : "?"}${new URLSearchParams({
    user_identifier: "shopkeeper", user_identifier_type: "custom", interaction_type: "call",
    input_sample_rate: String(RATE), output_sample_rate: String(RATE),
  })}`);
  const send = (message: object) => {
    if (line.readyState === WebSocket.OPEN) line.send(JSON.stringify({ origin: "client", timestamp: Date.now() / 1000, ...message }));
  };

  let started = false;
  let stopped = false;
  let finished = false;
  let words = "";
  let settle: ReturnType<typeof setTimeout> | undefined;
  let answering: Promise<unknown> = Promise.resolve();
  let speech = call.greeting; // what the server wants said now
  let allowed: Promise<boolean> = Promise.resolve(true);
  let playing: AudioBufferSourceNode[] = [];
  let quietAt = 0;

  function silence() {
    playing.forEach((part) => part.stop());
    playing = [];
    quietAt = 0;
  }
  function stop() {
    if (stopped) return;
    stopped = true;
    clearTimeout(settle);
    send({ type: "client.action.interaction_end" });
    line.close();
    silence();
    mic.getTracks().forEach((track) => track.stop());
    void sound.close();
  }
  function close() {
    if (stopped) return;
    stop();
    on.closed(finished);
  }
  function play(base64: string, rate: number) {
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    const wave = Float32Array.from(new Int16Array(bytes.buffer, 0, bytes.length >> 1), (x) => x / 32768);
    if (!wave.some((x) => Math.abs(x) > 0.01) && quietAt < sound.currentTime) return; // the pause between sentences
    const buffer = sound.createBuffer(1, wave.length, rate);
    buffer.copyToChannel(wave, 0);
    const part = sound.createBufferSource();
    part.buffer = buffer;
    part.connect(sound.destination);
    quietAt = Math.max(quietAt, sound.currentTime + 0.05);
    part.start(quietAt);
    quietAt += buffer.duration;
    playing.push(part);
    part.onended = () => (playing = playing.filter((p) => p !== part));
  }
  function answer() {
    clearTimeout(settle);
    const said = words;
    words = "";
    answering = answering.then(async () => {
      const reply = await on.heard(said);
      speech = reply.speech;
      if (!reply.ended) return;
      finished = true;
      mic.getTracks().forEach((track) => track.stop());
      // Let the goodbye be heard, then hang up.
      const from = Date.now();
      const timer = setInterval(() => {
        const heardIt = Date.now() - from > 5000 && sound.state !== "closed" && quietAt < sound.currentTime;
        if (heardIt || stopped || Date.now() - from > 30_000) {
          clearInterval(timer);
          close();
        }
      }, 300);
    }).catch(close); // the server could not be reached: carry on without the live call
  }

  const opened = new Promise<void>((yes, no) => {
    const late = setTimeout(() => no(new Error("late")), OPEN_MS);
    line.onopen = () => {
      send({
        type: "client.action.interaction_start", agent_variables: { call_pass: call.call_pass },
        initial_language_name: call.language, initial_bot_message: call.greeting,
      });
      started = true;
    };
    line.onclose = () => {
      no(new Error("closed"));
      close();
    };
    line.onmessage = (event) => {
      const message = JSON.parse(event.data as string) as FromSarvam;
      if (message.type === "server.system.ping") return send({ type: "client.system.pong" });
      if (message.type === "server.action.interaction_connected") {
        clearTimeout(late);
        return yes();
      }
      if (message.type === "server.action.interaction_end") return finished ? undefined : close();
      if (message.type === "server.event.user_interrupt") return silence();
      if (message.audio_base64) {
        const { audio_base64: audio, sample_rate: rate = RATE } = message;
        return void allowed.then((fine) => fine && !stopped && play(audio, rate));
      }
      if (message.type !== "server.event.transcription" || !message.content) return;
      if (message.role === "user") {
        // Its own question coming back through the phone's speaker is not an answer.
        const talking = quietAt > sound.currentTime - 1.5;
        if (talking && bare(message.content).length > 4 && repeats(message.content, speech)) return;
        words = together(words, message.content);
        clearTimeout(settle);
        settle = setTimeout(answer, SETTLE_MS);
        return;
      }
      const agent = message.content;
      if (words) answer(); // it took its turn, so the shopkeeper's is over
      allowed = answering.then(() => {
        const fine = repeats(agent, speech);
        if (!fine && !stopped) on.sayInstead(speech);
        return fine;
      });
    };
  });

  opened.catch(() => {}); // it is awaited below, after the mic is ready
  try {
    await sound.audioWorklet.addModule("/mic.js");
    await sound.resume();
    // Sarvam answers only once it can hear the mic.
    const ear = new AudioWorkletNode(sound, "mic");
    sound.createMediaStreamSource(mic).connect(ear);
    ear.port.onmessage = ({ data }: MessageEvent<ArrayBuffer>) => started && send({
      type: "client.media.audio_chunk", audio_base64: btoa(String.fromCharCode(...new Uint8Array(data))),
      format: "audio/wav", sample_rate: RATE,
    });
    await opened;
  } catch (error) {
    stop();
    throw error;
  }
  return { stop };
}
