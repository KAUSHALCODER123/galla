// A new shop's first two questions: who owes you, and should Galla call in the evening. Both can be skipped.
// The cash in the box is asked next, by the home screen.
import { useState } from "react";
import { useLocation } from "wouter";
import { useAnswer } from "../answer";
import { api, type Card } from "../api";
import { useApp } from "../app";
import { ConfirmCard } from "../confirm-card";
import { firstTime } from "../howto";
import { TalkBar } from "../talk";
import { Loaded, Page, Problem, useAction, useLoad } from "../ui";
import { Schedule } from "./daily";

export function SetupScreen() {
  const [, go] = useLocation();
  const [named, setNamed] = useState(false);
  return named ? <Calls onDone={() => go(firstTime.yes() ? "/howto" : "/")} /> : <Names onDone={() => setNamed(true)} />;
}

type Step = { onDone: () => void };

function Names({ onDone }: Step) {
  const { say, money } = useApp();
  const { busy, error, run } = useAction();
  const [cards, setCards] = useState<Card[]>([]);
  const [written, setWritten] = useState<Card[]>([]);
  const [reply, setReply] = useState<string>();
  const drop = (card: Card) => setCards((now) => now.filter((c) => c.id !== card.id));

  const list = async (words: string) => {
    const heard = await api.firstNames(words, crypto.randomUUID());
    setReply(heard.reply?.text);
    setCards((now) => [...now, ...heard.cards]);
  };
  const saveAll = () => void run(async () => {
    for (const card of cards) {
      await api.confirm(card);
      drop(card);
      setWritten((now) => [...now, card]);
    }
  });

  // A card that asks something is answered by the same mic. Otherwise it takes more names.
  const unclear = cards.find((card) => card.question);
  const swap = (next: Card) => setCards((now) => now.map((c) => (c.id === next.id ? next : c)));
  const bar = useAnswer(unclear, { onChange: swap, onClosed: () => unclear && drop(unclear) });
  return (
    <Page title={say("setup_names")}>
      <p>{say("setup_names_help")}</p>
      <Problem code={error ?? bar.error} />
      {reply && <p className="note" role="status">{reply}</p>}
      {unclear && (
        <ConfirmCard key={unclear.id} card={unclear} aloud={false} missed={bar.missed} onStale={() => drop(unclear)}
          onChange={swap} onClosed={() => drop(unclear)} />
      )}
      <ul className="list">
        {[...written, ...cards.filter((card) => !card.question)].map((card) => (
          <li key={card.id}>
            <span><b>{card.lines[0]?.title}</b>{written.includes(card) && <small>{say("saved")}</small>}</span>
            <span className="end">
              <b>{money(card.lines[0]?.amount ?? 0)}</b>
              {!written.includes(card) && (
                <button className="chip" disabled={busy} onClick={() => void run(async () => { await api.reject(card); drop(card); })}>{say("no")}</button>
              )}
            </span>
          </li>
        ))}
      </ul>
      {cards.length > 0 && !unclear && <button className="button main wide" disabled={busy} onClick={saveAll}>{say("setup_all")}</button>}
      {cards.length === 0 && <button className="button wide" disabled={busy} onClick={onDone}>{say(written.length ? "setup_next" : "setup_skip")}</button>}
      {unclear
        ? <TalkBar busy={busy || bar.busy} hint="reply_here" onWords={bar.onWords} onAudio={bar.onAudio} />
        : <TalkBar busy={busy} hint="type_here" onWords={(words) => void run(() => list(words))}
            onAudio={(audio) => void run(async () => list((await api.transcript(audio)).words))} />}
    </Page>
  );
}

function Calls({ onDone }: Step) {
  const { say } = useApp();
  const page = useLoad(api.calls);
  return (
    <Page title={say("setup_calls")}>
      <p>{say("setup_calls_help")}</p>
      <p className="note">{say("daily_help")}</p>
      <Loaded from={page}>{(data) => <Schedule daily={data} onSaved={async () => onDone()} />}</Loaded>
      <button className="plain" onClick={onDone}>{say("setup_skip")}</button>
    </Page>
  );
}
