// The how-to video: one recording per language, dubbed from Hindi by Sarvam Content Studio.
import type { Lang } from "./api";

/** Hinglish speakers hear the Hindi one. */
export const howtoFile = (lang: Lang): string => `/howto/${lang === "hi-Latn" ? "hi" : lang}`;

export const firstTime = {
  yes: () => localStorage.getItem("howto") !== "seen",
  over: () => localStorage.setItem("howto", "seen"),
};
