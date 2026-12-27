// The whole day said in one go. It comes back as separate cards on the home screen, each with its own yes.
import { useEffect, useRef, useState } from "react";
import { useLocation } from "wouter";
import { useApp } from "../app";
import { Icon } from "../icons";
import { canWait, deliver, keep, newNote, type Note } from "../outbox";
import { Page, Problem, useAction } from "../ui";
import { record, sayAloud } from "../voice";

const LONGEST_SECONDS = 5 * 60;

export function DayScreen() {
  const { say, me, trial } = useApp();
  const [, go] = useLocation();
  const work = useAction();
  const [recording, setRecording] = useState<{ stop: () => void }>();
  const [starting, setStarting] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [note, setNote] = useState<Note>();
  const [noMic, setNoMic] = useState(false);
  const live = useRef<{ stop: () => void }>(undefined);
  const gone = useRef(false);

  useEffect(() => {
    gone.current = false;
    return () => {
      gone.current = true;
      live.current?.stop();
    };
  }, []);
  useEffect(() => {
    if (!recording) return;
    const started = Date.now();
    const timer = setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 500);
    return () => clearInterval(timer);
  }, [recording]);

  const send = (what: Note) => void work.run(async () => {
    try {
      const { reply, cards } = await deliver(what);
      if (reply) void sayAloud(reply, me.language);
      go("/", { replace: true, state: { said: reply, first: cards.map((c) => c.id) } }); // the cards wait there
    } catch (error) {
      if (trial || !canWait(error)) throw error;
      await keep(what); // five minutes of talking must not be lost; home sends it when the network is back
      go("/");
    }
  });

  const start = async () => {
    setStarting(true);
    setNoMic(false);
    setSeconds(0);
    try {
      const now = await record(LONGEST_SECONDS * 1000);
      setStarting(false);
      live.current = now;
      if (gone.current) return now.stop();
      setRecording(now);
      const audio = await now.finished;
      setRecording(undefined);
      if (gone.current || !audio.size) return;
      const next = newNote({ audio, day: true });
      setNote(next);
      send(next);
    } catch {
      setStarting(false);
      setRecording(undefined);
      setNoMic(true);
    }
  };

  const clock = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  return (
    <Page title={say("day")} back={() => go("/")}>
      <p>{say("day_help")}</p>
      {(recording || work.busy) && <p className="clock" role="timer">{clock}</p>}
      <button className="button main wide mic" disabled={starting || work.busy || !me.voice_ok} aria-pressed={!!recording}
        onClick={() => (recording ? recording.stop() : void start())}>
        {!work.busy && <Icon name={recording ? "stop" : "mic"} />}
        <span aria-live="polite">{say(work.busy ? "day_working" : recording ? "stop" : "talk")}</span>
      </button>
      <Problem code={noMic ? "no_mic" : me.voice_ok ? work.error : "no_voice_consent"} />
      {work.error && note && <button className="button wide" onClick={() => send(note)}>{say("retry")}</button>}
    </Page>
  );
}
