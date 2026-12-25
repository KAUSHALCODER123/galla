import { useState, type FormEvent } from "react";
import { Link } from "wouter";
import { api, type Lang, type Me } from "../api";
import { useAction } from "../ui";
import { LANGUAGES, problem, speak, webCode, type Word } from "../words";

type Props = {
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** `running` is the shop with made-up data, which opens on tomorrow's plan. */
  onEnter: (me: Me, running?: boolean) => void;
};

export function Start({ lang, setLang, onEnter }: Props) {
  const say = speak(lang);
  const [form, setForm] = useState<"new" | "login">();
  const { busy, error, run } = useAction();

  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const text = (name: string) => String(data.get(name) ?? "").trim();
    void run(async () => onEnter(form === "login"
      ? await api.login(text("phone"), text("pin"))
      : await api.createShop({
          shop: text("shop"), owner: text("owner"), phone: text("phone"), pin: text("pin"),
          language: lang, voice_ok: data.has("voice_ok"), data_ok: true,
        })));
  };
  const field = (name: Word & ("shop_name" | "your_name" | "phone" | "pin"), as: string, more: object, help?: Word) => (
    <label>{say(name)}{help && <small id={`${as}-help`}>{say(help)}</small>}
      <input name={as} required aria-describedby={help && `${as}-help`} {...more} /></label>
  );

  return (
    <main className="page start">
      <div className="fields">
        <label>{say("language")}<select value={lang} onChange={(e) => setLang(e.target.value as Lang)}>
          {LANGUAGES.map(([code, name]) => <option key={code} value={code} lang={webCode(code)}>{name}</option>)}
        </select></label>
      </div>
      <h1 className="brand">Galla</h1>
      <p className="pitch">{say("pitch")}</p>
      {error && <p className="note bad" role="alert">{problem(say, error)}</p>}
      {!form ? (
        <div className="stack">
          <button className="button main wide" disabled={busy} onClick={() => void run(async () => onEnter(await api.demo(lang, false), true))}>{say("try_demo")}</button>
          <p className="small">{say("demo_note")}</p>
          <button className="button wide" disabled={busy} onClick={() => void run(async () => onEnter(await api.demo(lang, true)))}>{say("start_empty")}</button>
          <p className="small">{say("empty_note")}</p>
          <button className="plain" onClick={() => setForm("new")}>{say("own_shop")}</button>
          <button className="plain" onClick={() => setForm("login")}>{say("have_shop")}</button>
          <Link className="small" href="/report">{say("report")}</Link>
        </div>
      ) : (
        <form className="fields" onSubmit={submit}>
          {form === "new" && field("shop_name", "shop", { maxLength: 60, autoComplete: "organization" })}
          {form === "new" && field("your_name", "owner", { maxLength: 60, autoComplete: "name" })}
          {field("phone", "phone", { type: "tel", inputMode: "numeric", pattern: "[6-9][0-9]{9}", maxLength: 10, autoComplete: "tel-national" }, "phone_help")}
          {field("pin", "pin", { type: "password", inputMode: "numeric", pattern: "[0-9]{4,6}", maxLength: 6,
            autoComplete: form === "new" ? "new-password" : "current-password" }, form === "new" ? "pin_help" : undefined)}
          {form === "new" && (
            <>
              <label className="tick"><input type="checkbox" name="data_ok" required />{say("data_ok")}</label>
              <label className="tick"><input type="checkbox" name="voice_ok" /><span>{say("voice_ok")} <small>{say("optional")}</small></span></label>
            </>
          )}
          <button className="button main wide" disabled={busy}>{say(form === "new" ? "start" : "sign_in")}</button>
          <button type="button" className="plain" onClick={() => setForm(undefined)}>{say("back")}</button>
        </form>
      )}
    </main>
  );
}
