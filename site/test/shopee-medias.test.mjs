import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { onRequestGet } from "../functions/api/shopee-medias.js";
import { VALIDADE_S } from "../functions/_offer_stats.js";

test("médias de 30 dias da Shopee: só produtos com 5+ dias de preço", async () => {
  const banco = new DatabaseSync(":memory:");
  banco.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,source TEXT);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));`);
  const agora = Math.floor(Date.now() / 1000);
  const dia = (d) => new Date((agora - d * 86400 - 3 * 3600) * 1000).toISOString().slice(0, 10);
  for (const [id, source] of [["shopee_1_1", "Shopee"], ["shopee_1_2", "Shopee"], ["amazon_A", "Amazon"]]) {
    banco.prepare("INSERT INTO offers VALUES(?,?)").run(id, source);
  }
  for (let d = 1; d <= 6; d++) banco.prepare("INSERT INTO offer_prices VALUES(?,?,?,?)").run("shopee_1_1", dia(d), d % 2 ? 90 : 110, agora - d * 86400);
  for (let d = 1; d <= 3; d++) banco.prepare("INSERT INTO offer_prices VALUES(?,?,?,?)").run("shopee_1_2", dia(d), 50, agora - d * 86400);
  for (let d = 1; d <= 6; d++) banco.prepare("INSERT INTO offer_prices VALUES(?,?,?,?)").run("amazon_A", dia(d), 50, agora - d * 86400);
  banco.prepare("INSERT INTO offer_prices VALUES(?,?,?,?)").run("shopee_1_1", dia(40), 1000, agora - 40 * 86400); // fora dos 30 dias
  const DB = { prepare(sql) { let args = []; return { bind(...a) { args = a; return this; },
    async all() { return { results: banco.prepare(sql).all(...args) }; },
    async first() { return banco.prepare(sql).get(...args) ?? null; },
    async run() { banco.prepare(sql).run(...args); return {}; } }; },
    async batch(lista) { for (const s of lista) await s.run(); return []; } };
  const env = { DB, PUBLISH_TOKEN: "t" };
  assert.equal((await onRequestGet({ request: new Request("https://s/api/shopee-medias"), env })).status, 401);
  const resposta = await onRequestGet({ request: new Request("https://s/api/shopee-medias", { headers: { Authorization: "Bearer t" } }), env });
  assert.deepEqual((await resposta.json()).medias, { shopee_1_1: [100, 6] });
  // Dentro do prazo, usa a cópia guardada: não relê o histórico.
  for (let d = 4; d <= 6; d++) banco.prepare("INSERT INTO offer_prices VALUES(?,?,?,?)").run("shopee_1_2", dia(d), 50, agora - d * 86400);
  const deNovo = await onRequestGet({ request: new Request("https://s/api/shopee-medias", { headers: { Authorization: "Bearer t" } }), env });
  assert.deepEqual((await deNovo.json()).medias, { shopee_1_1: [100, 6] });
  // Passado o prazo, recalcula.
  banco.exec(`UPDATE offer_stats_meta SET calculado_em=calculado_em-${VALIDADE_S}`);
  const depois = await onRequestGet({ request: new Request("https://s/api/shopee-medias", { headers: { Authorization: "Bearer t" } }), env });
  assert.deepEqual((await depois.json()).medias, { shopee_1_1: [100, 6], shopee_1_2: [50, 6] });
  // Produto que ficou sem preço no período sai da tabela.
  banco.exec(`DELETE FROM offer_prices WHERE offer_id LIKE 'shopee_%';
    UPDATE offer_stats_meta SET calculado_em=calculado_em-${VALIDADE_S}`);
  const vazio = await onRequestGet({ request: new Request("https://s/api/shopee-medias", { headers: { Authorization: "Bearer t" } }), env });
  assert.deepEqual((await vazio.json()).medias, {});
  assert.equal(banco.prepare("SELECT COUNT(*) n FROM offer_stats").get().n, 1);
});
