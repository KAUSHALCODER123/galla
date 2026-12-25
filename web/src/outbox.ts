// Notes said without network wait here, on this phone, and are sent in order when it returns.
// The same client_id is sent every time, so a note that got through twice still makes one card.
import { api, ApiError, type Heard } from "./api";

export type Note = { id: string; saidAt: number; words?: string; audio?: Blob; day?: boolean };
const MAX_AGE_SECONDS = 14 * 24 * 3600;

const wait = <T>(request: IDBRequest<T>) =>
  new Promise<T>((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });

async function notes(mode: IDBTransactionMode): Promise<IDBObjectStore> {
  const open = indexedDB.open("galla", 1);
  open.onupgradeneeded = () => open.result.createObjectStore("notes", { keyPath: "id" });
  return (await wait(open)).transaction("notes", mode).objectStore("notes");
}

export const newNote = (what: Omit<Note, "id" | "saidAt">): Note => ({ id: crypto.randomUUID(), saidAt: Date.now(), ...what });
export const keep = async (note: Note): Promise<void> => void (await wait((await notes("readwrite")).put(note)));
const forget = async (id: string): Promise<void> => void (await wait((await notes("readwrite")).delete(id)));
export const forgetAll = async (): Promise<void> => void (await wait((await notes("readwrite")).clear()));
export const waiting = async (): Promise<Note[]> =>
  (await wait<Note[]>((await notes("readonly")).getAll())).sort((a, b) => a.saidAt - b.saidAt);

export function deliver(note: Note): Promise<Heard> {
  const age = Math.min(MAX_AGE_SECONDS, Math.max(0, Math.round((Date.now() - note.saidAt) / 1000)));
  if (note.audio && note.day) return api.day(note.audio, note.id, age);
  return note.audio ? api.voice(note.audio, note.id, age) : api.words(note.words ?? "", note.id, age);
}

/** Codes where trying the same note later can work. */
export const canWait = (error: unknown): boolean =>
  error instanceof ApiError && ["offline", "voice_down", "too_many"].includes(error.code);

/** Sends what is waiting. Returns true when at least one note was sent. */
export async function sendWaiting(): Promise<boolean> {
  let sent = false;
  for (const note of await waiting()) {
    try {
      await deliver(note);
      sent = true;
    } catch (error) {
      if (canWait(error) || (error instanceof ApiError && error.code === "signed_out")) break;
      // The server will never accept this one, so keeping it would block the rest.
    }
    await forget(note.id);
  }
  return sent;
}
