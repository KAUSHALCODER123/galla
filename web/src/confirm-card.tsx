// The card a shopkeeper checks before anything is written.
import { useState, type FormEvent } from "react";
import { api, ApiError, type Card, type Spoken } from "./api";
import { useApp } from "./app";
import { Icon } from "./icons";
import { Problem, useAction } from "./ui";
import { sayAloud } from "./voice";

type Props = { card: Card; aloud: boolean; onChange: (card: Card) => void; onClosed: (said: Spoken | null) => void; onStale: () => void };

export function ConfirmCard({ card, aloud, onChange, onClosed, onStale }: Props) {
  const { say, money, me } = useApp();
  const { busy, error, run } = useAction();
  const [typed, setTyped] = useState("");
  const [missed, setMissed] = useState(false);

  const act = (action: () => Promise<void>) => run(async () => {
    try {
      await action();
    } catch (e) {
      if (e instanceof ApiError && ["changed_elsewhere", "already_closed", "not_found"].includes(e.code)) onStale();
      throw e;
    }
  });
  const answer = (words: string) => act(async () => {
    const { card: next, understood, done } = await api.answer(card, words);
    setMissed(!understood);
    if (understood) setTyped("");
    if (!next) return onClosed(done);
    onChange(next);
    if (aloud) void sayAloud(next.say, me.language);
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (typed.trim()) void answer(typed.trim());
  };

  const question = card.question;
  const pot = card.lines.find((line) => line.pot)?.pot;
  return (
    <article className="card" aria-busy={busy}>
      <p className="heard"><q>{card.words}</q>
        <button className="square" onClick={() => void sayAloud(card.say, me.language)} aria-label={say("hear")}><Icon name="sound" /></button>
      </p>
      {card.lines.map((line, i) => (
        <div className="line" key={i}>
          <h2>{line.title}</h2>
          {line.amount !== null && <p className="amount">{money(line.amount)}</p>}
          {line.notes.map((note) => <p key={note}>{note}</p>)}
          {line.after && <p className="after">{line.after}</p>}
        </div>
      ))}
      {card.warnings.map((warning) => <p className="note warn" key={warning}>{warning}</p>)}

      {question ? (
        <div className="ask">
          <h3>{question.text}</h3>
          {question.options.map((o) => (
            <button className="button wide" key={o.value} disabled={busy} onClick={() => void answer(o.value)}>{o.label}</button>
          ))}
        </div>
      ) : (
        <>
          {pot && (
            <div className="choice" role="group">
              {([["cash", false], ["bank", true]] as const).map(([word, bank]) => (
                <button key={word} aria-pressed={pot === word} disabled={busy}
                  onClick={() => void act(async () => onChange(await api.pot(card, bank)))}>{say(word)}</button>
              ))}
            </div>
          )}
          <button className="button main wide" disabled={busy}
            onClick={() => void act(async () => onClosed((await api.confirm(card)).say))}>{say("yes")}</button>
        </>
      )}
      {missed && <p className="note warn" role="status">{say("not_got")}</p>}
      <Problem code={error} />
      <form className="row" onSubmit={submit}>
        <input value={typed} onChange={(e) => setTyped(e.target.value)} placeholder={say(question ? "answer" : "fix")}
          aria-label={say(question ? "answer" : "fix")} maxLength={600} />
        <button className="button" disabled={busy || !typed.trim()}>{say(question ? "send" : "fix_go")}</button>
      </form>
      <button className="plain" disabled={busy} onClick={() => void act(async () => { await api.reject(card); onClosed(null); })}>{say("no")}</button>
    </article>
  );
}
