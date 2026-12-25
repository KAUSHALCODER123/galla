import { useLocation } from "wouter";
import { api } from "../api";
import { useApp } from "../app";
import { Icon } from "../icons";
import { Loaded, Page, Problem, useAction, useLoad } from "../ui";
import { sayAloud } from "../voice";

/** Paisa kahan gaya: what came in and what went out in the last 7 days, and one tip. */
export function MoneyScreen() {
  const { say, money, me, hidden } = useApp();
  const [, go] = useLocation();
  const week = useLoad(api.week);
  const { busy, error, run } = useAction();
  return (
    <Page title={say("money")} back={() => go("/")}>
      <Problem code={error} />
      <Loaded from={week}>{(data) => {
        const came = data.rows.filter((row) => row.amount > 0);
        const went = data.rows.filter((row) => row.amount < 0);
        const most = Math.max(...data.rows.map((row) => Math.abs(row.amount)));
        return (
          <>
            {data.left === null ? <p className="note">{data.say.text}</p> : (
              <>
                <section className="plan">
                  <h2>{say(data.left < 0 ? "money_less" : "money_more")}
                    <button className="square" onClick={() => void sayAloud(data.say, me.language)} aria-label={say("hear")}><Icon name="sound" /></button>
                  </h2>
                  <p className="gap">{money(Math.abs(data.left))}</p>
                  <p>{say("money_help")}</p>
                </section>
                {([["money_in", came], ["money_out", went]] as const).map(([word, rows]) => rows.length > 0 && (
                  <section key={word}>
                    <h2>{say(word)}</h2>
                    <ul className="flow">
                      {rows.map((row) => (
                        <li key={row.title}>
                          <span>{row.title}</span><b>{money(Math.abs(row.amount))}</b>
                          {!hidden && <meter className={word === "money_in" ? "in" : ""} min={0} max={most} value={Math.abs(row.amount)} aria-hidden="true" />}
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
                {data.new_udhaar > 0 && <dl><div><dt>{say("money_udhaar")}</dt><dd>{money(data.new_udhaar)}</dd></div></dl>}
                {data.missing && <p className="note warn">{data.missing}</p>}
              </>
            )}
            {data.tip && !hidden && (
              <section className="note">
                <h2>{say("tip")}</h2>
                <p>{data.tip.text}</p>
                <button className="chip" disabled={busy} onClick={() => void run(async () => { await api.putTipAway(); await week.reload(); })}>{say("tip_away")}</button>
              </section>
            )}
          </>
        );
      }}</Loaded>
    </Page>
  );
}
