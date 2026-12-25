// The evening check, spoken in the app. It uses the same script as the phone call.
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useLocation } from "wouter";
import { api, type CallTurn } from "../api";
import { useApp } from "../app";
import { Icon } from "../icons";
import { TalkBar } from "../talk";
import { goLive } from "../live";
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
  const [live, setLive] = useState<"off" | "opening" | "on">("off");
  const attempt = useRef(0); // moves on when the shopkeeper hangs up or leaves
  const line = useRef<{ stop: () => void }>(undefined);
  const end = useRef<HTMLDivElement>(null);

  const galla = useCallback((turn: CallTurn) => {
    setCall(turn);
    setTalk((all) => [...all, { who: "galla", text: turn.say.text }]);
  }, []);
  const hangUp = useCallback(() => {
    attempt.current += 1;
    line.current?.stop();
    line.current = undefined;
    setLive("off");
  }, []);
  /** Sarvam's voice agent holds the call. Any trouble, and the same check goes on here with buttons. */
  const pickUp = useCallback(async (started: CallTurn) => {
    const mine = (attempt.current += 1);
    setLive("opening");
    try {
      const opened = await goLive(await api.goLive(started.id), {
        heard: async (words) => {
          setTalk((all) => [...all, { who: "you", text: words }]);
          const turn = await api.callTurn(started.id, words);
          galla(turn);
          return { speech: turn.say.speech, ended: turn.ended };
        },
        sayInstead: (speech) => void sayAloud({ text: speech, speech }, me.language),
        closed: () => {
          line.current = undefined;
          setLive("off");
        },
      });
      if (mine !== attempt.current) return opened.stop();
      line.current = opened;
      setLive("on");
    } catch {
      if (mine !== attempt.current) return;
      setLive("off");
      void sayAloud(started.say, me.language);
    }
  }, [galla, me.language]);
  const begin = useCallback(() => run(async () => {
    const started = await api.startCall();
    galla(started);
    void refresh(); // picking up moves the next daily call
    if (me.live_calls && me.voice_ok) void pickUp(started);
    else void sayAloud(started.say, me.language);
  }), [run, galla, refresh, pickUp, me.live_calls, me.voice_ok, me.language]);

  useEffect(() => {
    void begin();
    return () => {
      hangUp();
      hush();
    };
  }, [begin, hangUp]);
  useEffect(() => void end.current?.scrollIntoView({ block: "end" }), [talk]);

  const turn = async (words: string) => {
    if (!call) return;
    setTalk((all) => [...all, { who: "you", text: words || "..." }]);
    const next = await api.callTurn(call.id, words);
    galla(next);
    void sayAloud(next.say, me.language);
  };
  const reply = (words: string) => {
    hangUp();
    void run(() => turn(words));
  };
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
          {live !== "off" ? (
            <div className="listening">
              <p role="status"><Icon name="mic" />{say(live === "on" ? "live_on" : "live_opening")}</p>
              <button className="plain" onClick={hangUp}>{say("live_off")}</button>
            </div>
          ) : <TalkBar busy={busy} hint="type_here" onWords={reply} onAudio={listen} />}
        </div>
      )}
      {call?.ended && <button className="button main wide" onClick={() => go("/")}>{say("see_plan")}</button>}
      <div ref={end} />
    </Page>
  );
}
