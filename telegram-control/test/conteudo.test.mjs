import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { ESPERA_S, MAX_DISPAROS, runConteudo } from "../src/conteudo.js";

const AGORA = 1_800_000_000;

function banco() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../../site/migrations/0041_conteudo.sql", import.meta.url), "utf8"));
  const MONITOR_DB = { prepare(sql) {
    const consulta = db.prepare(sql); let valores = [];
    return { bind(...v) { valores = v; return this; }, async first() { return consulta.get(...valores) ?? null; }, async run() { return consulta.run(...valores); } };
  } };
  const pedir = (estado, mudou = AGORA) => db.prepare("INSERT INTO conteudo_pedidos(oferta_id,estado,criado_em,mudou_em) VALUES('shopee_1_2',?,?,?)").run(estado, mudou, mudou);
  return { db, env: { MONITOR_DB }, pedir };
}

test("só chama o bot quando há prévia ou publicação esperando", async () => {
  const { env, pedir } = banco(); let rodadas = 0;
  const rodar = (agora) => runConteudo(env, agora, async () => { rodadas += 1; });
  assert.equal(await rodar(AGORA), false);
  for (const estado of ["ler", "pronto", "publicando", "feito", "erro", "descartado"]) pedir(estado);
  pedir("buscar", AGORA - 21 * 60);     // vencido
  assert.equal(await rodar(AGORA), false);
  pedir("publicar");
  assert.equal(await rodar(AGORA), true);
  assert.equal(await rodar(AGORA + 60), false);   // já pediu, espera a resposta
  assert.equal(rodadas, 1);
});

test("rodada que se perdeu é pedida de novo, no máximo três vezes", async () => {
  const { env, pedir } = banco(); let rodadas = 0;
  pedir("buscar", AGORA);
  for (let i = 0; i <= MAX_DISPAROS + 1; i += 1) await runConteudo(env, AGORA + i * ESPERA_S - (i > 3 ? 60 : 0), async () => { rodadas += 1; });
  assert.equal(rodadas, MAX_DISPAROS);
});

test("sem banco ou sem tabela, não atrapalha as outras tarefas", async () => {
  assert.equal(await runConteudo({}, AGORA, assert.fail), false);
  assert.equal(await runConteudo({ MONITOR_DB: { prepare() { throw new Error("no such table"); } } }, AGORA, assert.fail), false);
});
