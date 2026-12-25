// The how-to video, one file per language. hi.mp4 is the original. The voice in the other ten was dubbed
// from it by Sarvam Content Studio's Dubbing API: see scripts/dub_howto.py.
import type { Lang } from "./api";

/** Hinglish speakers hear the Hindi one. */
export const howtoFile = (lang: Lang): string => `/howto/${lang === "hi-Latn" ? "hi" : lang}`;

export const firstTime = {
  yes: () => localStorage.getItem("howto") !== "seen",
  over: () => localStorage.setItem("howto", "seen"),
};
