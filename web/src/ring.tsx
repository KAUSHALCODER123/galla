// The daily call. It rings inside the open app: there is no phone number yet, and the screen says so.
import { useEffect, useRef, useState } from "react";
import { useLocation } from "wouter";
import { api, type Me } from "./api";
import { Icon } from "./icons";
import { hush, micOpen, ringtone } from "./voice";
import type { Say } from "./words";

const RING_MS = 40_000;

export function Ring({ me, say, refresh }: { me: Me; say: Say; refresh: () => Promise<void> }) {
  const [path, go] = useLocation();
  const [ringing, setRinging] = useState(false);
  const answer = useRef<HTMLButtonElement>(null);

  // A phone that slept wakes up late, so look at the clock again and again instead of setting one long timer.
  useEffect(() => {
    if (me.rings_in === null) return setRinging(false);
    const at = Date.now() + me.rings_in * 1000;
    const look = () => { if (Date.now() >= at && !micOpen()) setRinging(true); };
    look();
    const timer = setInterval(look, 1000);
    return () => clearInterval(timer);
  }, [me]);

  // Talking to Galla already, so there is nothing to ring for.
  const show = ringing && path !== "/call";
  const missed = useRef(async () => {});
  missed.current = async () => {
    setRinging(false);
    await api.missedCall().catch(() => {});
    await refresh();
  };
  useEffect(() => {
    if (!show) return;
    hush();
    answer.current?.focus();
    const quiet = ringtone();
    const timer = setTimeout(() => void missed.current(), RING_MS);
    return () => {
      quiet();
      clearTimeout(timer);
    };
  }, [show]);

  if (!show) return null;
  return (
    <div className="ring" role="alertdialog" aria-labelledby="ring">
      <p className="brand">Galla</p>
      <h2 id="ring">{say("ring_title")}</h2>
      <p>{say("ring_help")}</p>
      <div className="stack">
        <button ref={answer} className="button main wide" onClick={() => { setRinging(false); go("/call"); }}><Icon name="chat" />{say("ring_yes")}</button>
        <button className="button wide" onClick={() => void missed.current()}>{say("ring_no")}</button>
      </div>
    </div>
  );
}
