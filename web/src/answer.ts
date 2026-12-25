// Answering an open card by voice or typing. Home and the bill screen share it.
import { useState } from "react";
import { api, type Card, type Spoken } from "./api";
import { useApp } from "./app";
import { useAction } from "./ui";
import { sayAloud } from "./voice";

type Hooks = {
  onChange: (card: Card) => void;
  onClosed: (said: Spoken | null, spoken: boolean, person: string | null) => void;
  /** Words that don't fit a card with nothing left to ask are a new note. */
  onOther?: (words: string) => Promise<void>;
};

export function useAnswer(card: Card | undefined, { onChange, onClosed, onOther }: Hooks) {
  const { me } = useApp();
  const action = useAction();
  const [missed, setMissed] = useState(false);

  const answer = async (to: Card, words: string, spoken: boolean) => {
    setMissed(false);
    const { card: next, understood, done, person } = await api.answer(to, words);
    if (!next) return onClosed(done, spoken, person ?? null);
    if (!understood && !to.question && onOther) return onOther(words);
    setMissed(!understood);
    onChange(next);
    if (spoken) void sayAloud(next.say, me.language);
  };
  return {
    ...action,
    missed,
    onWords: (words: string) => card && void action.run(() => answer(card, words, false)),
    onAudio: (audio: Blob) => card && void action.run(async () => answer(card, (await api.transcript(audio)).words, true)),
  };
}
