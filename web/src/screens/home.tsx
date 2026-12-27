import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "wouter";
import { useAnswer } from "../answer";
import { api, ApiError, type Card, type Heard, type Plan, type Spoken, type Task } from "../api";
import { useApp } from "../app";
import { ConfirmCard } from "../confirm-card";
import { Icon } from "../icons";
import { canWait, deliver, keep, newNote, sendWaiting, waiting, type Note } from "../outbox";
import { TalkBar } from "../talk";
import { Loaded, Page, Problem, useAction, useLoad } from "../ui";
import { sayAloud } from "../voice";
import { reviewOrder } from "./cards";

const TILES = [["/bill", "camera", "bill"], ["/call", "chat", "talk_to_galla"], ["/khata", "khata", "khata"], ["/stock", "stock", "stock"], ["/money", "money", "money"], ["/day", "mic", "day"]] as const;

export function HomeScreen() {
  const { say, me, hidden, setHidden, trial } = useApp();
  const home = useLoad(api.home);
  const talk = useAction();
  // What the whole-day screen had to say on its way back here.
  const day = history.state as { said?: Spoken; first?: string[] } | null;
  const [reply, setReply] = useState<Spoken | null>(day?.said ?? null);
  const [firstIds, setFirstIds] = useState<string[]>(day?.first ?? []);
  const [savedFor, setSavedFor] = useState<string | null>(null);
  const [queue, setQueue] = useState<Note[]>([]);
  const [changed, setChanged] = useState<Card>();
  const [aloud, setAloud] = useState(false);
  const voiceReply = useRef(false);
  const { reload } = home;

  const flush = useCallback(async () => {
    if (await sendWaiting()) await reload();
    setQueue(await waiting());
  }, [reload]);
  useEffect(() => {
    if (trial) return;
    const quietly = () => void flush().catch(() => {});
    quietly();
    window.addEventListener("online", quietly);
    const timer = setInterval(quietly, 30_000);
    return () => {
      window.removeEventListener("online", quietly);
      clearInterval(timer);
    };
  }, [flush, trial]);

  const hear = (what: Pick<Note, "words" | "audio">) => void talk.run(() => hearNow(what));
  const hearNow = async (what: Pick<Note, "words" | "audio">, spoken = !!what.audio) => {
    const note = newNote(what);
    setReply(null);
    setSavedFor(null);
    let heard: Heard;
    try {
      heard = await deliver(note);
    } catch (error) {
      if (trial || !canWait(error)) throw error;
      await keep(note);
      setQueue(await waiting());
      if (error instanceof ApiError && error.code === "offline") return;
      throw error;
    }
    setAloud(spoken);
    if (heard.cards.length) {
      setFirstIds([...heard.cards, ...waitingCards].map((c) => c.id));
      home.change((old) => ({ ...old, open_cards: [...old.open_cards, ...heard.cards] }));
    }
    setReply(heard.reply);
    const first = heard.reply ?? heard.cards[0]?.say;
    if (spoken && first) void sayAloud(first, me.language);
    if (!heard.cards.length) window.scrollTo({ top: 0 });
    // A card changes nothing else on this screen until it gets a yes, so it needs no second trip.
    if (!heard.cards.length || !home.data || queue.length) await reload();
  };

  // One card at a time. The mic answers it, and words that don't fit it are a new note.
  const waitingCards = reviewOrder(home.data?.open_cards ?? [], firstIds);
  const current = waitingCards[0];
  const card = changed && changed.id === current?.id && changed.version > current.version ? changed : current;
  const closed = (said: Spoken | null, person: string | null = null, spoken = aloud) => {
    setReply(said);
    setSavedFor(person);
    home.change((old) => ({ ...old, open_cards: old.open_cards.filter((c) => c.id !== card?.id) }));
    if (said && spoken) void sayAloud(said, me.language);
    void reload();
  };
  const bar = useAnswer(card, {
    onChange: setChanged,
    onClosed: (said, spoken, person) => { setAloud(spoken); closed(said, person, spoken); },
    onOther: (words) => hearNow({ words }, voiceReply.current),
  });
  const busy = talk.busy || bar.busy;

  return (
    <Page title={me.shop} aside={
      <>
        <button className="square" onClick={() => setHidden(!hidden)} aria-label={say(hidden ? "unhide" : "hide")}>
          <Icon name={hidden ? "eye_off" : "eye"} />
        </button>
        {!trial && <Link className="square" href="/settings" aria-label={say("settings")}><Icon name="settings" /></Link>}
      </>
    }>
      <Problem code={talk.error ?? bar.error} />
      {queue.map((note) => (
        <p className="note warn" role="status" key={note.id}>{say("waiting")}: {note.words ?? say("waiting_voice")}</p>
      ))}
      {reply && <div className="note said" role="status">{reply.text}{savedFor && <Link className="button wide" href={`/khata/${savedFor}`}><Icon name="khata" />{say("parchi")}</Link>}</div>}
      <Loaded from={home}>{(data) => (
        <>
          {card && (
            <section>
              {waitingCards.length > 1 && <p className="small">{say("cards_left")}: {waitingCards.length}</p>}
              <ConfirmCard key={card.id} card={card} aloud={aloud} missed={bar.missed} onClosed={closed} pending={busy}
                onStale={() => void reload()} onChange={setChanged} />
            </section>
          )}
          {!card && <PlanView plan={data.plan} onCount={(n) => hear({ words: `Galle mein ${n} rupaye cash hai` })} busy={busy} onDone={reload} />}
          <nav className="tiles">
            {TILES.map(([to, icon, word]) => <Link key={to} href={to} className="tile"><Icon name={icon} />{say(word)}</Link>)}
          </nav>
        </>
      )}</Loaded>
      {!trial && !card && <p className="small">{say("example")}</p>}
      {card
        ? <TalkBar key={card.id} busy={busy} hint="reply_here"
            onWords={(words) => { voiceReply.current = false; bar.onWords(words); }}
            onAudio={(audio) => { voiceReply.current = true; bar.onAudio(audio); }} />
        : <TalkBar busy={busy} hint="type_here" onWords={(words) => hear({ words })} onAudio={(audio) => hear({ audio })} />}
    </Page>
  );
}

type PlanProps = { plan: Plan; onCount: (rupees: number) => void; busy: boolean; onDone: () => Promise<void> };

function PlanView({ plan, onCount, busy, onDone }: PlanProps) {
  const { say, money, me, hidden } = useApp();
  const [open, setOpen] = useState(false);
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
          {!hidden && <p>{plan.todo}</p>}
        </>
      )}
      <button className="plain" aria-expanded={open} onClick={() => setOpen(!open)}>{say(open ? "plan_close" : "plan_open")}</button>
      {open && <>
      <dl>
        <div><dt>{say("need")}</dt><dd>{money(plan.to_pay)}</dd><Shares of={plan.pays} /></div>
        {plan.keep_aside > 0 && <div><dt>{say("set_aside")}</dt><dd>{money(plan.keep_aside)}</dd></div>}
        <div><dt>{say("have")}</dt><dd>{plan.in_hand === null ? say("not_counted") : money(plan.in_hand)}</dd></div>
        {plan.will_get > 0 && <div><dt>{say("will_get")}</dt><dd>{money(plan.will_get)}</dd><Shares of={plan.gets} /></div>}
      </dl>
      {plan.usual !== null && <p className="small">{say("usual")}: {money(plan.usual)}</p>}
      {plan.in_hand !== null && !plan.bank_known && <p className="small">{say("no_bank")}</p>}
      <Tasks tasks={plan.tasks} onDone={onDone} />
      </>}
    </section>
  );
}

/** Who the total is made of. With one name the total already says how much. */
function Shares({ of }: { of: Plan["pays"] }) {
  const { money } = useApp();
  return <dd className="shares">{of.map((s, i) => <Link key={i} href={`/khata/${s.id}`}>{s.name}{of.length > 1 && ` ${money(s.amount)}`}</Link>)}</dd>;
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
