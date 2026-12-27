import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "wouter";
import { api, type Lang, type MonthPage } from "../api";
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
        {me.month_page && <MakeMonth />}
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

const LOOK_AGAIN = 2500;

/** Asks Sarvam for the one-page PDF. The numbers shown here are always Galla's own. */
function MakeMonth() {
  const { say, money } = useApp();
  const { busy, error, run } = useAction();
  const [asking, setAsking] = useState(false);
  const [page, setPage] = useState<MonthPage | null>(null);
  const working = page?.state === "working";

  // A page that was started earlier today is still here when the shopkeeper comes back.
  useEffect(() => void api.month().then((found) => setPage((now) => now ?? found)).catch(() => {}), []);
  useEffect(() => {
    if (!working) return;
    let timer: ReturnType<typeof setTimeout>;
    let left = false;
    const look = async () => {
      const next = await api.month().catch(() => undefined); // no network for a moment: ask again
      if (left) return;
      if (next !== undefined) setPage(next);
      if (next === undefined || next?.state === "working") timer = setTimeout(() => void look(), LOOK_AGAIN);
    };
    timer = setTimeout(() => void look(), LOOK_AGAIN);
    return () => { left = true; clearTimeout(timer); };
  }, [working]);

  const make = () => void run(async () => { setAsking(false); setPage(await api.makeMonth()); });
  return (
    <>
      {!asking ? <button className="button wide" disabled={busy || working} onClick={() => setAsking(true)}>{say("page_make")}</button> : (
        <div className="note warn">
          <p>{say("page_ask")}</p>
          <button className="button" onClick={make}>{say("page_yes")}</button>
          <button className="plain" onClick={() => setAsking(false)}>{say("cancel")}</button>
        </div>
      )}
      <Problem code={error} />
      {(busy || working) && <p className="note" role="status">{say("page_busy")}</p>}
      {page && !working && !busy && (
        <div className={`note ${page.state === "done" ? "said" : "bad"} month`}>
          <p role="status">{say(page.state === "done" ? "page_done" : page.state === "wrong" ? "page_wrong" : "page_down")}</p>
          <dl>
            {([["money_in", page.money_in], ["money_out", page.money_out], ["page_left", page.left], ["money_udhaar", page.udhaar_given],
              ["page_owed", page.owed_to_shop], ["page_owes", page.shop_owes]] as const).map(([name, paise]) => (
              <div key={name}><dt>{say(name)}</dt><dd>{money(paise)}</dd></div>
            ))}
          </dl>
          {page.state === "done" && <a className="button" href="/api/month/page" download>{say("page_open")}</a>}
        </div>
      )}
    </>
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
