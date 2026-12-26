import { useEffect, useRef } from "react";
import { useLocation } from "wouter";
import { useApp } from "../app";
import { Icon } from "../icons";
import { firstTime, howtoFile } from "../howto";
import { Page } from "../ui";

/** How Galla works, and how to fix a wrong entry. Shown once when a shop is first opened. Settings opens it again. */
export function HowToScreen() {
  const { say, me } = useApp();
  const [, go] = useLocation();
  const file = howtoFile(me.language), fix = howtoFile(me.language, "fix-");
  const first = useRef<HTMLVideoElement>(null);
  useEffect(() => firstTime.over(), []);
  return (
    <Page title={say("howto")}>
      {/* The words are written on the video itself, so it works with the sound off. */}
      <video ref={first} className="howto" src={`${file}.mp4`} poster={`${file}.jpg`} controls autoPlay playsInline />
      <button className="button main wide" onClick={() => go("/", { replace: true })}><Icon name="mic" />{say("start")}</button>
      <h2>{say("howto_fix")}</h2>
      <video className="howto" src={`${fix}.mp4`} poster={`${fix}.jpg`} preload="none" controls playsInline onPlay={() => first.current?.pause()} />
    </Page>
  );
}
