import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link } from "wouter";
import { api, type Card, type Heard, type Plan, type Spoken, type Task } from "../api";
import { useApp } from "../app";
import { ConfirmCard } from "../confirm-card";
import { Icon } from "../icons";
import { canWait, deliver, keep, newNote, sendWaiting, waiting, type Note } from "../outbox";
import { TalkBar } from "../talk";
import { Loaded, Page, Problem, useAction, useLoad } from "../ui";
import { sayAloud } from "../voice";

export function HomeScreen() {
  const { say, me, hidden, setHidden } = useApp();
  const home = useLoad(api.home);
  const talk = useAction();
  const [reply, setReply] = useState<Spoken | null>(null);
  const [queue, setQueue] = useState<Note[]>([]);
  const [changed, setChanged] = useState<Record<string, Card>>({});
  const [aloud, setAloud] = useState(false);
  const { reload } = home;

  const flush = useCallback(async () => {
    if (await sendWaiting()) await reload();
    setQueue(await waiting());
  }, [reload]);
  useEffect(() => {
    const quietly = () => void flush().catch(() => {});
    quietly();
    window.addEventListener("online", quietly);
    const timer = setInterval(quietly, 30_000);
    return () => {
      window.removeEventListener("online", quietly);
      clearInterval(timer);
    };
  }, [flush]);

  const hear = (what: Pick<Note, "words" | "audio">) => void talk.run(() => hearNow(what));
  const hearNow = async (what: Pick<Note, "words" | "audio">) => {
    const note = newNote(what);
    setReply(null);
    let heard: Heard;
    try {
      heard = await deliver(note);
    } catch (error) {
      if (!canWait(error)) throw error;
      await keep(note);
      setQueue(await waiting());
      throw error;
    }
    setAloud(!!what.audio);
    setReply(heard.reply);
    const first = heard.reply ?? heard.cards[0]?.say;
    if (what.audio && first) void sayAloud(first, me.language);
    await reload();
    window.scrollTo({ top: 0 });
  };

  // With a card open, the mic answers that card. Words that don't fit it are a new note.
  const answer = (words: string, card: Card, spoken: boolean) => void talk.run(async () => {
    setAloud(spoken);
    const { card: next, understood, done } = await api.answer(card, words);
    if (!next) return closed(done, spoken);
    if (!understood && !card.question) return hearNow({ words });
    setChanged((all) => ({ ...all, [next.id]: next }));
    if (spoken) void sayAloud(next.say, me.language);
  });
  const first = home.data?.open_cards[0];
  const target = first && (changed[first.id]?.version ?? 0) > first.version ? changed[first.id] : first;
  const listen = (audio: Blob) => {
    if (!target) return hear({ audio });
    void talk.run(async () => {
      const { words } = await api.transcript(audio);
      setTimeout(() => answer(words, target, true));
    });
  };

  const closed = (said: Spoken | null, spoken = aloud) => {
    setReply(said);
    if (said && spoken) void sayAloud(said, me.language);
    void reload();
  };

  return (
    <Page title={me.shop} aside={
      <button className="square" onClick={() => setHidden(!hidden)} aria-label={say(hidden ? "unhide" : "hide")}>
        <Icon name={hidden ? "eye_off" : "eye"} />
      </button>
    }>
      <Problem code={talk.error} />
      {queue.map((note) => (
        <p className="note warn" key={note.id}>{say("waiting")}: {note.words ?? say("waiting_voice")}</p>
      ))}
      {reply && <p className="note said" role="status">{reply.text}</p>}
      <Loaded from={home}>{(data) => (
        <>
          {data.open_cards.map((fresh) => {
            const mine = changed[fresh.id];
            const card = mine && mine.version > fresh.version ? mine : fresh;
            return (
              <ConfirmCard key={fresh.id} card={card} aloud={aloud} onClosed={closed} onStale={() => void reload()}
                onChange={(next) => setChanged((all) => ({ ...all, [next.id]: next }))} />
            );
          })}
          <PlanView plan={data.plan} onCount={(n) => hear({ words: `Galle mein ${n} rupaye cash hai` })} busy={talk.busy} />
          <Tasks tasks={data.plan.tasks} onDone={reload} />
          <Link href="/call" className="button wide">{say("start_call")}</Link>
        </>
      )}</Loaded>
      <p className="small">{say("example")}</p>
      <TalkBar busy={talk.busy} hint={target ? "reply_here" : "type_here"} onWords={(words) => (target ? answer(words, target, false) : hear({ words }))} onAudio={listen} />
    </Page>
  );
}

function PlanView({ plan, onCount, busy }: { plan: Plan; onCount: (rupees: number) => void; busy: boolean }) {
  const { say, money, me } = useApp();
  const [cash, setCash] = useState("");
  const count = (event: FormEvent) => {
    event.preventDefault();
    if (cash) onCount(Number(cash));
    setCash("");
  };
  return (
    <section className={`plan ${plan.gap ? "short" : ""}`}>
      {plan.gap === null ? (
        <form onSubmit={count}>
          <label htmlFor="cash"><h2>{say("count_title")}</h2></label>
          <div className="row">
            <input id="cash" inputMode="numeric" autoComplete="off" value={cash} placeholder="₹"
              onChange={(e) => setCash(e.target.value.replace(/\D/g, "").slice(0, 7))} />
            <button className="button main" disabled={busy || !cash}>{say("count_go")}</button>
          </div>
        </form>
      ) : (
        <>
          <h2>{say(plan.gap ? "short" : "enough")}
            <button className="square" onClick={() => void sayAloud(plan.say, me.language)} aria-label={say("hear")}><Icon name="sound" /></button>
          </h2>
          {plan.gap > 0 && <p className="gap">{money(plan.gap)}</p>}
        </>
      )}
      <dl>
        <div><dt>{say("need")}</dt><dd>{money(plan.to_pay)}</dd></div>
        {plan.keep_aside > 0 && <div><dt>{say("set_aside")}</dt><dd>{money(plan.keep_aside)}</dd></div>}
        <div><dt>{say("have")}</dt><dd>{plan.in_hand === null ? say("not_counted") : money(plan.in_hand)}</dd></div>
        {plan.will_get > 0 && <div><dt>{say("will_get")}</dt><dd>{money(plan.will_get)}</dd></div>}
      </dl>
      {plan.in_hand !== null && !plan.bank_known && <p className="small">{say("no_bank")}</p>}
    </section>
  );
}

function Tasks({ tasks, onDone }: { tasks: Task[]; onDone: () => Promise<void> }) {
  const { say, money, me } = useApp();
  const { busy, error, run } = useAction();
  // Hindi puts the verb after the name, English before it.
  const line = (name: string, verb: string) => (me.language === "en" ? `${verb[0]?.toUpperCase()}${verb.slice(1)} ${name}` : `${name} ${verb}`);
  return (
    <section>
      <h2>{say("do_now")}</h2>
      <Problem code={error} />
      {tasks.length === 0 && <p>{say("no_tasks")}</p>}
      <ul className="list">
        {tasks.map((task) => (
          <li key={task.kind + task.id}>
            <Link href={task.kind === "order" ? "/stock" : `/khata/${task.id}`}>
              <b>{task.kind === "order" ? `${task.name} ${say("order_it")}`
                : task.kind === "ask" && me.language === "en" ? `Ask ${task.name}` : line(task.name, say(task.kind === "ask" ? "ask_from" : "pay_to"))}</b>
              <small>{task.why}</small>
            </Link>
            <span className="end">
              {task.amount !== null && <b className={task.kind === "ask" ? "lena" : "dena"}>{money(task.amount)}</b>}
              {task.kind === "ask" && (
                <button className="chip" disabled={busy} onClick={() => void run(async () => { await api.asked(task.id); await onDone(); })}>{say("asked")}</button>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
