// A photo or PDF of a bill or loan paper, or a pasted message, read by Sarvam and turned into cards.
import { useEffect, useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useLocation } from "wouter";
import { useAnswer } from "../answer";
import { api, type Card, type Spoken } from "../api";
import { useApp } from "../app";
import { ConfirmCard } from "../confirm-card";
import { Icon } from "../icons";
import { inbox } from "../inbox";
import { shrink } from "../photo";
import { takeShared } from "../shared";
import { TalkBar } from "../talk";
import { Page, Problem, useAction, useLoad } from "../ui";
import { sayAloud } from "../voice";

type Paper = { id: string; url: string | null } & ({ file: Blob } | { text: string });

async function sample(path: string): Promise<Blob> {
  const response = await fetch(path);
  if (!response.ok) throw new Error("Missing sample");
  return response.blob();
}

export function BillScreen() {
  const { say, me } = useApp();
  const [, go] = useLocation();
  const reading = useAction();
  const [paper, setPaper] = useState<Paper>();
  const [card, setCard] = useState<Card>();
  const [waiting, setWaiting] = useState<Card[]>([]); // a statement makes one card for each payment
  const [said, setSaid] = useState<Spoken | null>(null);
  const [written, setWritten] = useState<string>(); // the bill just saved, whose photo can be kept
  const [foreign, setForeign] = useState<string>(); // the pasted message, when it is in another language
  const [keptNow, setKeptNow] = useState(0);
  const [keptPhoto, setKeptPhoto] = useState(false);

  useEffect(() => () => { if (paper?.url) URL.revokeObjectURL(paper.url); }, [paper]);

  useEffect(() => { if (card) document.querySelector(".card")?.scrollIntoView({ block: "end" }); }, [card]);

  const read = async (from: Paper) => {
    const { cards, reply, other_language } = "text" in from ? await api.message(from.text, from.id) : await api.bill(from.file, from.id);
    setForeign("text" in from && other_language ? from.text : undefined);
    setCard(cards[0]);
    setWaiting(cards.slice(1));
    setSaid(reply);
    const first = reply ?? cards[0]?.say;
    if (first) void sayAloud(first, me.language);
  };
  const take = (source: Blob | string) => void reading.run(async () => {
    setPaper(undefined);
    setKeptPhoto(false);
    setCard(undefined);
    setWaiting([]);
    setWritten(undefined);
    setSaid(null);
    setForeign(undefined);
    const file = typeof source === "string" ? await sample(source) : source;
    const small = await shrink(file);
    const next = { id: crypto.randomUUID(), file: small, url: small.type.startsWith("image/") ? URL.createObjectURL(small) : null };
    setPaper(next);
    await read(next);
  });
  const paste = (text: string) => {
    if (!text.trim()) return;
    if (reading.error && paper && "text" in paper && paper.text === text.trim()) {
      return void reading.run(() => read(paper));
    }
    setKeptPhoto(false);
    setCard(undefined);
    setWaiting([]);
    setWritten(undefined);
    setSaid(null);
    setForeign(undefined);
    const next = { id: crypto.randomUUID(), text: text.trim(), url: null };
    setPaper(next);
    void reading.run(() => read(next));
  };
  const send = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    paste(String(new FormData(event.currentTarget).get("message") ?? ""));
  };
  // Something shared to Galla from another app.
  useEffect(() => void takeShared().then((got) => (typeof got === "string" ? paste(got) : got && take(got))), []); // eslint-disable-line react-hooks/exhaustive-deps
  const picked = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = ""; // so the same photo can be picked again
    if (file) void take(file);
  };
  const closed = (done: Spoken | null, _person?: string | null, spoken = true) => {
    if (done && paper && "file" in paper) setWritten(card?.id);
    setCard(waiting[0]);
    setWaiting(waiting.slice(1));
    setSaid(done);
    if (!done && !waiting.length && !written) return go("/");
    if (done && spoken) void sayAloud(done, me.language);
  };
  const bar = useAnswer(card, { onChange: setCard, onClosed: (done, spoken) => closed(done, null, spoken) });

  return (
    <Page title={say("bill")} back={() => go("/")}>
      {paper && (paper.url
        ? <img className="paper" src={paper.url} alt={say("bill")} />
        : <p className="note heard-text">{"text" in paper ? paper.text : say("bill_pdf")}</p>)}
      {foreign && <InMyLanguage key={foreign} text={foreign} />}
      {reading.busy && !written && <p className="note" role="status">{say("bill_reading")}</p>}
      <Problem code={reading.error} />
      {reading.error && paper && !written && ("file" in paper || reading.error === "bill_down") && (
        <section>
          {reading.error === "bill_down" && (
            <Link className="button wide" href="/">{me.voice_ok && <Icon name="mic" />}<span>{me.voice_ok && say("talk")} {say("type_here")}</span></Link>
          )}
          {"file" in paper && <button className="button main wide" onClick={() => void reading.run(() => read(paper))}>{say("retry")}</button>}
        </section>
      )}
      {said && <p className="note said" role="status">{said.text}</p>}
      {written && !card && paper && "file" in paper && (
        <button className="button wide" disabled={reading.busy} onClick={() => void reading.run(async () => {
          await api.keepBill(written, paper.file);
          setWritten(undefined);
          setKeptNow((n) => n + 1);
          setKeptPhoto(true);
        })}><Icon name="file" />{say("bill_keep")}</button>
      )}
      {keptPhoto && <p className="note said" role="status">{say("saved")}</p>}
      {waiting.length > 0 && <p className="small">{say("cards_left")}: {waiting.length + 1}</p>}
      {card && <ConfirmCard key={card.id} card={card} aloud pending={bar.busy} missed={bar.missed} onChange={setCard} onClosed={closed} onStale={() => go("/")} />}
      <Problem code={bar.error} />
      {!card && !reading.busy && (
        <section>
          {!paper && <p>{say("bill_help")}</p>}
          <label className="button main wide pick"><Icon name="camera" />{say("bill_camera")}
            <input type="file" accept="image/*" capture="environment" onChange={picked} /></label>
          <label className="button wide pick"><Icon name="file" />{say("bill_file")}
            <input type="file" accept="image/jpeg,image/png,application/pdf" onChange={picked} /></label>
          <form className="fields" onSubmit={send}>
            <label>{say("message")}<textarea defaultValue={reading.error && paper && "text" in paper ? paper.text : ""} name="message" rows={3} maxLength={20000} required /></label>
            <button className="button">{say("message_go")}</button>
          </form>
          {me.is_demo && (
            <details open={!paper}>
              <summary>{say("inbox")}</summary>
              <ul className="list inbox">
                {inbox().map((item) => (
                  <li key={item.from + item.about}>
                    <span><b>{item.from}</b><small>{item.about}</small></span>
                    <button className="chip" onClick={() => ("text" in item ? paste(item.text) : take(item.file))}>{say("message_go")}</button>
                  </li>
                ))}
              </ul>
            </details>
          )}
          <KeptBills key={keptNow} />
          <p className="small">{say("bill_privacy")}</p>
          <p className="small">{say("message_privacy")}</p>
        </section>
      )}
      {card && <TalkBar key={`reply-${card.id}`} busy={bar.busy} hint="reply_here" onWords={bar.onWords} onAudio={bar.onAudio} />}
    </Page>
  );
}

/** The message in the shop's language, only to be read. The cards come from the message itself. */
function InMyLanguage({ text }: { text: string }) {
  const { say } = useApp();
  const { busy, error, run } = useAction();
  const [mine, setMine] = useState<string | null>();
  if (mine) return <div className="note heard-text"><p>{mine}</p><p className="small">{say("translate_note")}</p></div>;
  if (mine === null) return <p className="note" role="status">{say("translate_unsure")}</p>;
  return (
    <>
      <button className="button wide" disabled={busy} onClick={() => void run(async () => setMine((await api.inMyLanguage(text)).text))}>
        {say(busy ? "translate_busy" : "translate")}</button>
      <Problem code={error} />
    </>
  );
}

/** Bills the shopkeeper chose to keep. Each one can be seen again or deleted. */
function KeptBills() {
  const { say } = useApp();
  const kept = useLoad(api.keptBills);
  const { busy, error, run } = useAction();
  const [seen, setSeen] = useState<{ id: string; url: string; pdf: boolean }>();
  useEffect(() => () => { if (seen) URL.revokeObjectURL(seen.url); }, [seen]);
  if (!kept.data?.length) return null;
  const look = (id: string) => void run(async () => {
    const file = await api.keptBill(id);
    setSeen({ id, url: URL.createObjectURL(file), pdf: file.type === "application/pdf" });
  });
  return (
    <details>
      <summary>{say("bill_kept")} ({kept.data.length})</summary>
      <Problem code={error} />
      <ul className="list">
        {kept.data.map((bill) => (
          <li key={bill.id}>
            <span><b>{bill.words}</b><small>{bill.day}</small></span>
            <span className="end pair">
              <button className="chip" disabled={busy} onClick={() => look(bill.id)}>{say("bill_see")}</button>
              <button className="chip" disabled={busy} onClick={() => void run(async () => { await api.forgetBill(bill.id); setSeen(undefined); await kept.reload(); })}>{say("remove")}</button>
            </span>
            {seen && seen.id === bill.id && (seen.pdf
              ? <a className="button wide" href={seen.url} target="_blank" rel="noreferrer"><Icon name="file" />{say("bill_open_pdf")}</a>
              : <img className="paper" src={seen.url} alt={bill.words} />)}
          </li>
        ))}
      </ul>
    </details>
  );
}
