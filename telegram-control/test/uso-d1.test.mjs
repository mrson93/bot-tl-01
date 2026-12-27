import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { checarUsoD1, faixaAtingida, leiturasHoje } from "../src/uso-d1.js";

const CONTA = "0123456789abcdef0123456789abcdef";

function respostaCf(...lidas) {
  return async (url, opcoes) => {
    assert.equal(url, "https://api.cloudflare.com/client/v4/graphql");
    const corpo = JSON.parse(opcoes.body);
    assert.equal(corpo.variables.conta, CONTA);
    assert.match(corpo.variables.dia, /^2026-12-13$/);
    return Response.json({ data: { viewer: { accounts: [{
      d1AnalyticsAdaptiveGroups: lidas.map((rowsRead) => ({ sum: { rowsRead } })) }] } } });
  };
}

function bancoD1() {
  const banco = new DatabaseSync(":memory:");
  return { prepare(sql) { let args = []; return { bind(...a) { args = a; return this; },
    async run() { const r = banco.prepare(sql).run(...args); return { meta: { changes: Number(r.changes) } }; } }; } };
}

const AGORA = Date.parse("2026-12-13T15:37:00Z");

test("sem token ou conta, o alarme fica desligado", async () => {
  assert.equal(await leiturasHoje({}, AGORA, () => assert.fail("não chama a API")), null);
  assert.equal(await leiturasHoje({ CF_ANALYTICS_TOKEN: "x", CF_ACCOUNT_ID: "abc" }, AGORA, () => assert.fail()), null);
});

test("soma as leituras de todos os bancos do dia", async () => {
  const env = { CF_ANALYTICS_TOKEN: "x", CF_ACCOUNT_ID: CONTA };
  assert.equal(await leiturasHoje(env, AGORA, respostaCf(3_000_000, 600_000)), 3_600_000);
});

test("faixas: 70%, 90% e limite", () => {
  assert.equal(faixaAtingida(3_400_000), null);
  assert.equal(faixaAtingida(3_500_000), 0.7);
  assert.equal(faixaAtingida(4_600_000), 0.9);
  assert.equal(faixaAtingida(5_200_000), 1);
});

test("avisa uma vez por faixa por dia", async () => {
  const env = { CF_ANALYTICS_TOKEN: "x", CF_ACCOUNT_ID: CONTA, MONITOR_DB: bancoD1() };
  const enviados = [];
  const enviar = async (texto) => enviados.push(texto);
  assert.equal(await checarUsoD1(env, AGORA, enviar, respostaCf(3_600_000)), 0.7);
  assert.equal(await checarUsoD1(env, AGORA, enviar, respostaCf(3_700_000)), null);
  assert.equal(await checarUsoD1(env, AGORA, enviar, respostaCf(5_100_000)), 1);
  assert.equal(enviados.length, 2);
  assert.match(enviados[0], /3,6 milhões.*72%/);
  assert.match(enviados[1], /passou do limite/);
});

test("banco sem resposta (cota estourada): avisa só de 3 em 3 horas", async () => {
  const quebrado = { prepare() { return { bind() { return this; }, async run() { throw new Error("D1_ERROR"); } }; } };
  const env = { CF_ANALYTICS_TOKEN: "x", CF_ACCOUNT_ID: CONTA, MONITOR_DB: quebrado };
  const enviados = [];
  assert.equal(await checarUsoD1(env, AGORA, async (t) => enviados.push(t), respostaCf(5_100_000)), 1); // 15h UTC
  assert.equal(await checarUsoD1(env, AGORA + 3600_000, async (t) => enviados.push(t), respostaCf(5_100_000)), null);
  assert.equal(enviados.length, 1);
});

test("guarda uma linha por dia para o painel, com a última medição", async () => {
  const MONITOR_DB = bancoD1();
  await MONITOR_DB.prepare("CREATE TABLE uso_d1(dia TEXT PRIMARY KEY,lidas INTEGER,medido_em INTEGER)").run();
  const gravadas = [], preparar = MONITOR_DB.prepare;
  MONITOR_DB.prepare = (sql) => {
    const pedido = preparar(sql), bind = pedido.bind;
    pedido.bind = function (...args) { if (sql.includes("uso_d1")) gravadas.push(args); return bind.apply(this, args); };
    return pedido;
  };
  const env = { CF_ANALYTICS_TOKEN: "x", CF_ACCOUNT_ID: CONTA, MONITOR_DB };
  assert.equal(await checarUsoD1(env, AGORA, () => assert.fail("abaixo de 70% não avisa"), respostaCf(1_000_000)), null);
  await checarUsoD1(env, AGORA + 3600_000, () => assert.fail(), respostaCf(1_200_000));
  assert.deepEqual(gravadas.map(([dia, lidas]) => [dia, lidas]), [["2026-12-13", 1_000_000], ["2026-12-13", 1_200_000]]);
});
