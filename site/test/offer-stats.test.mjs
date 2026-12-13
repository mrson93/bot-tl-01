import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { garantirStats, VALIDADE_S } from "../functions/_offer_stats.js";

function d1(banco) {
  let leituras = 0;
  return {
    get leituras() { return leituras; },
    prepare(sql) {
      let args = [];
      return { sql, bind(...a) { args = a; return this; },
        async all() { return { results: banco.prepare(sql).all(...args) }; },
        async first() { return banco.prepare(sql).get(...args) ?? null; },
        async run() { if (/offer_prices/.test(sql)) leituras++; banco.prepare(sql).run(...args); return {}; } };
    },
    async batch(lista) { for (const s of lista) await s.run(); return []; },
  };
}

test("histórico de 30 dias: guardado, refeito só depois do prazo e com trava", async () => {
  const banco = new DatabaseSync(":memory:");
  banco.exec("CREATE TABLE offer_prices(offer_id TEXT,price REAL,observed_at INTEGER)");
  const agora = 1_800_000_000;
  for (const [id, preco, diasAtras] of [["a", 10, 1], ["a", 20, 2], ["a", 30, 40], ["b", 5, 3]]) {
    banco.prepare("INSERT INTO offer_prices VALUES(?,?,?)").run(id, preco, agora - diasAtras * 86400);
  }
  const db = d1(banco);
  assert.equal(await garantirStats(db, agora), true);
  assert.deepEqual(banco.prepare("SELECT offer_id,dias,minimo,media FROM offer_stats ORDER BY offer_id").all()
    .map((r) => ({ ...r })), [{ offer_id: "a", dias: 2, minimo: 10, media: 15 }, { offer_id: "b", dias: 1, minimo: 5, media: 5 }]);

  // Pedidos simultâneos dentro do prazo não refazem a conta.
  const resultados = await Promise.all([1, 2, 3].map(() => garantirStats(db, agora + 60)));
  assert.deepEqual(resultados, [false, false, false]);
  assert.equal(db.leituras, 1);

  // Vencido, só o primeiro pedido recalcula.
  const depois = agora + VALIDADE_S;
  assert.equal(await garantirStats(db, depois), true);
  assert.equal(await garantirStats(db, depois), false);
  assert.equal(db.leituras, 2);
});

test("conta que falha libera a trava para a próxima tentativa", async () => {
  const banco = new DatabaseSync(":memory:");
  const db = d1(banco); // sem a tabela offer_prices: o recálculo falha
  await assert.rejects(garantirStats(db, 1_800_000_000));
  assert.equal(banco.prepare("SELECT calculado_em FROM offer_stats_meta").get().calculado_em, 0);
});
