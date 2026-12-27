import { useCallback, useState } from "react";
import { useLocation } from "wouter";
import { api, type Me, type TrialAction, type TrialFeedback } from "../api";
import { AppContext, ShopScreens } from "../app";
import { useAction } from "../ui";
import { rupees, speak } from "../words";

const tasks = {
  1: "Ramesh ne 500 ka saman udhaar liya. Isme likho.",
  2: "Kal kitna paisa kam padega?",
  3: "Sunita ne 300 wapas diye. Ye bhi likho.",
} as const;

// Store only a screen label, never a URL, party id, or the text on a card.
function screen(path: string): TrialAction["screen"] {
  if (document.querySelector(".card .ask")) return "question";
  if (document.querySelector(".card")) return "card";
  if (document.querySelector(".plan [aria-expanded=true]")) return "plan";
  if (path.startsWith("/khata/")) return "person";
  switch (path) {
    case "/khata": return "khata";
    case "/money": return "money";
    case "/stock": return "stock";
    case "/call": return "call";
    case "/daily": return "daily";
    case "/day": return "day";
    case "/bill": return "bill";
    default: return "home";
  }
}

export default function Trial() {
  const [, go] = useLocation();
  const [session, setSession] = useState<{ test: boolean; me: Me }>();
  const [hidden, setHidden] = useState(false);
  const [task, setTask] = useState<TrialAction["task"] | "feedback" | "thanks" | "declined">(1);
  const { run, busy, error } = useAction();
  const test = navigator.webdriver || new URLSearchParams(location.search).get("test") === "1";
  const refresh = useCallback(async () => {
    const me = await api.me();
    setSession((previous) => previous && { ...previous, me });
  }, []);

  if (task === "declined") return <main className="page"><h1>Theek hai, kuch save nahi hua.</h1></main>;
  if (task === "thanks") return <main className="page"><h1>Shukriya!</h1><p>Jawab mil gaye. Ab aap ye page band kar sakte hain.</p></main>;
  if (!session) return (
    <main className="page trial-intro">
      <section>
        <b className="lena">Galla {test && "· test"}</b>
        <h1>Ek demo dukaan, teen kaam</h1>
        <p>Sirf diye hue naam aur rakam use karein. Apna naam, number ya asli khata mat daalein.</p>
      </section>
      <section className="note">
        <h2>Kya save hoga?</h2>
        <p>Demo ki baatein text mein, entries, aapke jawab aur har kaam ka nateeja, waqt aur kahan atke.</p>
        <p>Sarvam aapki baat aur bill samjhega. Video record nahi hoga.</p>
        <p>Nateeje aur jawab Sarvam hackathon aur public README mein dikha sakte hain. Theek hai na?</p>
      </section>
      <section>
        {error && <p role="alert">Dukaan nahi khuli. Thodi der baad phir koshish karein.</p>}
        <button className="button main" disabled={busy} onClick={() => void run(async () => {
          const started = await api.startTrial(test);
          go("/", { replace: true });
          setSession(started);
        })}>Haan, theek hai</button>
        <button className="plain" disabled={busy} onClick={() => setTask("declined")}>Nahi, rehne do</button>
      </section>
    </main>
  );
  if (task === "feedback") return <Feedback finish={() => setTask("thanks")} />;
  return (
    <AppContext value={{
      me: session.me, say: speak("hi-Latn"), hidden, setHidden, refresh, trial: true,
      money: (paise) => hidden ? "₹ •••" : rupees(paise),
    }}>
      <Task key={task} task={task} test={session.test} next={() => {
        go("/", { replace: true });
        window.scrollTo(0, 0);
        setTask(task === 1 ? 2 : task === 2 ? 3 : "feedback");
      }} />
      <ShopScreens />
    </AppContext>
  );
}

function Task({ task, test, next }: { task: TrialAction["task"]; test: boolean; next: () => void }) {
  const [path] = useLocation();
  const [answer, setAnswer] = useState("");
  const [stuck, setStuck] = useState(false);
  const [retry, setRetry] = useState(false);
  const { busy, error, run } = useAction();
  const send = (action: TrialAction["action"]) => void run(async () => {
    const result = await api.task({ task, action, screen: screen(path), rupees: task === 2 && answer ? Number(answer) : null });
    if (result.done !== null) return next();
    setStuck(action === "stuck");
    setRetry(action === "check");
  });
  return (
    <aside className="trial-task" aria-label="Kaam">
      <p aria-live="polite"><b>{test && "test · "}{task}/3</b> {tasks[task]}</p>
      <form onSubmit={(event) => { event.preventDefault(); send("check"); }}>
        {task === 2 && <input aria-label="Kitne rupaye?" inputMode="numeric" placeholder="₹" required
          autoComplete="off" value={answer} onChange={(e) => setAnswer(e.target.value.replace(/[^0-9]/g, "").slice(0, 8))} />}
        <button className="chip" disabled={busy}>{task === 2 ? "Jawab dein" : "Ho gaya"}</button>
        <button className="plain" type="button" disabled={busy} onClick={() => send("stuck")}>Main atak gaya</button>
      </form>
      {error && <p role="alert">Save nahi hua. Phir koshish karein.</p>}
      {retry && <p role="status">Abhi nahi hua. Phir se koshish karein.</p>}
      {stuck && <div className="pair">
        <button className="chip" disabled={busy} onClick={() => setStuck(false)}>Phir try karun</button>
        <button className="chip" disabled={busy} onClick={() => send("skip")}>Ye chhod doon</button>
      </div>}
    </aside>
  );
}

function Feedback({ finish }: { finish: () => void }) {
  const [role, setRole] = useState<TrialFeedback["role"]>(null);
  const [daily, setDaily] = useState<TrialFeedback["daily"]>(null);
  const [feedback, setFeedback] = useState("");
  const { run, busy, error } = useAction();
  return (
    <main className="page trial-intro">
      <h1>Galla kaisa laga?</h1>
      <form className="fields" onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await api.feedback({ role, daily, feedback: feedback.trim() || null });
          finish();
        });
      }}>
        <section>
          <h2>Aap kaun ho?</h2>
          <div className="choice">{(["dukaandaar", "dost", "ghar se"] as const).map((value) =>
            <button key={value} type="button" aria-pressed={role === value} onClick={() => setRole(role === value ? null : value)}>{value}</button>)}</div>
        </section>
        <label>Kahan atke, ya kya ajeeb laga?
          <textarea rows={3} maxLength={600} autoComplete="off" value={feedback} onChange={(e) => setFeedback(e.target.value)} />
          <small>Naam ya phone number mat likhein.</small>
        </label>
        <section>
          <h2>Kya aap ise roz use karoge?</h2>
          <div className="choice">{(["haan", "nahi", "pata nahi"] as const).map((value) =>
            <button key={value} type="button" aria-pressed={daily === value} onClick={() => setDaily(daily === value ? null : value)}>{value}</button>)}</div>
        </section>
        <p className="small">Jo nahi batana chahte, khaali chhod sakte hain.</p>
        {error && <p role="alert">Jawab nahi gaye. Phir koshish karein.</p>}
        <button className="button main" disabled={busy}>Jawab bhejein</button>
      </form>
    </main>
  );
}
