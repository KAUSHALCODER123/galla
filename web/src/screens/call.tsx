// The evening check, spoken in the app. It uses the same script as the phone call.
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "wouter";
import { api, type CallTurn } from "../api";
import { useApp } from "../app";
import { Icon } from "../icons";
import { TalkBar } from "../talk";
import { Failed, Loading, Page, Problem, useAction } from "../ui";
import { hush, sayAloud } from "../voice";
import { problem } from "../words";

type Said = { who: "galla" | "you"; text: string };

export function Call() {
  const { say, me, refresh } = useApp();
  const [, go] = useLocation();
  const [call, setCall] = useState<CallTurn>();
  const [talk, setTalk] = useState<Said[]>([]);
  const { busy, error, run } = useAction();
  const end = useRef<HTMLDivElement>(null);

  const galla = useCallback((turn: CallTurn) => {
    setCall(turn);
    setTalk((all) => [...all, { who: "galla", text: turn.say.text }]);
    void sayAloud(turn.say, me.language);
  }, [me.language]);
  const begin = useCallback(() => run(async () => {
    galla(await api.startCall());
    void refresh(); // picking up moves the next daily call
  }), [run, galla, refresh]);

  useEffect(() => {
    void begin();
    return hush;
  }, [begin]);
  useEffect(() => void end.current?.scrollIntoView({ block: "end" }), [talk]);

  const turn = async (words: string) => {
    if (!call) return;
    setTalk((all) => [...all, { who: "you", text: words || "..." }]);
    galla(await api.callTurn(call.id, words));
  };
  const reply = (words: string) => void run(() => turn(words));
  const listen = (audio: Blob) => void run(async () => turn((await api.transcript(audio)).words));

  return (
    <Page title={say("call_title")} back={() => go("/")} aside={
      <Link className="square" href="/daily" aria-label={say("daily")}><Icon name="clock" /></Link>
    }>
      {!call && (error ? <Failed text={problem(say, error)} again={say("retry")} onAgain={() => void begin()} /> : <Loading />)}
      <ol className="chat" aria-live="polite">
        {talk.map((said, i) => <li key={i} className={said.who}>{said.text}</li>)}
      </ol>
      {call && <Problem code={error} />}
      {call && !call.ended && (
        <div className="dock">
          <div className="pair">
            <button className="button" disabled={busy} onClick={() => reply("haan")}>{say("haan")}</button>
            <button className="button" disabled={busy} onClick={() => reply("nahi")}>{say("nahi")}</button>
          </div>
          <TalkBar busy={busy} hint="type_here" onWords={reply} onAudio={listen} />
        </div>
      )}
      {call?.ended && <button className="button main wide" onClick={() => go("/")}>{say("see_plan")}</button>}
      <div ref={end} />
    </Page>
  );
}
