// The one way to say something: hold a mic open, or type. Used at home, on the call and on cards.
import { useEffect, useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { useApp } from "./app";
import { Icon } from "./icons";
import { hush, LONGEST_MS, record } from "./voice";
import { problem, type Word } from "./words";

type Props = { onWords: (words: string) => void; onAudio: (audio: Blob) => void; busy: boolean; hint: Word };

const HELD_MS = 500; // a shorter press is a tap, which leaves the mic open
const WARN_SECONDS = 8;

export function TalkBar({ onWords, onAudio, busy, hint }: Props) {
  const { say, me } = useApp();
  const [words, setWords] = useState("");
  const [recording, setRecording] = useState<{ stop: () => void }>();
  const [error, setError] = useState<string>();
  const [left, setLeft] = useState(LONGEST_MS / 1000);
  const [full, setFull] = useState(false);
  const bar = useRef<HTMLElement>(null);
  // The mic warning, translated labels and safe area can all change the bar's height.
  useLayoutEffect(() => {
    const element = bar.current;
    if (!element) return;
    const root = document.documentElement;
    const measure = () => root.style.setProperty("--talk-height", element.offsetHeight + "px");
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(element);
    return () => {
      observer.disconnect();
      root.style.removeProperty("--talk-height");
    };
  }, []);
  const starting = useRef(false);
  const pressed = useRef(0);
  const gone = useRef(false);
  const live = useRef<{ stop: () => void }>(undefined);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      live.current?.stop();
    };
  }, []);

  useEffect(() => {
    if (!recording) return;
    const ends = Date.now() + LONGEST_MS;
    const timer = setInterval(() => setLeft(Math.ceil((ends - Date.now()) / 1000)), 250);
    return () => clearInterval(timer);
  }, [recording]);

  // Hold and speak, or tap once to start and once to stop. Holding is hard for some people.
  const press = () => {
    pressed.current = recording ? 0 : Date.now();
    void mic();
  };
  const release = () => {
    if (pressed.current && Date.now() - pressed.current > HELD_MS) live.current?.stop();
    pressed.current = 0;
  };

  async function mic() {
    if (recording) return recording.stop();
    if (starting.current) return;
    starting.current = true;
    setError(undefined);
    setFull(false);
    setLeft(LONGEST_MS / 1000);
    try {
      const now = await record();
      const began = Date.now();
      live.current = now;
      if (gone.current) return now.stop();
      setRecording(now);
      const audio = await now.finished;
      setRecording(undefined);
      setFull(Date.now() - began > LONGEST_MS - 500);
      if (!gone.current && audio.size) onAudio(audio);
    } catch {
      setError("no_mic");
    } finally {
      starting.current = false;
    }
  }

  function type(event: FormEvent) {
    event.preventDefault();
    if (!words.trim() || busy) return;
    hush();
    onWords(words.trim());
    setWords("");
  }

  return (
    <section ref={bar} className="talk" aria-label={say("talk")}>
      {error && <p className="note bad" role="alert">{problem(say, error)}</p>}
      {full && !recording && <p className="note" role="status">{say("mic_full")}</p>}
      {me.voice_ok && me.mock && <p className="small">{say("mock_voice")}</p>}
      <form className="row" onSubmit={type}>
        {!recording && !busy && (
          <input value={words} onChange={(e) => setWords(e.target.value)} placeholder={say(hint)} aria-label={say(hint)} maxLength={600} enterKeyHint="send" />
        )}
        {words.trim() && !recording && !busy ? <button className="button main">{say("send")}</button> : me.voice_ok ? (
          <button type="button" className={`button main mic ${recording || busy ? "whole" : ""}`} disabled={busy}
            onPointerDown={(e) => e.button === 0 && press()} onPointerUp={release} onPointerCancel={release}
            onClick={(e) => e.detail === 0 && void mic()} onContextMenu={(e) => e.preventDefault()} aria-pressed={!!recording}>
            {!busy && <Icon name={recording ? "stop" : "mic"} />}
            <span aria-live="polite">{say(busy ? "thinking" : recording ? "stop" : "talk")}{recording && left <= WARN_SECONDS && ` ${Math.max(0, left)}`}</span>
          </button>
        ) : <button className="button main" disabled>{say(busy ? "thinking" : "send")}</button>}
      </form>
    </section>
  );
}
