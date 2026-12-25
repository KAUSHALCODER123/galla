// What another app shared to Galla on Android. The service worker leaves it here, so it never goes into a web address.
const SHARED = "galla-shared";

export async function takeShared(): Promise<Blob | string | null> {
  if (!("caches" in window)) return null;
  const box = await caches.open(SHARED);
  const got = await box.match("/shared");
  if (!got) return null;
  await box.delete("/shared");
  return got.headers.get("Content-Type")?.startsWith("text/plain") ? got.text() : got.blob();
}
