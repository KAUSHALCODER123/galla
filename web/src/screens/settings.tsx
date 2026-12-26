import { useState, type FormEvent } from "react";
import { Link, useLocation } from "wouter";
import { api, type Lang } from "../api";
import instructions from "../../../cowork/agent.md?raw";
import { useApp } from "../app";
import { Icon } from "../icons";
import { forgetAll } from "../outbox";
import { Page, Problem, useAction } from "../ui";
import { LANGUAGES, webCode } from "../words";

export function SettingsScreen() {
  const { say, me, refresh } = useApp();
  const [, go] = useLocation();
  const { busy, error, run } = useAction();
  const [language, setLanguage] = useState(me.language);
  const [aside, setAside] = useState(String(me.keep_aside_rupees || ""));
  const [saved, setSaved] = useState(false);
  const [erasing, setErasing] = useState(false);
  const [pin, setPin] = useState("");

  const save = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await api.settings({ language, keep_aside_rupees: Number(aside) });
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
        <label>{say("keep_aside")}<small>{say("keep_help")}</small>
          <input inputMode="numeric" value={aside} placeholder="₹" onChange={(e) => setAside(e.target.value.replace(/\D/g, "").slice(0, 6))} /></label>
        <Problem code={error} />
        <button className="button main" disabled={busy}>{say(saved ? "saved" : "save")}</button>
      </form>
      {me.voice_ok && (
        <form className="fields">
          <label className="tick">
            <input type="checkbox" checked={me.keep_voice} disabled={busy}
              onChange={(e) => { const keep = e.target.checked; void run(async () => { await api.keepVoice(keep); await refresh(); }); }} />
            <span>{say("keep_voice")}<small>{say("keep_voice_help")}</small></span>
          </label>
        </form>
      )}
      <Helper />
      <div className="stack">
        <Link className="button wide" href="/daily"><Icon name="clock" />{say("daily")}</Link>
        <Link className="button wide" href="/howto">{say("howto")}</Link>
        <a className="button wide" href="/api/export" download>{say("export")}</a>
        <MonthGuide />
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

/** How to get a one-page summary of a month from Sarvam Cowork. Galla only gives the file and the instructions. */
function MonthGuide() {
  const { say } = useApp();
  const [copied, setCopied] = useState(false);
  return (
    <details className="helper">
      <summary>{say("month")}</summary>
      <p className="small">{say("month_help")}</p>
      <p className="note warn">{say("month_private")}</p>
      <ol className="steps">
        <li>{say("month_file")}</li>
        <li>{say("month_agent")}
          <textarea readOnly rows={4} lang="en" aria-label={say("month_steps")} value={instructions} onFocus={(e) => e.target.select()} />
          <button type="button" className="chip" onClick={() => void navigator.clipboard.writeText(instructions).then(() => setCopied(true))}>{copied ? <span role="status">{say("copied")}</span> : say("copy")}</button></li>
        <li>{say("month_attach")}</li>
      </ol>
      <p className="small">{say("month_check")}</p>
    </details>
  );
}

/** The switch for an outside helper such as Sarvam Cowork. It can only make cards, so its key can't save anything. */
function Helper() {
  const { say, me, refresh } = useApp();
  const { busy, error, run } = useAction();
  const [key, setKey] = useState<string | null>(null);
  const [copied, setCopied] = useState("");
  const turn = (on: boolean) => void run(async () => { setCopied(""); setKey((await api.helper(on)).key); await refresh(); });
  const copy = (text: string) => void navigator.clipboard.writeText(text).then(() => setCopied(text));
  return (
    <details className="helper">
      <summary>{say("helper")}</summary>
      <p className="small">{say("helper_help")}</p>
      {me.helper_on && <p role="status">{say("helper_on")}</p>}
      {key && (
        <div className="fields">
          {([["helper_address", `${location.origin}/mcp`], ["helper_key", key]] as const).map(([name, text]) => (
            <label key={name}>{say(name)}
              <input readOnly value={text} onFocus={(e) => e.target.select()} />
              <button type="button" className="chip" onClick={() => copy(text)}>{say(copied === text ? "copied" : "copy")}</button>
            </label>
          ))}
          <p className="small">{say("helper_once")}</p>
        </div>
      )}
      <Problem code={error} />
      <div className="stack">
        <button className="button wide" disabled={busy} onClick={() => turn(true)}>{say(me.helper_on ? "helper_new" : "helper_start")}</button>
        {me.helper_on && <button className="button wide" disabled={busy} onClick={() => turn(false)}>{say("helper_stop")}</button>}
      </div>
    </details>
  );
}
