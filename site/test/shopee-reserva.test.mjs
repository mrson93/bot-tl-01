import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { consultaReserva, itemDaReserva, onRequestGet } from "../functions/api/shopee-reserva.js";

function d1() {
  const banco = new DatabaseSync(":memory:");
  banco.exec(`CREATE TABLE offers(id TEXT PRIMARY KEY,title TEXT,price REAL,discount REAL,rating REAL,sales INTEGER,
    source TEXT,availability TEXT,last_checked_at INTEGER,published_at INTEGER);
    CREATE TABLE offer_prices(offer_id TEXT,observed_on TEXT,price REAL,observed_at INTEGER,PRIMARY KEY(offer_id,observed_on));`);
  return {
    banco,
    prepare(sql) {
      let args = [];
      return {
        bind(...a) { args = a; return this; },
        async all() { return { results: banco.prepare(sql).all(...args) }; },
        async first() { return banco.prepare(sql).get(...args) ?? null; },
        async run() { banco.prepare(sql).run(...args); return {}; },
      };
    },
    async batch(lista) { for (const s of lista) await s.run(); return []; },
  };
}

test("reserva da Shopee: queda real sobre a média de 30 dias, sem repetidas da semana", async () => {
  const db = d1();
  const agora = Math.floor(Date.now() / 1000);
  const oferta = (id, preco, extra = {}) => db.banco.prepare(`INSERT INTO offers VALUES(?,?,?,?,?,?,?,?,?,?)`).run(
    id, `Produto ${id}`, preco, 30, extra.rating ?? 4.7, 100, extra.source ?? "Shopee", "active",
    agora - 3600, extra.publicado ?? agora - 10 * 86400);
  const historico = (id, preco, dias = 10) => {
    for (let d = 1; d <= dias; d++) {
      const dia = new Date((agora - d * 86400) * 1000 - 3 * 3600 * 1000).toISOString().slice(0, 10);
      db.banco.prepare("INSERT INTO offer_prices VALUES(?,?,?,?)").run(id, dia, preco, agora - d * 86400);
    }
  };
  oferta("shopee_1_1", 60); historico("shopee_1_1", 100);            // caiu 40%
  oferta("shopee_1_2", 95); historico("shopee_1_2", 100);            // só 5%
  oferta("shopee_1_3", 50); historico("shopee_1_3", 100, 3);         // pouco histórico
  oferta("shopee_1_4", 50, { publicado: agora - 86400 }); historico("shopee_1_4", 100); // postada ontem
  oferta("shopee_1_5", 50, { rating: 3.5 }); historico("shopee_1_5", 100);              // nota baixa
  oferta("amazon_X", 50, { source: "Amazon" }); historico("amazon_X", 100);
  const env = { DB: db, PUBLISH_TOKEN: "t" };
  const negado = await onRequestGet({ request: new Request("https://s/api/shopee-reserva"), env });
  assert.equal(negado.status, 401);
  const resposta = await onRequestGet({ request: new Request("https://s/api/shopee-reserva", { headers: { Authorization: "Bearer t" } }), env });
  const { itens } = await resposta.json();
  assert.deepEqual(itens, [{ oferta_id: "shopee_1_1", titulo: "Produto shopee_1_1", preco: 60, media_30d: 100, queda: 40, dias: 10 }]);
  assert.equal(itemDaReserva({ id: "x", price: 1, media: 2 }), null);
  assert.match(consultaReserva(), /published_at/);
});
