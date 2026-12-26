// Small pieces every screen shares.
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ApiError } from "./api";
import { useApp } from "./app";
import { Icon } from "./icons";
import { problem } from "./words";

export const codeOf = (error: unknown): string => (error instanceof ApiError ? error.code : "error");

/** Loads data for a screen and keeps the last good copy on show while it loads again. */
export function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const loader = useRef(load);
  const latest = useRef(0);
  loader.current = load;
  const reload = useCallback(async () => {
    const mine = ++latest.current;
    setError(undefined);
    try {
      const next = await loader.current();
      if (mine === latest.current) setData(next);
    } catch (e) {
      if (mine === latest.current) setError(codeOf(e));
    }
  }, []);
  useEffect(() => void reload(), [reload]);
  // Shows what another call already brought. An earlier GET still on its way must not undo it.
  const change = (to: (old: T) => T) => {
    latest.current++;
    setError(undefined);
    setData((old) => old && to(old));
  };
  return { data, error, reload, change };
}

/** Runs one action at a time, so a double tap does nothing, and keeps its error for the screen. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const running = useRef(false);
  const run = useCallback(async (action: () => Promise<unknown>) => {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError(undefined);
    try {
      await action();
    } catch (e) {
      setError(codeOf(e));
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);
  return { busy, error, run };
}

export function Loading() {
  return <div className="loading" role="status" aria-label="..."><i /><i /><i /></div>;
}

export function Failed({ text, again, onAgain }: { text: string; again: string; onAgain: () => void }) {
  // Nobody should have to tap when the network comes back, and a kept note is only sent once the screen is open.
  useEffect(() => {
    window.addEventListener("online", onAgain);
    return () => window.removeEventListener("online", onAgain);
  });
  return <div className="note bad" role="alert"><p>{text}</p><button className="button" onClick={onAgain}>{again}</button></div>;
}

export function Problem({ code }: { code: string | undefined }) {
  const { say } = useApp();
  return code ? <p className="note bad" role="alert">{problem(say, code)}</p> : null;
}

export function Page({ title, aside, back, children }: { title: string; aside?: ReactNode; back?: () => void; children: ReactNode }) {
  const { say } = useApp();
  // A new screen starts at its top, not where the last one was left. The braces matter: Chrome returns a promise
  // from scrollTo, and React would call it as a clean-up and crash.
  useLayoutEffect(() => { window.scrollTo(0, 0); }, []);
  return (
    <main className="page">
      <header className="top">
        {back && <button className="square" onClick={back} aria-label={say("back")}><Icon name="back" /></button>}
        <h1>{title}</h1>
        {aside}
      </header>
      {children}
    </main>
  );
}

/** Shows what loaded, or the loading or failed state. */
export function Loaded<T>({ from, children }: { from: ReturnType<typeof useLoad<T>>; children: (data: T) => ReactNode }) {
  const { say } = useApp();
  return (
    <>
      {from.error && <Failed text={problem(say, from.error)} again={say("retry")} onAgain={() => void from.reload()} />}
      {from.data === undefined ? !from.error && <Loading /> : children(from.data)}
    </>
  );
}

/** Lena or dena, always with the word as well as the colour. */
export function Balance({ paise }: { paise: number }) {
  const { say, money } = useApp();
  if (paise === 0) return <span className="balance"><small>{say("level")}</small></span>;
  return (
    <span className={`balance ${paise > 0 ? "lena" : "dena"}`}>
      <b>{money(Math.abs(paise))}</b><small>{say(paise > 0 ? "they_owe" : "you_owe")}</small>
    </span>
  );
}
