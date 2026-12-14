/* 오늘루틴 서비스 워커
   - 화면 파일(HTML, CSS, JS, 아이콘)은 먼저 인터넷에서 새로 받고, 안 되면 저장해 둔 것을 쓴다.
   - /api 요청(기록, AI)은 저장하지 않는다. 항상 서버에서 최신 데이터를 받는다. */
const CACHE = "todayroutine-v7";
const SHELL = ["/", "/static/style.css", "/static/app.js", "/static/manifest.webmanifest", "/static/icons/icon-192.png"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) return;
  e.respondWith(
    fetch(e.request).then(res => {
      if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)); }
      return res;
    }).catch(() => caches.match(e.request, { ignoreSearch: true }).then(r => r || caches.match("/")))
  );
});
