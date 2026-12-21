/* KEDIA ADVISORY app helper. It saves NOTHING on the phone (no old copy, no private data): every page is always the newest one.
   It only shows a clear message when a page is opened without internet. */
self.addEventListener('install', function () { self.skipWaiting(); });
self.addEventListener('activate', function (e) { e.waitUntil(self.clients.claim()); });
var OFF = '<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>KEDIA ADVISORY</title><body style="margin:0;min-height:100vh;display:grid;place-items:center;background:#F4F6FA;color:#153158;font:18px/1.5 Century Gothic,Segoe UI,Roboto,sans-serif;text-align:center"><div style="padding:24px"><h1 style="font-size:24px;margin:0 0 8px">No internet</h1><p style="margin:0 0 20px">Please check your internet and try again.</p><button onclick="location.reload()" style="font:inherit;font-weight:700;color:#fff;background:#153158;border:0;border-radius:8px;padding:12px 28px">Try again</button></div></body></html>';
self.addEventListener('fetch', function (e) {
  if (e.request.mode !== 'navigate' || new URL(e.request.url).origin !== location.origin) return;
  e.respondWith(fetch(e.request.url, { cache: 'no-cache', credentials: 'same-origin' }).catch(function () { return new Response(OFF, { headers: { 'Content-Type': 'text/html; charset=utf-8' } }); }));
});
