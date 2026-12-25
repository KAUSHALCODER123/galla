// A receipt picture for a customer. The shopkeeper sends it from the phone's own share menu; Galla never does.
import type { Person, PersonPage } from "./api";
import { rupees, type Say } from "./words";

type Entries = PersonPage["entries"];
const ROWS = 5;
const WIDTH = 720;
const EDGE = 48;

/** The newest entries and what was owed before them, so that the slip adds up. Only for customers. */
export function slip(balance: number, newestFirst: Entries) {
  const live = newestFirst.filter((e) => !e.undone && !e.is_undo && e.balance_change !== 0);
  const first = live.at(-1);
  if (!first || first.balance_change < 0 || balance < 0) return null;
  const rows = live.slice(0, ROWS).reverse();
  return { rows, before: balance - rows.reduce((sum, e) => sum + e.balance_change, 0), balance };
}

export function drawParchi(shop: string, person: Person, entries: Entries, say: Say): HTMLCanvasElement {
  const { rows, before, balance } = slip(person.balance, entries)!;
  const style = getComputedStyle(document.documentElement);
  const color = (name: string) => style.getPropertyValue(`--${name}`).trim();
  const canvas = document.createElement("canvas");
  canvas.width = WIDTH;
  canvas.height = 430 + 84 * (rows.length + (before ? 1 : 0));
  const pen = canvas.getContext("2d")!;
  pen.fillStyle = color("card");
  pen.fillRect(0, 0, WIDTH, canvas.height);
  pen.textBaseline = "alphabetic";

  const text = (words: string, y: number, size: number, { bold = false, right = false, tone = "ink", room = WIDTH - 2 * EDGE } = {}) => {
    pen.font = `${bold ? 800 : 400} ${size}px ${color("font")}`;
    pen.textAlign = right ? "right" : "left";
    pen.fillStyle = color(tone);
    pen.fillText(words, right ? WIDTH - EDGE : EDGE, y, room);
  };
  const rule = (y: number, weight: number) => {
    pen.fillStyle = color("ink");
    pen.fillRect(EDGE, y, WIDTH - 2 * EDGE, weight);
  };

  // Numbers only: some phones have no month names in Punjabi or Odia.
  const today = new Date().toLocaleDateString("en-IN");
  text(shop, 92, 46, { bold: true });
  text(today, 140, 28, { tone: "muted" });
  rule(172, 4);
  text(person.name, 234, 40, { bold: true });

  let y = 300;
  const row = (label: string, day: string | null, paise: number, minus: boolean) => {
    text(label, y, 32, { room: 380 });
    if (day) text(day, y + 34, 24, { tone: "muted", room: 380 });
    text(`${minus ? "− " : ""}${rupees(Math.abs(paise))}`, y + 6, 36, { right: true, room: 230 });
    y += 84;
  };
  if (before) row(say("slip_before"), null, before, before < 0);
  for (const e of rows) row(say(e.balance_change > 0 ? "slip_credit" : "slip_paid"), e.day, e.balance_change, e.balance_change < 0);
  rule(y - 24, 4);
  text(say(balance ? "slip_left" : "level"), y + 50, 38, { bold: true, room: 330 });
  text(rupees(balance), y + 54, 56, { bold: true, right: true, room: 280 });
  return canvas;
}

export async function shareParchi(shop: string, person: Person, entries: Entries, say: Say): Promise<void> {
  await document.fonts.ready;
  const canvas = drawParchi(shop, person, entries, say);
  const picture = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
  if (!picture) throw new Error("no picture");
  const file = new File([picture], "parchi.png", { type: "image/png" });
  if (navigator.canShare?.({ files: [file] })) {
    // Closing the share menu is a choice, not a mistake.
    await navigator.share({ files: [file] }).catch((e: unknown) => { if ((e as DOMException).name !== "AbortError") throw e; });
    return;
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = file.name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10_000);
}
