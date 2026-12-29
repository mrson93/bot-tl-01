import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { garantirStats, VALIDADE_S, JANELA_S } from "../functions/_offer_stats.js";
import { precoNormal } from "../functions/_preco_normal.js";

function d1(banco) {
  let leituras = 0, gravadas = 0;
  return {
    get gravadas() { return gravadas; },
    get leituras() { return leituras; },
    prepare(sql) {
      let args = [];
      return { sql, bind(...a) { args = a; return this; },
        async all() { return { results: banco.prepare(sql).all(...args) }; },
        async first() { return banco.prepare(sql).get(...args) ?? null; },
        async run() { if (/INSERT INTO offer_stats\(/.test(sql)) leituras++; const { changes } = banco.prepare(sql).run(...args); if (/offer_stats\b(?!_meta)/.test(sql) && !/^CREATE/.test(sql)) gravadas += Number(changes); return {}; } };
    },
    async batch(lista) { const r = []; for (const s of lista) r.push(/^SELECT/.test(s.sql) ? await s.all() : await s.run()); return r; },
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

test("só grava o que mudou e o resultado é igual ao de refazer a tabela inteira", async () => {
  const banco = new DatabaseSync(":memory:");
  banco.exec("CREATE TABLE offer_prices(offer_id TEXT,price REAL,observed_at INTEGER)");
  const db = d1(banco), inserir = banco.prepare("INSERT INTO offer_prices VALUES(?,?,?)");
  const inicio = 1_800_000_000;
  const conferir = (agora) => {
    const linhas = (sql, ...a) => banco.prepare(sql).all(...a).map((r) => [r.offer_id, r.dias, r.minimo, Math.round(r.media * 100)]);
    assert.deepEqual(linhas("SELECT * FROM offer_stats ORDER BY offer_id"),
      linhas("SELECT offer_id,COUNT(*) dias,MIN(price) minimo,AVG(price) media FROM offer_prices WHERE observed_at>=? GROUP BY offer_id ORDER BY offer_id", agora - JANELA_S));
  };
  // 45 dias: "p*" lidas todo dia, "velha*" só no primeiro (saem depois de 30 dias).
  for (let d = 0; d < 45; d++) {
    const agora = inicio + d * 86400;
    for (let i = 0; i < 20; i++) inserir.run(`p${i}`, 50 + ((d * 7 + i * 13) % 40) + 0.99, agora - 3600);
    if (d === 0) for (let i = 0; i < 80; i++) inserir.run(`velha${i}`, 10 + i, agora - 3600);
    await garantirStats(db, agora);
    conferir(agora);
  }
  assert.equal(banco.prepare("SELECT COUNT(*) n FROM offer_stats").get().n, 20);
  // Preço normal: a mediana dos dias antes de hoje, igual à conta de _preco_normal.js.
  const fim = inicio + 44 * 86400, hoje = fim - (fim - 10800) % 86400;
  for (let i = 0; i < 20; i++) {
    const antes = banco.prepare("SELECT price FROM offer_prices WHERE offer_id=? AND observed_at<?").all(`p${i}`, hoje).map((r) => r.price);
    const r = banco.prepare("SELECT normal,dias_normal FROM offer_stats WHERE offer_id=?").get(`p${i}`);
    assert.equal(r.dias_normal, 44);
    assert.equal(Math.round(r.normal * 100) / 100, precoNormal(antes));
  }
  // Nada novo: a conta roda e não grava nenhuma linha.
  const antes = db.gravadas;
  assert.equal(await garantirStats(db, inicio + 44 * 86400 + VALIDADE_S), true);
  assert.equal(db.gravadas, antes);
});

test("conta que falha libera a trava para a próxima tentativa", async () => {
  const banco = new DatabaseSync(":memory:");
  const db = d1(banco); // sem a tabela offer_prices: o recálculo falha
  await assert.rejects(garantirStats(db, 1_800_000_000));
  assert.equal(banco.prepare("SELECT calculado_em FROM offer_stats_meta").get().calculado_em, 0);
});

test("preço normal: refeito uma vez por dia; oferta que entra no meio do dia ganha o dela na conta seguinte", async () => {
  const banco = new DatabaseSync(":memory:");
  banco.exec("CREATE TABLE offer_prices(offer_id TEXT,price REAL,observed_at INTEGER)");
  const inserir = banco.prepare("INSERT INTO offer_prices VALUES(?,?,?)"), db = d1(banco);
  const hoje = 1_800_000_000 - (1_800_000_000 - 10800) % 86400, manha = hoje + 3600;
  const normal = (id) => { const r = banco.prepare("SELECT normal,dias_normal FROM offer_stats WHERE offer_id=?").get(id); return [r.normal, r.dias_normal]; };
  // Só o preço de hoje é 10; antes disso, 100, 107.99, 120 e 130 (número par de dias).
  for (const [d, p] of [[1, 100], [2, 130], [3, 107.99], [60, 120], [95, 1]]) inserir.run("a", p, hoje - d * 86400);
  inserir.run("a", 10, manha);
  await garantirStats(db, manha);
  assert.deepEqual(normal("a"), [114, 4]);  // (107,99+120)/2 arredondado; 95 dias atrás não entra

  inserir.run("a", 500, hoje - 4 * 86400);
  for (const d of [1, 2, 3]) inserir.run("nova", 50, hoje - d * 86400);
  inserir.run("so_hoje", 9, manha);
  assert.equal(await garantirStats(db, manha + VALIDADE_S), true);
  assert.deepEqual(normal("a"), [114, 4]);  // mesmo dia: não relê quem já tem
  assert.deepEqual(normal("nova"), [50, 3]);
  assert.deepEqual(normal("so_hoje"), [null, null]);

  await garantirStats(db, manha + 86400);
  assert.deepEqual(normal("a"), [114, 6]);  // 10, 100, 107,99, 120, 130, 500: o meio não muda
  assert.deepEqual(normal("so_hoje"), [9, 1]);
});
