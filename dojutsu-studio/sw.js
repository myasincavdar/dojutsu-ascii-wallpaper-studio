// Offline copy of the Studio page, for the published page only (index.html registers it). With a connection the page
// comes from the server as usual, so a new version is not held back. The copy answers when there is no connection, or
// when the server needs longer than WAIT_MS.
const PREFIX = 'dojutsu-studio-', CACHE = PREFIX + '1', WAIT_MS = 5000;
const FILES = ['index.html', 'config.json', 'manifest.webmanifest', 'icon-180.png', 'icon-192.png', 'icon-512.png', 'icon-maskable-512.png'];
const pathOf = (name) => new URL(name, self.location).pathname;
const PATHS = new Set(FILES.map(pathOf)), FOLDER = pathOf('./'), PAGE = pathOf('index.html');

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(FILES.map(f => new Request(f, {cache: 'no-cache'})))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith(PREFIX) && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

// Stored without the query (links to a look, the time stamp of config.json); an unchanged file is not written again
async function store(cache, path, saved, res){
  const tag = res.headers.get('etag');
  if(!saved || !tag || tag !== saved.headers.get('etag')) await cache.put(path, res);
}
async function answer(e, path){
  const cache = await caches.open(CACHE), saved = await cache.match(path);
  const net = fetch(e.request).then(res => {
    if(res.ok && res.type === 'basic') e.waitUntil(store(cache, path, saved, res.clone()).catch(() => {}));
    return res.ok || res.type === 'opaqueredirect' || !saved ? res : saved.clone();
  });
  if(!saved) return net;
  e.waitUntil(net.catch(() => {})); // a late answer is still stored for the next time
  const late = new Promise(resolve => setTimeout(resolve, WAIT_MS));
  try { return (await Promise.race([net, late])) || saved.clone(); } catch(_){ return saved.clone(); }
}
self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);
  if(e.request.method !== 'GET' || url.origin !== self.location.origin) return;
  const path = url.pathname === FOLDER ? PAGE : url.pathname;
  if(PATHS.has(path)) e.respondWith(answer(e, path));
});
