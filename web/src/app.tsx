import { createContext, lazy, Suspense, useCallback, useContext, useEffect, useState } from "react";
import { Route, Switch, useLocation } from "wouter";
import { api, ApiError, type Lang, type Me } from "./api";
import { BillScreen } from "./screens/bill";
import { Call } from "./screens/call";
import { DailyScreen } from "./screens/daily";
import { DayScreen } from "./screens/day";
import { HomeScreen } from "./screens/home";
import { HowToScreen } from "./screens/howto";
import { Khata } from "./screens/khata";
import { MoneyScreen } from "./screens/money";
import { PersonScreen } from "./screens/person";
import { SettingsScreen } from "./screens/settings";
import { SetupScreen } from "./screens/setup";
import { Start } from "./screens/start";
import { Stock } from "./screens/stock";
import { Ring } from "./ring";
import { Failed, Loading } from "./ui";
import { problem, rupees, speak, webCode, type Say } from "./words";

const ReportScreen = lazy(() => import("./screens/report"));

type App = {
  me: Me;
  say: Say;
  hidden: boolean;
  setHidden: (hidden: boolean) => void;
  money: (paise: number) => string;
  /** Loads the shop again, or shows the start screen after signing out. */
  refresh: () => Promise<void>;
};
const AppContext = createContext<App | null>(null);
export function useApp(): App {
  const app = useContext(AppContext);
  if (!app) throw new Error("useApp works only inside a signed-in screen");
  return app;
}

const read = (key: string) => localStorage.getItem(key);

export function Root() {
  const [me, setMe] = useState<Me | null>();
  const [failed, setFailed] = useState<string>();
  const [lang, setLang] = useState<Lang>((read("lang") as Lang | null) ?? "hi-Latn");
  const [hidden, setHiddenState] = useState(read("hidden") === "yes");
  const say = speak(lang);
  const [path, go] = useLocation();

  const enter = useCallback((next: Me) => {
    setMe(next);
    setLang(next.language);
  }, []);
  const refresh = useCallback(async () => {
    setFailed(undefined);
    try {
      enter(await api.me());
    } catch (error) {
      const code = error instanceof ApiError ? error.code : "error";
      if (code === "signed_out") setMe(null);
      else setFailed(code);
    }
  }, [enter]);

  useEffect(() => void refresh(), [refresh]);
  useEffect(() => {
    const out = () => setMe(null);
    window.addEventListener("signed-out", out);
    return () => window.removeEventListener("signed-out", out);
  }, []);
  useEffect(() => {
    document.documentElement.lang = webCode(lang);
    localStorage.setItem("lang", lang);
  }, [lang]);

  if (path === "/report") return <Suspense fallback={<main className="page"><Loading /></main>}><ReportScreen /></Suspense>;
  if (failed && !me) return <main className="page"><Failed text={problem(say, failed)} again={say("retry")} onAgain={() => void refresh()} /></main>;
  if (me === undefined) return <main className="page"><Loading /></main>;
  if (me === null) return <Start lang={lang} setLang={setLang} onEnter={(next, to) => { enter(next); go(to); }} />;

  const setHidden = (next: boolean) => {
    localStorage.setItem("hidden", next ? "yes" : "no");
    setHiddenState(next);
  };
  const app: App = { me, say, hidden, setHidden, refresh, money: (paise) => (hidden ? "₹ •••" : rupees(paise)) };
  return (
    <AppContext value={app}>
      <Switch>
        <Route path="/call"><Call /></Route>
        <Route path="/bill"><BillScreen /></Route>
        <Route path="/daily"><DailyScreen /></Route>
        <Route path="/day"><DayScreen /></Route>
        <Route path="/khata"><Khata /></Route>
        <Route path="/khata/:id">{({ id }) => <PersonScreen key={id} id={id} />}</Route>
        <Route path="/stock"><Stock /></Route>
        <Route path="/money"><MoneyScreen /></Route>
        <Route path="/howto"><HowToScreen /></Route>
        <Route path="/setup"><SetupScreen /></Route>
        <Route path="/settings"><SettingsScreen /></Route>
        <Route><HomeScreen /></Route>
      </Switch>
      <Ring me={me} say={say} refresh={refresh} />
    </AppContext>
  );
}
