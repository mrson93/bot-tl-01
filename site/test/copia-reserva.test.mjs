import test from "node:test";
import assert from "node:assert/strict";
import { withEdgeCache, RESERVA_S } from "../functions/_middleware.js";

function cacheFalso() {
  const guardado = new Map();
  return {
    guardado,
    async match(req) { const r = guardado.get(req.url); return r ? r.clone() : undefined; },
    async put(req, res) { guardado.set(req.url, res); },
  };
}

function contexto(url, next) {
  const espera = [];
  return { request: new Request(url), next, waitUntil: (p) => espera.push(p), espera };
}

test("banco fora do ar: entrega a última cópia boa em vez do erro", async () => {
  const cache = cacheFalso();
  globalThis.caches = { default: cache };
  const url = "https://canaltabarato.com.br/api/offers?source=Shopee";
  const bom = contexto(url, async () => new Response('{"ok":1}', {
    headers: { "Cache-Control": "public, max-age=600", "Content-Type": "application/json" } }));
  await withEdgeCache(bom, new URL(url));
  await Promise.all(bom.espera);
  const reserva = [...cache.guardado.entries()].find(([k]) => k.includes("__reserva=1"));
  assert.ok(reserva);
  assert.equal(reserva[1].headers.get("Cache-Control"), `public, max-age=${RESERVA_S}`);

  cache.guardado.delete([...cache.guardado.keys()].find((k) => !k.includes("__reserva")));
  const erro500 = await withEdgeCache(contexto(url, async () => new Response("erro", { status: 500 })), new URL(url));
  assert.equal(erro500.status, 200);
  assert.equal(await erro500.text(), '{"ok":1}');
  assert.equal(erro500.headers.get("X-Copia-Reserva"), "1");
  assert.equal(erro500.headers.get("Cache-Control"), "no-store");

  const excecao = await withEdgeCache(contexto(url, async () => { throw new Error("D1_ERROR"); }), new URL(url));
  assert.equal(await excecao.text(), '{"ok":1}');
});

test("sem cópia guardada, o erro passa adiante", async () => {
  globalThis.caches = { default: cacheFalso() };
  const url = "https://canaltabarato.com.br/lojas/x";
  const r = await withEdgeCache(contexto(url, async () => new Response("erro", { status: 500 })), new URL(url));
  assert.equal(r.status, 500);
  await assert.rejects(withEdgeCache(contexto(url, async () => { throw new Error("D1"); }), new URL(url)));
});
