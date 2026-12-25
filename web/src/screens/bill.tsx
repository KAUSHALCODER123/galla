// A photo or PDF of a bill or loan paper, read by Sarvam, shown beside the card it became.
import { useEffect, useState, type ChangeEvent } from "react";
import { useLocation } from "wouter";
import { useAnswer } from "../answer";
import { api, type Card, type Spoken } from "../api";
import { useApp } from "../app";
import { ConfirmCard } from "../confirm-card";
import { Icon } from "../icons";
import { shrink } from "../photo";
import { TalkBar } from "../talk";
import { Page, Problem, useAction } from "../ui";
import { sayAloud } from "../voice";

type Paper = { id: string; file: Blob; url: string | null };

export function BillScreen() {
  const { say, me } = useApp();
  const [, go] = useLocation();
  const reading = useAction();
  const [paper, setPaper] = useState<Paper>();
  const [card, setCard] = useState<Card>();
  const [said, setSaid] = useState<Spoken | null>(null);

  useEffect(() => () => { if (paper?.url) URL.revokeObjectURL(paper.url); }, [paper]);

  useEffect(() => { if (card) document.querySelector(".card")?.scrollIntoView({ block: "end" }); }, [card]);

  const read = (from: Paper) => void reading.run(async () => {
    const { cards, reply } = await api.bill(from.file, from.id);
    setCard(cards[0]);
    setSaid(reply);
    const first = reply ?? cards[0]?.say;
    if (first) void sayAloud(first, me.language);
  });
  const take = async (file: Blob) => {
    setCard(undefined);
    setSaid(null);
    const small = await shrink(file);
    const next = { id: crypto.randomUUID(), file: small, url: small.type.startsWith("image/") ? URL.createObjectURL(small) : null };
    setPaper(next);
    read(next);
  };
  const picked = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = ""; // so the same photo can be picked again
    if (file) void take(file);
  };
  const closed = (done: Spoken | null, _person?: string | null, spoken = true) => {
    setCard(undefined);
    setSaid(done);
    if (!done) return go("/");
    if (spoken) void sayAloud(done, me.language);
  };
  const bar = useAnswer(card, { onChange: setCard, onClosed: (done, spoken) => closed(done, null, spoken) });

  return (
    <Page title={say("bill")} back={() => go("/")}>
      {paper && (paper.url
        ? <img className="paper" src={paper.url} alt={say("bill")} />
        : <p className="note">{say("bill_pdf")}</p>)}
      {reading.busy && <p className="note" role="status">{say("bill_reading")}</p>}
      <Problem code={reading.error} />
      {reading.error && paper && <button className="button main wide" onClick={() => read(paper)}>{say("retry")}</button>}
      {said && <p className="note said" role="status">{said.text}</p>}
      {card && <ConfirmCard card={card} aloud missed={bar.missed} onChange={setCard} onClosed={closed} onStale={() => go("/")} />}
      <Problem code={bar.error} />
      {!card && !reading.busy && (
        <section>
          {!paper && <p>{say("bill_help")}</p>}
          <label className="button main wide pick"><Icon name="camera" />{say("bill_camera")}
            <input type="file" accept="image/*" capture="environment" onChange={picked} /></label>
          <label className="button wide pick"><Icon name="file" />{say("bill_file")}
            <input type="file" accept="image/jpeg,image/png,application/pdf" onChange={picked} /></label>
          {me.is_demo && (
            <button className="button wide" onClick={() => void fetch("/samples/bill.jpg").then((r) => r.blob()).then(take)}>{say("bill_sample")}</button>
          )}
          <p className="small">{say("bill_privacy")}</p>
        </section>
      )}
      {card && <TalkBar busy={bar.busy} hint="reply_here" onWords={bar.onWords} onAudio={bar.onAudio} />}
    </Page>
  );
}
