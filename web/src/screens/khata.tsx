import { useState } from "react";
import { Link, useLocation } from "wouter";
import { api } from "../api";
import { useApp } from "../app";
import { Balance, Loaded, Page, useLoad } from "../ui";

export function Khata() {
  const { say, money } = useApp();
  const [, go] = useLocation();
  const people = useLoad(api.people);
  const [find, setFind] = useState("");
  return (
    <Page title={say("khata")} back={() => go("/")}>
      <Loaded from={people}>{(all) => {
        const total = (sign: 1 | -1) => all.reduce((sum, p) => sum + Math.max(0, p.balance * sign), 0);
        const wanted = find.trim().toLowerCase();
        const shown = all.filter((p) => `${p.name} ${p.detail ?? ""}`.toLowerCase().includes(wanted));
        if (all.length === 0) return <p className="note">{say("no_people")}</p>;
        return (
          <>
            <dl className="totals">
              <div><dt>{say("they_owe")}</dt><dd className="lena">{money(total(1))}</dd></div>
              <div><dt>{say("you_owe")}</dt><dd className="dena">{money(total(-1))}</dd></div>
            </dl>
            <input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder={say("find")} aria-label={say("find")} />
            {shown.length === 0 && <p>{say("no_match")}</p>}
            <ul className="list">
              {shown.map((p) => (
                <li key={p.id}>
                  <Link href={`/khata/${p.id}`}><b>{p.name}</b>{p.detail && <small>{p.detail}</small>}</Link>
                  <Balance paise={p.balance} />
                </li>
              ))}
            </ul>
          </>
        );
      }}</Loaded>
    </Page>
  );
}
