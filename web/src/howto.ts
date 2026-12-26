// The two how-to videos, one file per language. hi.mp4 and fix-hi.mp4 are the originals. The voice in the others was
// dubbed from them by Sarvam Content Studio's Dubbing API: see content_studio/dubbing_api.py.
import type { Lang } from "./api";

/** Hinglish speakers hear the Hindi one. */
export const howtoFile = (lang: Lang, about: "" | "fix-" = ""): string => `/howto/${about}${lang === "hi-Latn" ? "hi" : lang}`;

export const firstTime = {
  yes: () => localStorage.getItem("howto") !== "seen",
  over: () => localStorage.setItem("howto", "seen"),
};
