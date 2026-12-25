// The mic and the speaker.
import { api, type Lang, type Spoken } from "./api";
import { webCode } from "./words";

const LONGEST_MS = 28_000; // Sarvam's quick speech API takes up to 30 seconds
const FORMATS = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

/** Starts recording. `finished` resolves with the audio after stop(), or by itself at 28 seconds. */
export async function record(): Promise<{ stop: () => void; finished: Promise<Blob> }> {
  hush();
  const mic = await navigator.mediaDevices.getUserMedia({
    audio: { channelCount: 1, noiseSuppression: true, echoCancellation: true },
  });
  const mimeType = FORMATS.find((f) => MediaRecorder.isTypeSupported(f));
  const recorder = new MediaRecorder(mic, { ...(mimeType && { mimeType }), audioBitsPerSecond: 32_000 });
  const parts: Blob[] = [];
  recorder.ondataavailable = (e) => parts.push(e.data);
  const stop = () => {
    if (recorder.state !== "inactive") recorder.stop();
  };
  const timer = setTimeout(stop, LONGEST_MS);
  const finished = new Promise<Blob>((resolve) => {
    recorder.onstop = () => {
      clearTimeout(timer);
      mic.getTracks().forEach((track) => track.stop());
      resolve(new Blob(parts, { type: recorder.mimeType }));
    };
  });
  recorder.start();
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
