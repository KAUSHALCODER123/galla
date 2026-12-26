import spokenByPeople from "./people.json";
import data from "./report.json";

/** One spoken sentence. `scripts/voice_test.py` writes these; nothing here is typed in by hand. */
export type Row = {
  n: number; lang: string; group: string; noise: boolean; said: string; heard: string;
  want: string; got: string; result: string; seconds: number;
  hearing: number; // the part of `seconds` spent in speech to text
  prism?: string[]; // what Prism chose, when the type of entry was unsure
  without?: { result: string; got: string }; // the same words, scored without that step
};
export type Call = { about: string; result: string; talk: string[][] };
export const report: { day: string; rows: Row[]; yes: { replies: number; saved: number }; calls: Call[] } = data;
/** The same test with real people reading. `scripts/real_voices.py publish` writes it. No rows until people have recorded. */
export const people: { day: string; readers: number; left_out: number; rows: Row[]; yes: { replies: number; saved: number } } = spokenByPeople;

export function sums(rows: Row[]) {
  const count = (result: string) => rows.filter((r) => r.result === result).length;
  const middle = (of: "seconds" | "hearing") => {
    const times = rows.filter((r) => r.result !== "down").map((r) => r[of]).sort((a, b) => a - b);
    return times[Math.floor(times.length / 2)] ?? 0;
  };
  return {
    total: rows.length, right: count("right"), wrong: count("wrong"), missed: count("missed") + count("down"),
    asked: rows.filter((r) => r.got.includes("(asks:")).length,
    middle: middle("seconds"), hearing: middle("hearing"),
  };
}

export const percent = (part: number, whole: number) => `${Math.round((100 * part) / whole)}%`;

/** The same rows, as they came out without Prism choosing the type. */
export const without = (rows: Row[]): Row[] => rows.map((r) => ({ ...r, ...r.without }));

/** "credit_sale Ramesh 2500 due=2026-12-25" as a person would write it. */
export function plain(short: string): string {
  return short.replace(/_/g, " ").replace(/ - /g, " ")
    .replace(/(due|day)=(\S+)/g, (_, word: string, day: string) =>
      `${word === "due" ? "by" : "on"} ${new Date(day).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" })}`)
    .replace(/(^|\s)(\d{2,})(?=\s|$)(?! (?:Dec|Jan))/g, (_, gap: string, rupees: string) => `${gap}₹${Number(rupees).toLocaleString("en-IN")}`);
}
