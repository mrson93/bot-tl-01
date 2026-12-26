import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { candidatosDoDia, inicioDoDia } from "../functions/_daily_prices.js";
import { onRequestGet } from "../functions/api/refresh-candidates.js";
import { onRequestGet as abrirCodigo } from "../functions/[slug].js";

const AGORA = Math.floor(Date.now() / 1000), DIA = 86400;

function catalogo() {
  const banco = new DatabaseSync(":memory:");
  banco.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,source TEXT,price REAL,availability TEXT NOT NULL,last_checked_at INTEGER,published_at INTEGER);
    CREATE TABLE clicks(offer_id TEXT,clicked_at INTEGER);
    CREATE INDEX idx_clicks_offer_time ON clicks(offer_id,clicked_at);
    CREATE INDEX idx_offers_availability_checked ON offers(availability,last_checked_at);`);
  banco.exec(readFileSync(new URL("../migrations/0037_indice_fila.sql", import.meta.url), "utf8"));
  // Mistura fixa (sem sorteio) de lojas, situações, leituras e cliques.
  for (let i = 0; i < 600; i++) {
    const lido = i % 17 === 0 ? null : AGORA - ((i * 7919) % (3 * DIA));
    banco.prepare("INSERT INTO offers VALUES(?,?,?,?,?,?)").run(`o${i}`, ["Shopee", "Mercado Livre", "AliExpress", "Amazon"][i % 4], i,
      ["active", "active", "unverified", "unavailable"][(i >> 2) % 4], lido, AGORA - ((i * 104729) % (12 * DIA)));
    for (let c = 0; c < (i % 5 === 0 ? i % 4 : 0); c++) banco.prepare("INSERT INTO clicks VALUES(?,?)").run(`o${i}`, AGORA - ((i + c) % 9) * DIA);
  }
  const consultas = [];
  const DB = { prepare(sql) { let args = []; return { bind(...a) { args = a; return this; },
    async all() { consultas.push([sql, args]); return { results: banco.prepare(sql).all(...args) }; } }; } };
  return { banco, DB, consultas };
}

test("fila do dia: mesma ordem de antes, lendo só quem falta", async () => {
  const { banco, DB, consultas } = catalogo();
  for (const loja of ["Shopee", "Mercado Livre", "AliExpress"]) {
    const antes = banco.prepare(`SELECT o.id FROM offers o
      LEFT JOIN (SELECT offer_id,COUNT(*) quantity FROM clicks WHERE clicked_at>=? GROUP BY offer_id) c ON c.offer_id=o.id
      WHERE o.source=? AND o.availability!='unavailable' AND COALESCE(o.last_checked_at,0)<?
      ORDER BY COALESCE(c.quantity,0) DESC,COALESCE(o.last_checked_at,0) ASC LIMIT 20`).all(AGORA - 7 * DIA, loja, inicioDoDia(AGORA)).map((r) => r.id);
    const agora = (await candidatosDoDia({ DB }, loja, 20, AGORA)).map((r) => r.id);
    assert.equal(agora.length, 20);
    assert.deepEqual(agora, antes);
  }
  const plano = banco.prepare(`EXPLAIN QUERY PLAN ${consultas[0][0]}`).all(...consultas[0][1]).map((p) => p.detail).join(" | ");
  assert.match(plano, /SEARCH o USING INDEX idx_offers_fila \(source=\? AND availability=\? AND <expr><\?\)/);
  assert.doesNotMatch(plano, /SCAN (o|c)\b/);
});

test("fila de atualização: mesmas ofertas de antes, sem varrer o catálogo", async () => {
  const { banco, DB, consultas } = catalogo();
  const antes = banco.prepare(`SELECT o.id FROM offers o
    LEFT JOIN (SELECT offer_id,COUNT(*) quantity FROM clicks WHERE clicked_at>=? GROUP BY offer_id)c ON c.offer_id=o.id
    WHERE o.source IN ('Shopee','AliExpress') AND o.availability!='unavailable'
      AND COALESCE(o.last_checked_at,0)<=?-CASE WHEN o.published_at>=?-? THEN 3600 WHEN COALESCE(c.quantity,0)>0 THEN 7200
        WHEN o.published_at>=?-7*? THEN 21600 ELSE 86400 END
    ORDER BY COALESCE(o.last_checked_at,0) ASC,COALESCE(c.quantity,0) DESC LIMIT 20`)
    .all(AGORA - 7 * DIA, AGORA, AGORA, DIA, AGORA, DIA).map((r) => r.id);
  const resposta = await onRequestGet({ request: new Request("https://s/api/refresh-candidates?limit=20", { headers: { Authorization: "Bearer t" } }), env: { DB, PUBLISH_TOKEN: "t" } });
  const { candidates } = await resposta.json();
  assert.deepEqual(candidates.map((c) => c.id), antes);
  assert.deepEqual(Object.keys(candidates[0]).sort(), ["clicks_7d", "id", "last_checked_at", "source"]);
  const plano = banco.prepare(`EXPLAIN QUERY PLAN ${consultas[0][0]}`).all(...consultas[0][1]).map((p) => p.detail).join(" | ");
  assert.match(plano, /USING INDEX idx_offers_fila/);
});

test("número do Story com o banco fora abre a página dos Stories, não um erro", async () => {
  const DB = { prepare() { return { bind() { return this; }, async first() { throw new Error("daily row read limit"); } }; } };
  const resposta = await abrirCodigo({ params: { slug: "237" }, env: { DB } });
  assert.equal(resposta.status, 302);
  assert.equal(resposta.headers.get("Location"), "/stories");
});
