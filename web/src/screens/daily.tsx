// "Roz call karo": when Galla calls, and what each past call wrote.
import { useState } from "react";
import { useLocation } from "wouter";
import { api, type DailyCall } from "../api";
import { useApp } from "../app";
import { Loaded, Page, Problem, useAction, useLoad } from "../ui";
import { clock } from "../words";

export function DailyScreen() {
  const { say } = useApp();
  const [, go] = useLocation();
  const page = useLoad(api.calls);
  return (
    <Page title={say("daily")} back={() => go("/")}>
      <p className="note">{say("daily_help")}</p>
      <Loaded from={page}>{(data) => (
        <>
          <Schedule key={`${data.mode}${data.time}`} daily={data} onSaved={page.reload} />
          <Past calls={data.past} />
        </>
      )}</Loaded>
    </Page>
  );
}

export function Schedule({ daily, onSaved }: { daily: DailyCall; onSaved: () => Promise<void> }) {
  const { say, refresh } = useApp();
  const { busy, error, run } = useAction();
  const [time, setTime] = useState(daily.time);
  const [days, setDays] = useState(daily.days.filter((day) => day.on).map((day) => day.number));
  const [changed, setChanged] = useState(false);
  const save = (mode: DailyCall["mode"]) => void run(async () => {
    await api.setDailyCall({ mode, time, days });
    setChanged(false);
    await Promise.all([onSaved(), refresh()]);
  });
  const flip = (day: number) => {
    setChanged(true);
    setDays((now) => (now.includes(day) ? now.filter((d) => d !== day) : [...now, day]));
  };
  const off = busy || !time || !days.length;

  return (
    <section className="fields">
      {daily.next && <div className="note said"><p>{say("daily_next")}</p><p className="clock">{clock(daily.next.at)}</p><p>{daily.next.day}</p></div>}
      {daily.mode === "paused" && <p className="note warn">{say("daily_paused")}</p>}
      <label>{say("call_time")}<input type="time" required value={time} onChange={(e) => { setTime(e.target.value); setChanged(true); }} /></label>
      <fieldset className="days">
        <legend>{say("daily_days")}</legend>
        {daily.days.map((day) => (
          <button type="button" className="chip" key={day.number} aria-pressed={days.includes(day.number)} onClick={() => flip(day.number)}>{day.name}</button>
        ))}
      </fieldset>
      <Problem code={error} />
      {(daily.mode !== "on" || changed) && (
        <button className="button main" disabled={off} onClick={() => save("on")}>{say(daily.mode === "on" ? "save" : "daily_start")}</button>
      )}
      {daily.mode !== "off" && (
        <div className="pair">
          {daily.mode === "on" && <button className="button" disabled={off} onClick={() => save("paused")}>{say("daily_pause")}</button>}
          <button className="button" disabled={off} onClick={() => save("off")}>{say("daily_stop")}</button>
        </div>
      )}
    </section>
  );
}

function Past({ calls }: { calls: DailyCall["past"] }) {
  const { say, money } = useApp();
  return (
    <section>
      <h2>{say("daily_past")}</h2>
      {calls.length === 0 && <p>{say("daily_none")}</p>}
      <div className="list-of-calls">
        {calls.map((call) => (
          <details key={call.id}>
            <summary>{call.day}, {clock(call.at)}</summary>
            {!call.answered && <p>{say("daily_missed")}</p>}
            {call.answered && call.changes.length === 0 && <p>{say("daily_nothing")}</p>}
            <ul className="list">
              {call.changes.map((change, i) => (
                <li key={i}><span><b>{change.title}</b></span><span className="end">{change.amount !== null && <b>{money(change.amount)}</b>}</span></li>
              ))}
            </ul>
          </details>
        ))}
      </div>
    </section>
  );
}
