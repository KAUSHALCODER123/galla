import { useLocation } from "wouter";
import { api, type Insight } from "../api";
import { useApp } from "../app";
import { Icon } from "../icons";
import { orderText, whatsapp } from "../order";
import { Loaded, Page, Problem, useAction, useLoad } from "../ui";
import type { Word } from "../words";

export function Stock() {
  const { say, me } = useApp();
  const [, go] = useLocation();
  const stock = useLoad(api.stock);
  const { busy, error, run } = useAction();
  const change = (id: string, status: "ordered" | "removed") =>
    void run(async () => { await api.order(id, status); await stock.reload(); });
  const quantity = (id: string, much: string) =>
    void run(async () => { await api.orderQuantity(id, much); await stock.reload(); });
  return (
    <Page title={say("stock")} back={() => go("/")}>
      <Problem code={error} />
      <Loaded from={stock}>{({ orders, fast, stuck, wanted }) => {
        const groups: [Word, Insight[]][] = [["fast", fast], ["stuck", stuck], ["wanted", wanted]];
        const known = groups.filter(([, items]) => items.length > 0);
        return (
          <>
            <section>
              <h2>{say("to_order")}</h2>
              {orders.length === 0 && <p>{say("no_orders")}</p>}
              <ul className="list">
                {orders.map((o) => (
                  <li key={o.id}>
                    <span><b>{o.name}</b>{o.quantity && <small>{o.quantity}</small>}</span>
                    <span className="end pair">
                      <button className="chip" disabled={busy} onClick={() => change(o.id, "ordered")}>{say("ordered")}</button>
                      <button className="chip" disabled={busy} onClick={() => change(o.id, "removed")}>{say("remove")}</button>
                    </span>
                    {o.suggest && (
                      <div className="own-voice">
                        <small>{o.suggest.say}</small>
                        <button className="chip" disabled={busy} onClick={() => quantity(o.id, o.suggest?.quantity ?? "")}>{say("order_this_much")}</button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
              {orders.length > 0 && (
                <a className="button wide" href={whatsapp(orderText(me.shop, orders))} target="_blank" rel="noreferrer"><Icon name="share" />{say("order_share")}</a>
              )}
            </section>
            {known.length === 0 && <p className="note">{say("no_insight")}</p>}
            {known.map(([word, items]) => (
              <section key={word}>
                <h2>{say(word)}</h2>
                <ul className="list">{items.map((i) => <li key={i.name}><span><b>{i.name}</b><small>{i.say}</small></span></li>)}</ul>
              </section>
            ))}
          </>
        );
      }}</Loaded>
    </Page>
  );
}
