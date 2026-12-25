import { useEffect } from "react";
import { useLocation } from "wouter";
import { useApp } from "../app";
import { Icon } from "../icons";
import { firstTime, howtoFile } from "../howto";
import { Page } from "../ui";

/** Twenty seconds on how Galla works, shown once when a shop is first opened. Settings opens it again. */
export function HowToScreen() {
  const { say, me } = useApp();
  const [, go] = useLocation();
  const file = howtoFile(me.language);
  useEffect(() => firstTime.over(), []);
  return (
    <Page title={say("howto")}>
      {/* The words are written on the video itself, so it works with the sound off. */}
      <video className="howto" src={`${file}.mp4`} poster={`${file}.jpg`} controls autoPlay playsInline />
      <button className="button main wide" onClick={() => go("/", { replace: true })}><Icon name="mic" />{say("start")}</button>
    </Page>
  );
}
