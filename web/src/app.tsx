import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { Link, Route, Switch, useLocation } from "wouter";
import { api, ApiError, type Lang, type Me } from "./api";
import { Icon } from "./icons";
import { Call } from "./screens/call";
import { HomeScreen } from "./screens/home";
import { Khata } from "./screens/khata";
import { PersonScreen } from "./screens/person";
import { SettingsScreen } from "./screens/settings";
import { Start } from "./screens/start";
import { Stock } from "./screens/stock";
import { Failed, Loading } from "./ui";
import { problem, rupees, speak, type Say } from "./words";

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
    document.documentElement.lang = lang;
    localStorage.setItem("lang", lang);
  }, [lang]);

  if (failed && !me) return <main className="page"><Failed text={problem(say, failed)} again={say("retry")} onAgain={() => void refresh()} /></main>;
  if (me === undefined) return <main className="page"><Loading /></main>;
  if (me === null) return <Start lang={lang} setLang={setLang} onEnter={enter} />;

  const setHidden = (next: boolean) => {
    localStorage.setItem("hidden", next ? "yes" : "no");
    setHiddenState(next);
  };
  const app: App = { me, say, hidden, setHidden, refresh, money: (paise) => (hidden ? "₹ •••" : rupees(paise)) };
  return (
    <AppContext value={app}>
      <Switch>
        <Route path="/call"><Call /></Route>
        <Route>
          <Switch>
            <Route path="/khata"><Khata /></Route>
            <Route path="/khata/:id">{({ id }) => <PersonScreen key={id} id={id} />}</Route>
            <Route path="/stock"><Stock /></Route>
            <Route path="/settings"><SettingsScreen /></Route>
            <Route><HomeScreen /></Route>
          </Switch>
          <Tabs />
        </Route>
      </Switch>
    </AppContext>
  );
}

function Tabs() {
  const { say } = useApp();
  const [path] = useLocation();
  const tabs = [["/", "today"], ["/khata", "khata"], ["/stock", "stock"], ["/settings", "settings"]] as const;
  return (
    <nav className="tabs">
      {tabs.map(([to, word]) => {
        const here = to === "/" ? path === "/" : path.startsWith(to);
        return <Link key={to} href={to} aria-current={here ? "page" : undefined}><Icon name={word} />{say(word)}</Link>;
      })}
    </nav>
  );
}
