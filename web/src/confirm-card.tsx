// The card a shopkeeper checks before anything is written.
import { useEffect, useRef, useState } from "react";
import { api, ApiError, type Card, type Spoken } from "./api";
import { useApp } from "./app";
import { Icon } from "./icons";
import { Problem, useAction } from "./ui";
import { sayAloud } from "./voice";

type Props = { card: Card; aloud: boolean; missed: boolean; pending?: boolean; onChange: (card: Card) => void; onClosed: (said: Spoken | null, person?: string | null) => void; onStale: () => void };

export function ConfirmCard({ card, aloud, missed, pending, onChange, onClosed, onStale }: Props) {
  const { say, money, me } = useApp();
  const { busy: acting, error, run } = useAction();
  const busy = acting || !!pending;
  const article = useRef<HTMLElement>(null);
  useEffect(() => {
    const element = article.current;
    if (!element) return;
    element.focus({ preventScroll: true });
    const available = document.querySelector(".talk")?.getBoundingClientRect().top ?? innerHeight;
    const { top, bottom, height } = element.getBoundingClientRect();
    const inset = Math.max(0, document.querySelector(".trial-task")?.getBoundingClientRect().bottom ?? 0);
    if (top < inset || height + 24 > available - inset) window.scrollBy(0, top - inset - 12);
    else if (bottom + 12 > available) window.scrollBy(0, bottom + 12 - available);
  }, [card.id, card.version]);
  const [lost, setLost] = useState(false);

  const act = (action: () => Promise<void>) => run(async () => {
    try {
      await action();
    } catch (e) {
      if (e instanceof ApiError && ["changed_elsewhere", "already_closed", "not_found"].includes(e.code)) onStale();
      throw e;
    }
  });
  const answer = (words: string) => act(async () => {
    const { card: next, understood, done, person } = await api.answer(card, words);
    setLost(!understood);
    if (!next) return onClosed(done, person);
    onChange(next);
    if (aloud) void sayAloud(next.say, me.language);
  });

  const question = card.question;
  const pot = card.lines.find((line) => line.pot)?.pot;
  return (
    <article ref={article} tabIndex={-1} className="card" aria-busy={busy}>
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
      {card.goods.length > 0 && (
        <details><summary>{say("bill_goods")} ({card.goods.length})</summary><ul>{card.goods.map((g, i) => <li key={i}>{g}</li>)}</ul></details>
      )}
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
            onClick={() => void act(async () => { const { say: said, person } = await api.confirm(card); onClosed(said, person); })}>{say(card.removes ? "undo_yes" : "yes")}</button>
        </>
      )}
      {(lost || missed) && <p className="note warn" role="status">{say("not_got")}</p>}
      <Problem code={error} />
      <button className="plain" disabled={busy} onClick={() => void act(async () => { await api.reject(card); onClosed(null); })}>{say("no")}</button>
    </article>
  );
}
