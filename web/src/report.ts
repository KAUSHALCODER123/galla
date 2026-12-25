import data from "./report.json";

/** One spoken sentence. `scripts/voice_test.py` writes these; nothing here is typed in by hand. */
export type Row = {
  n: number; lang: string; group: string; noise: boolean; said: string; heard: string;
  want: string; got: string; result: string; seconds: number;
};
export type Call = { about: string; result: string; talk: string[][] };
export const report: { day: string; rows: Row[]; yes: { replies: number; saved: number }; calls: Call[] } = data;

export function sums(rows: Row[]) {
  const count = (result: string) => rows.filter((r) => r.result === result).length;
  const times = rows.filter((r) => r.result !== "down").map((r) => r.seconds).sort((a, b) => a - b);
  return {
    total: rows.length, right: count("right"), wrong: count("wrong"), missed: count("missed") + count("down"),
    asked: rows.filter((r) => r.got.includes("(asks:")).length,
    middle: times[Math.floor(times.length / 2)] ?? 0,
  };
}

export const percent = (part: number, whole: number) => `${Math.round((100 * part) / whole)}%`;

/** "credit_sale Ramesh 2500 due=2026-12-25" as a person would write it. */
export function plain(short: string): string {
  return short.replace(/_/g, " ").replace(/ - /g, " ")
    .replace(/(due|day)=(\S+)/g, (_, word: string, day: string) =>
      `${word === "due" ? "by" : "on"} ${new Date(day).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" })}`)
    .replace(/(^|\s)(\d{2,})(?=\s|$)(?! (?:Dec|Jan))/g, (_, gap: string, rupees: string) => `${gap}₹${Number(rupees).toLocaleString("en-IN")}`);
}
