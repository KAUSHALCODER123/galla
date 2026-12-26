import { useEffect, useState, type FormEvent } from "react";
import { useLocation } from "wouter";
import { api, type Card, type Person, type PersonPage } from "../api";
import { useApp } from "../app";
import { ConfirmCard } from "../confirm-card";
import { Icon } from "../icons";
import { shareParchi, slip } from "../parchi";
import { hush, playBack } from "../voice";
import { Balance, Loaded, Page, Problem, useAction, useLoad } from "../ui";

export function PersonScreen({ id }: { id: string }) {
  const { say, me } = useApp();
  const page = useLoad(() => api.person(id));
  const { busy, error, run } = useAction();
  const [, go] = useLocation();
  const dueDone = (due: string) => void run(async () => { await api.dueDone(due); await page.reload(); });
  return (
    <Page title={page.data?.person.name ?? say("khata")} back={() => history.state?.fromKhata ? history.back() : go("/khata", { replace: true })}>
      <Problem code={error} />
      <Loaded from={page}>{({ person, dues, entries }) => (
        <>
          <p className="big"><Balance paise={person.balance} /></p>
          {slip(person.balance, entries) && (
            <button className="button main wide" disabled={busy} onClick={() => void run(() => shareParchi(me.shop, person, entries, say))}>
              <Icon name="share" />{say("parchi")}
            </button>
          )}
          {dues.length > 0 && (
            <section>
              <h2>{say("dues")}</h2>
              <Dues dues={dues.slice(0, FIRST_DUES)} busy={busy} onDone={dueDone} />
              {dues.length > FIRST_DUES && (
                <details><summary>{say("more_dues")} ({dues.length - FIRST_DUES})</summary><Dues dues={dues.slice(FIRST_DUES)} busy={busy} onDone={dueDone} /></details>
              )}
            </section>
          )}
          <section>
            <h2>{say("history")}</h2>
            {entries.length === 0 && <p>{say("no_history")}</p>}
            <ul className="list">
              {entries.map((entry) => (
                <EntryRow key={entry.id} entry={entry} name={person.name} busy={busy} onFixed={page.reload}
                  onDeleteVoice={() => void run(async () => { await api.deleteVoice(entry.id); await page.reload(); })}
                  onUndo={() => void run(async () => { await api.undo(entry.id); await page.reload(); })} />
              ))}
            </ul>
          </section>
          <About person={person} onSaved={page.reload} />
        </>
      )}</Loaded>
    </Page>
  );
}

const FIRST_DUES = 4; // a loan can have sixty

function Dues({ dues, busy, onDone }: { dues: PersonPage["dues"]; busy: boolean; onDone: (id: string) => void }) {
  const { say, money } = useApp();
  return (
    <ul className="list">
      {dues.map((due) => (
        <li key={due.id}>
          <span><b>{due.day ?? say("no_day")}</b><small>{say(due.to_pay ? "you_owe" : "they_owe")}</small></span>
          <span className="end">
            <b>{money(due.amount)}</b>
            <button className="chip" disabled={busy} onClick={() => onDone(due.id)}>{say("due_done")}</button>
          </span>
        </li>
      ))}
    </ul>
  );
}

type RowProps = { entry: PersonPage["entries"][number]; name: string; busy: boolean; onFixed: () => Promise<void>; onUndo: () => void; onDeleteVoice: () => void };

function EntryRow({ entry, name, busy, onFixed, onUndo, onDeleteVoice }: RowProps) {
  const { say, money } = useApp();
  const [open, setOpen] = useState<"fix" | "undo" | null>(null);
  const closed = entry.undone || entry.is_undo;
  return (
    <li className={entry.undone ? "undone" : ""}>
      <span><b>{entry.title}</b><small>{entry.day}{entry.undone && `, ${say("undone")}`}{entry.is_undo && `, ${say("is_undo")}`}</small>{entry.was && <small>{entry.was}</small>}</span>
      <span className="end">
        <b>{money(entry.amount)}</b>
        {!closed && !open && <button className="chip" onClick={() => setOpen("fix")}>{say("fix")}</button>}
      </span>
      {entry.voice && <OwnVoice id={entry.id} busy={busy} onDelete={onDeleteVoice} />}
      {open === "fix" && !closed && <FixEntry entry={entry} name={name} onFixed={onFixed} onUndo={() => setOpen("undo")} onClose={() => setOpen(null)} />}
      {open === "undo" && !closed && (
        <div className="sure">
          <p>{say("undo_sure")}</p>
          <button className="button" disabled={busy} onClick={onUndo}>{say("undo_yes")}</button>
          <button className="plain" onClick={() => setOpen(null)}>{say("cancel")}</button>
        </div>
      )}
    </li>
  );
}

type FixProps = Pick<RowProps, "entry" | "name" | "onFixed" | "onUndo"> & { onClose: () => void };

/** The right amount and name first, then the same card as everywhere else. Its yes writes both entries. */
function FixEntry({ entry, name, onFixed, onUndo, onClose }: FixProps) {
  const { say } = useApp();
  const { busy, error, run } = useAction();
  const [rupees, setRupees] = useState(String(entry.amount / 100));
  const [who, setWho] = useState(name);
  const [card, setCard] = useState<Card>();
  const [clientId, setClientId] = useState(() => crypto.randomUUID());
  const look = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      setCard(await api.fixEntry(entry.id, clientId, Math.round(Number(rupees) * 100), who.trim() || null));
      setClientId(crypto.randomUUID());
    });
  };
  const done = () => { onClose(); void onFixed(); };
  if (card) return <div className="sure"><ConfirmCard card={card} aloud={false} missed={false} onChange={setCard} onClosed={done} onStale={done} /></div>;
  return (
    <form className="sure fields" onSubmit={look}>
      <label>{say("fix_amount")}<input inputMode="decimal" required value={rupees} onChange={(e) => setRupees(e.target.value.replace(/[^\d.]/g, "").slice(0, 10))} /></label>
      <label>{say("fix_name")}<input required maxLength={60} value={who} onChange={(e) => setWho(e.target.value)} /></label>
      <Problem code={error} />
      <button className="button main" disabled={busy || !(Number(rupees) > 0)}>{say("fix_see")}</button>
      <button type="button" className="button" onClick={onUndo}>{say("undo")}</button>
      <button type="button" className="plain" onClick={onClose}>{say("cancel")}</button>
    </form>
  );
}

/** What the shopkeeper really said, for settling "I never said that". */
function OwnVoice({ id, busy, onDelete }: { id: string; busy: boolean; onDelete: () => void }) {
  const { say } = useApp();
  const { error, run } = useAction();
  const [playing, setPlaying] = useState(false);
  const [heard, setHeard] = useState(false);
  useEffect(() => hush, []);
  const play = () => {
    if (playing) return hush();
    void run(async () => {
      const audio = await api.voiceOf(id);
      setPlaying(true);
      setHeard(true);
      await playBack(audio).finally(() => setPlaying(false));
    });
  };
  return (
    <div className="own-voice">
      <button className="chip" onClick={play} aria-pressed={playing}><Icon name={playing ? "stop" : "sound"} />{say("own_voice")}</button>
      {heard && <button className="plain danger" disabled={busy} onClick={onDelete}>{say("own_voice_delete")}</button>}
      <Problem code={error} />
    </div>
  );
}

function About({ person, onSaved }: { person: Person; onSaved: () => Promise<void> }) {
  const { say } = useApp();
  const { busy, error, run } = useAction();
  const [detail, setDetail] = useState(person.detail ?? "");
  const [quiet, setQuiet] = useState(person.dont_remind);
  const [until, setUntil] = useState(person.dont_remind ? person.dont_remind_until ?? "" : "");
  const [saved, setSaved] = useState(false);
  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await api.changePerson(person.id, { detail, dont_remind: quiet, dont_remind_until: (quiet && until) || null });
      await onSaved();
      setSaved(true);
    });
  };
  return (
    <form className="fields" onSubmit={save} onChange={() => setSaved(false)}>
      <label>{say("detail")}<input value={detail} onChange={(e) => setDetail(e.target.value)} maxLength={60} /></label>
      <label className="tick"><input type="checkbox" checked={quiet} onChange={(e) => setQuiet(e.target.checked)} />{say("dont_remind")}</label>
      {quiet && <label>{say("dont_remind_until")}<input type="date" value={until} onChange={(e) => setUntil(e.target.value)} /></label>}
      <Problem code={error} />
      <button className="button" disabled={busy}>{say(saved ? "saved" : "save")}</button>
    </form>
  );
}
