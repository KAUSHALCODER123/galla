// The only file that talks to the server.
import type { components } from "./api-types";

type S = components["schemas"];
export type Lang = S["Lang"];
export type Me = S["Me"];
export type Card = S["CardOut"];
export type Spoken = S["Spoken"];
export type Heard = S["Heard"];
export type Home = S["Home"];
export type Plan = S["PlanOut"];
export type Task = S["TaskOut"];
export type Person = S["PersonOut"];
export type PersonPage = S["PersonPage"];
export type StockPage = S["StockPage"];
export type WeekPage = S["WeekPage"];
export type Insight = S["ItemInsight"];
export type CallTurn = S["CallTurn"];
export type LiveCall = S["LiveCall"];
export type MonthPage = S["MonthOut"];
export type DailyCall = S["DailyCall"];

/** `code` is one of the server's codes, or "offline" when it could not be reached. */
export class ApiError extends Error {
  constructor(readonly code: string) {
    super(code);
  }
}

export type TrialAction = S["TrialAction"];
export type TrialFeedback = S["TrialFeedback"];

// Only this tab holds the demo session. Reloading /try starts again at consent.
let trialToken: string | undefined;

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const form = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      credentials: trialToken || path === "/try" ? "omit" : "same-origin",
      headers: {
        ...(!!body && !form && { "Content-Type": "application/json" }),
        ...(trialToken && { "X-Galla-Trial": trialToken }),
      },
      body: form ? body : body ? JSON.stringify(body) : null,
    });
  } catch {
    throw new ApiError("offline");
  }
  if (response.ok) return response;
  const problem = (await response.json().catch(() => ({}))) as { code?: string };
  const code = problem.code ?? (response.status >= 502 ? "offline" : "error");
  if (code === "signed_out") window.dispatchEvent(new Event("signed-out"));
  throw new ApiError(code);
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  return (await (await send(method, path, body)).json()) as T;
}
async function done(method: string, path: string, body?: unknown): Promise<void> {
  await send(method, path, body);
}

function audioForm(audio: Blob, more: Record<string, string> = {}): FormData {
  const form = new FormData();
  form.append("audio", audio, "note");
  for (const [name, value] of Object.entries(more)) form.append(name, value);
  return form;
}

export const api = {
  startTrial: async (test: boolean) => {
    const session = await json<S["TrialSession"]>("POST", "/try", { consent: true, test });
    trialToken = session.token;
    return { test: session.test, me: await api.me() };
  },
  task: (body: TrialAction) => json<S["TrialStatus"]>("POST", "/try/task", body),
  feedback: (body: TrialFeedback) => done("POST", "/try/feedback", body),
  me: () => json<Me>("GET", "/me"),
  demo: (language: Lang, empty: boolean) => json<Me>("POST", "/demo", { language, empty }),
  login: (phone: string, pin: string) => json<Me>("POST", "/login", { phone, pin }),
  createShop: (shop: S["NewShop"]) => json<Me>("POST", "/shops", shop),
  logout: () => done("POST", "/logout"),
  settings: (settings: S["Settings"]) => done("PUT", "/settings", settings),
  erase: (pin: string | null) => done("DELETE", "/shop", { pin }),

  words: (words: string, clientId: string, ageSeconds: number) =>
    json<Heard>("POST", "/words", { words, client_id: clientId, age_seconds: ageSeconds }),
  firstNames: (words: string, clientId: string) =>
    json<Heard>("POST", "/first-names", { words, client_id: clientId }),
  voice: (audio: Blob, clientId: string, ageSeconds: number) =>
    json<Heard>("POST", "/voice", audioForm(audio, { client_id: clientId, age_seconds: String(ageSeconds) })),
  day: (audio: Blob, clientId: string, ageSeconds: number) =>
    json<Heard>("POST", "/day", audioForm(audio, { client_id: clientId, age_seconds: String(ageSeconds) })),
  message: (text: string, clientId: string) => json<Heard>("POST", "/messages", { text, client_id: clientId }),
  inMyLanguage: (text: string) => json<S["MyLanguage"]>("POST", "/messages/translate", { text }),
  keptBills: () => json<S["Original"][]>("GET", "/originals"),
  keptBill: async (id: string) => (await send("GET", `/originals/${id}`)).blob(),
  keepBill: (id: string, file: Blob) => {
    const form = new FormData();
    form.append("file", file, "bill");
    return done("PUT", `/originals/${id}`, form);
  },
  forgetBill: (id: string) => done("DELETE", `/originals/${id}`),
  bill: (file: Blob, clientId: string) => {
    const form = new FormData();
    form.append("file", file, "bill");
    form.append("client_id", clientId);
    return json<Heard>("POST", "/bills", form);
  },
  transcript: (audio: Blob) => json<{ words: string }>("POST", "/transcripts", audioForm(audio)),
  /** Null means: use the phone's own voice. */
  speech: async (speech: string) => {
    const response = await send("POST", "/speech", { speech });
    return response.status === 204 ? null : response.blob();
  },

  answer: (card: Card, words: string) =>
    json<S["Answered"]>("POST", `/drafts/${card.id}/answer`, { version: card.version, words }),
  pot: (card: Card, bank: boolean) => json<Card>("POST", `/drafts/${card.id}/pot`, { version: card.version, bank }),
  confirm: (card: Card) => json<S["Done"]>("POST", `/drafts/${card.id}/confirm`, { version: card.version }),
  reject: (card: Card) => json<unknown>("POST", `/drafts/${card.id}/reject`),
  fixEntry: (entryId: string, client_id: string, amount: number, name: string | null) =>
    json<Card>("POST", `/entries/${entryId}/fix`, { client_id, amount, name }),
  undo: (entryId: string) => json<unknown>("POST", `/entries/${entryId}/reverse`),

  home: () => json<Home>("GET", "/home"),
  people: () => json<Person[]>("GET", "/people"),
  person: (id: string) => json<PersonPage>("GET", `/people/${id}`),
  changePerson: (id: string, change: S["PersonChange"]) => done("PUT", `/people/${id}`, change),
  asked: (id: string) => done("POST", `/people/${id}/asked`),
  voiceOf: async (entryId: string) => (await send("GET", `/entries/${entryId}/voice`)).blob(),
  deleteVoice: (entryId: string) => done("DELETE", `/entries/${entryId}/voice`),
  keepVoice: (keep: boolean) => done("PUT", "/settings/voice", { keep }),
  helper: (on: boolean) => json<S["HelperKey"]>("PUT", "/settings/helper", { on }),
  month: () => json<MonthPage | null>("GET", "/month"),
  makeMonth: () => json<MonthPage>("POST", "/month"),
  dueDone: (id: string) => done("POST", `/dues/${id}/done`),
  week: () => json<WeekPage>("GET", "/week"),
  putTipAway: () => json<void>("POST", "/tip/put-away"),
  stock: () => json<StockPage>("GET", "/stock"),
  orderQuantity: (id: string, quantity: string) => done("PUT", `/orders/${id}/quantity`, { quantity }),
  order: (id: string, status: "ordered" | "removed") => done("POST", `/orders/${id}`, { status }),

  calls: () => json<DailyCall>("GET", "/calls"),
  setDailyCall: (change: S["DailyCallChange"]) => done("PUT", "/calls/daily", change),
  missedCall: () => done("POST", "/calls/missed"),
  startCall: () => json<CallTurn>("POST", "/calls"),
  goLive: (id: string) => json<LiveCall>("POST", `/calls/${id}/live`),
  callTurn: (id: string, words: string) => json<CallTurn>("POST", `/calls/${id}/turn`, { words }),
};
