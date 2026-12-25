import { useState, type FormEvent } from "react";
import { Link, useLocation } from "wouter";
import { api, type Lang } from "../api";
import { useApp } from "../app";
import { forgetAll } from "../outbox";
import { Page, Problem, useAction } from "../ui";
import { LANGUAGES, webCode } from "../words";

export function SettingsScreen() {
  const { say, me, refresh } = useApp();
  const [, go] = useLocation();
  const { busy, error, run } = useAction();
  const [language, setLanguage] = useState(me.language);
  const [time, setTime] = useState(me.call_time);
  const [aside, setAside] = useState(String(me.keep_aside_rupees || ""));
  const [saved, setSaved] = useState(false);
  const [erasing, setErasing] = useState(false);
  const [pin, setPin] = useState("");

  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await api.settings({ language, call_time: time, keep_aside_rupees: Number(aside) });
      await refresh();
      setSaved(true);
    });
  };
  // Notes still waiting on this phone belong to this shop, so they go when it does.
  const leave = (how: () => Promise<void>) => void run(async () => { await how(); await forgetAll(); go("/"); await refresh(); });

  return (
    <Page title={say("settings")} back={() => go("/")}>
      <form className="fields" onSubmit={save} onChange={() => setSaved(false)}>
        <label>{say("language")}<select value={language} onChange={(e) => setLanguage(e.target.value as Lang)}>
          {LANGUAGES.map(([code, name]) => <option key={code} value={code} lang={webCode(code)}>{name}</option>)}
        </select></label>
        <label>{say("call_time")}<input type="time" required value={time} onChange={(e) => setTime(e.target.value)} /></label>
        <label>{say("keep_aside")}<small>{say("keep_help")}</small>
          <input inputMode="numeric" value={aside} placeholder="₹" onChange={(e) => setAside(e.target.value.replace(/\D/g, "").slice(0, 6))} /></label>
        <Problem code={error} />
        <button className="button main" disabled={busy}>{say(saved ? "saved" : "save")}</button>
      </form>
      <div className="stack">
        <Link className="button wide" href="/howto">{say("howto")}</Link>
        <a className="button wide" href="/api/export" download>{say("export")}</a>
        <button className="button wide" disabled={busy} onClick={() => leave(api.logout)}>{say("sign_out")}</button>
        {!erasing ? <button className="plain danger" onClick={() => setErasing(true)}>{say("erase")}</button> : (
          <div className="note bad">
            <p>{say("erase_sure")}</p>
            {!me.is_demo && <label>{say("pin")}<input type="password" inputMode="numeric" value={pin} onChange={(e) => setPin(e.target.value)} /></label>}
            <button className="button danger" disabled={busy || (!me.is_demo && !pin)} onClick={() => leave(() => api.erase(pin || null))}>{say("erase_yes")}</button>
            <button className="plain" onClick={() => setErasing(false)}>{say("cancel")}</button>
          </div>
        )}
      </div>
    </Page>
  );
}
