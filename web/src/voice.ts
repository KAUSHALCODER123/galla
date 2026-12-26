// The mic and the speaker.
import { api, type Lang, type Spoken } from "./api";
import { webCode } from "./words";

export const LONGEST_MS = 28_000; // Sarvam's quick speech API takes up to 30 seconds
const FORMATS = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

let open = 0;
/** True while the shopkeeper is speaking, so nothing should make a noise. */
export const micOpen = (): boolean => open > 0;

/** Rings until the returned function is called. The screen shows the call even when the browser allows no sound. */
export function ringtone(): () => void {
  const sound = new AudioContext();
  const beep = () => {
    navigator.vibrate?.([400, 200, 400]);
    for (const [after, pitch] of [[0, 660], [0.25, 880], [0.5, 660], [0.75, 880]] as const) {
      const tone = sound.createOscillator();
      const volume = sound.createGain();
      tone.frequency.value = pitch;
      volume.gain.setValueAtTime(0.25, sound.currentTime + after);
      volume.gain.exponentialRampToValueAtTime(0.001, sound.currentTime + after + 0.24);
      tone.connect(volume).connect(sound.destination);
      tone.start(sound.currentTime + after);
      tone.stop(sound.currentTime + after + 0.25);
    }
  };
  beep();
  const timer = setInterval(beep, 2500);
  return () => {
    clearInterval(timer);
    navigator.vibrate?.(0);
    void sound.close();
  };
}

/** Starts recording. `finished` resolves with the audio after stop(), or by itself at `longest`. */
export async function record(longest = LONGEST_MS): Promise<{ stop: () => void; finished: Promise<Blob> }> {
  hush();
  const mic = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true },
  });
  const mimeType = FORMATS.find((f) => MediaRecorder.isTypeSupported(f));
  const recorder = new MediaRecorder(mic, { ...(mimeType && { mimeType }), audioBitsPerSecond: 32_000 });
  // A phone that goes to sleep stops the recording. Not every browser can prevent it.
  const awake = await navigator.wakeLock?.request("screen").catch(() => undefined);
  const parts: Blob[] = [];
  recorder.ondataavailable = (e) => parts.push(e.data);
  const stop = () => {
    if (recorder.state !== "inactive") recorder.stop();
  };
  const timer = setTimeout(stop, longest);
  const finished = new Promise<Blob>((resolve) => {
    recorder.onstop = () => {
      open -= 1;
      clearTimeout(timer);
      void awake?.release();
      mic.getTracks().forEach((track) => track.stop());
      resolve(new Blob(parts, { type: recorder.mimeType }));
    };
  });
  recorder.start();
  open += 1;
  return { stop, finished };
}

let playing: HTMLAudioElement | null = null;
let turn = 0;

export function hush(): void {
  turn += 1;
  playing?.pause();
  playing = null;
  window.speechSynthesis?.cancel();
}

/** Plays a recording. Resolves when it is over or something else is played. */
export async function playBack(audio: Blob): Promise<void> {
  hush();
  const url = URL.createObjectURL(audio);
  const sound = (playing = new Audio(url));
  const over = new Promise<void>((resolve) => {
    sound.onended = sound.onpause = sound.onerror = () => resolve();
  });
  try {
    await sound.play();
    await over;
  } finally {
    URL.revokeObjectURL(url);
  }
}

/** Says a sentence in Sarvam's voice, or the phone's own when that is not available. */
export async function sayAloud(spoken: Spoken, lang: Lang): Promise<void> {
  hush();
  const mine = turn;
  const audio = await api.speech(spoken.speech).catch(() => null);
  if (mine !== turn) return; // something newer was said, or the mic was opened
  if (audio) {
    const url = URL.createObjectURL(audio);
    playing = new Audio(url);
    playing.onended = () => URL.revokeObjectURL(url);
    await playing.play().catch(() => {});
    return;
  }
  if (!("speechSynthesis" in window)) return;
  const words = new SpeechSynthesisUtterance(spoken.speech);
  words.lang = `${webCode(lang).slice(0, 2)}-IN`;
  window.speechSynthesis.speak(words);
}
