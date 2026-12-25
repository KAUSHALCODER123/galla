// The how-to video is left to the browser, which asks for it in pieces that can't be stored here.
// Keeps the app itself on the phone so it opens without network. API answers are never cached:
// an old balance shown as today's would be worse than none.
const CACHE = "galla-1";
self.addEventListener("install", (e) => e.waitUntil(caches.open(CACHE).then((c) => c.add("/")).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(
  caches.keys().then((names) => Promise.all(names.filter((n) => n !== CACHE).map((n) => caches.delete(n)))).then(() => self.clients.claim()),
));
self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/") || url.pathname.startsWith("/howto/")) return;
  const page = event.request.mode === "navigate";
  const key = page ? "/" : event.request;
  const fresh = async () => {
    const response = await fetch(event.request);
    if (response.ok) await (await caches.open(CACHE)).put(key, response.clone());
    return response;
  };
  // Built files carry a hash in their name, so a saved copy is always right. Pages try the network first.
  event.respondWith(page || !url.pathname.startsWith("/assets/")
    ? fresh().catch(async () => (await caches.match(key)) ?? Response.error())
    : caches.match(key).then((saved) => saved ?? fresh()));
});
