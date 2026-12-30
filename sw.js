'use strict';
const ROOT=self.registration.scope;
const PREFIX='jeep-command-pages:'+ROOT+':';
const SHELL=PREFIX+'v3-pi-remote';
const FILES=['index.html','manifest.webmanifest','icon-192.png','icon-512.png','controller/index.html','controller/connection.js','controller/sensors.js','controller/wrangler.webp','controller/dashboard.js'];
const local=path=>new URL(path,ROOT).href;
const rootPath=new URL(ROOT).pathname;
self.addEventListener('install',event=>{
 event.waitUntil((async()=>{const cache=await caches.open(SHELL);await cache.addAll(FILES.map(p=>new Request(local(p),{cache:'reload'})));await self.skipWaiting()})());
});
self.addEventListener('activate',event=>{
 event.waitUntil((async()=>{for(const key of await caches.keys())if(key.startsWith(PREFIX)&&key!==SHELL)await caches.delete(key);await self.clients.claim()})());
});
self.addEventListener('fetch',event=>{
 const r=event.request;const u=new URL(r.url);
 // Only cache known static files in this project's scope. Never relay commands.
 if(r.method!=='GET'||u.origin!==self.location.origin)return;
 const path=u.pathname;
 const shellPath=r.mode==='navigate'&&(path===rootPath||path===new URL(local('index.html')).pathname)?'index.html':FILES.find(f=>new URL(local(f)).pathname===path);
 const file=shellPath||(path===new URL(local('controller/')).pathname?'controller/index.html':null);
 if(!file)return;
 event.respondWith((async()=>{const cache=await caches.open(SHELL);const cached=await cache.match(local(file));return cached||fetch(r)})());
});
