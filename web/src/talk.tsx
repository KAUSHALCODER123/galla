// The one way to say something: hold a mic open, or type. Used at home, on the call and on cards.
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useApp } from "./app";
import { Icon } from "./icons";
import { hush, record } from "./voice";
import { problem, type Word } from "./words";

type Props = { onWords: (words: string) => void; onAudio: (audio: Blob) => void; busy: boolean; hint: Word };

export function TalkBar({ onWords, onAudio, busy, hint }: Props) {
  const { say, me } = useApp();
  const [words, setWords] = useState("");
  const [recording, setRecording] = useState<{ stop: () => void }>();
  const [error, setError] = useState<string>();
  const starting = useRef(false);
  const gone = useRef(false);
  const live = useRef<{ stop: () => void }>(undefined);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      live.current?.stop();
    };
  }, []);

  async function mic() {
    if (recording) return recording.stop();
    if (starting.current) return;
    starting.current = true;
    setError(undefined);
    try {
      const now = await record();
      live.current = now;
      if (gone.current) return now.stop();
      setRecording(now);
      const audio = await now.finished;
      setRecording(undefined);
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
    <section className="talk" aria-label={say("talk")}>
      {error && <p className="note bad" role="alert">{problem(say, error)}</p>}
      {me.voice_ok && me.mock && <p className="small">{say("mock_voice")}</p>}
      <form className="row" onSubmit={type}>
        {!recording && !busy && (
          <input value={words} onChange={(e) => setWords(e.target.value)} placeholder={say(hint)} aria-label={say(hint)} maxLength={600} enterKeyHint="send" />
        )}
        {words.trim() && !recording && !busy ? <button className="button main">{say("send")}</button> : me.voice_ok ? (
          <button type="button" className={`button main mic ${recording || busy ? "whole" : ""}`} onClick={() => void mic()} disabled={busy} aria-pressed={!!recording}>
            {!busy && <Icon name={recording ? "stop" : "mic"} />}
            <span aria-live="polite">{say(busy ? "thinking" : recording ? "stop" : "talk")}</span>
          </button>
        ) : <button className="button main" disabled>{say(busy ? "thinking" : "send")}</button>}
      </form>
    </section>
  );
}
