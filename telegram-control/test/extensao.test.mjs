import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { avisarExtensao, diagnostico } from "../src/extensao.js";

function d1() {
  const banco = new DatabaseSync(":memory:");
  banco.exec("CREATE TABLE ml_status(tipo TEXT PRIMARY KEY,ultimo_ok INTEGER,ultimo_erro_em INTEGER,ultimo_erro TEXT)");
  return {
    banco,
    prepare(sql) {
      let args = [];
      const st = () => banco.prepare(sql);
      return {
        bind(...a) { args = a; return this; },
        async run() { st().run(...args); return { success: true }; },
        async first() { return st().get(...args) ?? null; },
        async all() { return { results: st().all(...args) }; },
      };
    },
  };
}
const s = (iso) => Date.parse(iso) / 1000;
function ambiente() {
  const mensagens = [];
  const db = d1();
  const fetchImpl = async (url, init) => { mensagens.push(JSON.parse(init.body).text); return { json: async () => ({ ok: true }) }; };
  return { db, mensagens, fetchImpl, env: { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "1", AVISO_EXTENSAO: "1" } };
}
const status = (db, tipo, ok, erroEm = null, erro = null) =>
  db.banco.prepare("INSERT OR REPLACE INTO ml_status VALUES(?,?,?,?)").run(tipo, ok, erroEm, erro);

test("extensão: diz o motivo provável de estar parada", () => {
  const agora = s("2026-12-08T18:00:00Z");
  assert.equal(diagnostico(null, agora), null);
  assert.equal(diagnostico({ ultimoOk: agora - 600, erroEm: 0 }, agora), null);
  assert.match(diagnostico({ ultimoOk: agora - 3600, erroEm: 0 }, agora).texto, /Mac pode ter dormido/);
  assert.match(diagnostico({ ultimoOk: agora - 3600, erroEm: agora - 60, erro: "O site respondeu 500" }, agora).texto, /respondeu 500/);
  // Verificação avisa na hora, sem esperar os 45 min.
  assert.equal(diagnostico({ ultimoOk: agora - 300, erroEm: agora - 60, erro: "O Mercado Livre pediu verificação." }, agora).tipo, "verificacao");
});

test("extensão: avisa uma vez, repete depois de 3 h e avisa quando volta", async () => {
  const { db, mensagens, fetchImpl, env } = ambiente();
  const t0 = s("2026-12-08T17:00:00Z"); // 14h em Brasília
  status(db, "lista", t0 - 3600);
  assert.equal(await avisarExtensao(env, t0, fetchImpl), "silencio");
  assert.equal(await avisarExtensao(env, t0 + 300, fetchImpl), null);
  assert.equal(await avisarExtensao(env, t0 + 3 * 3600, fetchImpl), "silencio");
  status(db, "lista", t0 + 3 * 3600 + 100);
  assert.equal(await avisarExtensao(env, t0 + 3 * 3600 + 300, fetchImpl), "voltou");
  assert.equal(await avisarExtensao(env, t0 + 3 * 3600 + 600, fetchImpl), null);
  assert.equal(mensagens.length, 3);
  assert.match(mensagens[2], /voltou a ler às 17h01/);
});

test("extensão: não avisa de madrugada, fora do minuto de checagem nem sem uso recente", async () => {
  const { db, mensagens, fetchImpl, env } = ambiente();
  const madrugada = s("2026-12-08T06:00:00Z"); // 3h em Brasília
  status(db, "lista", madrugada - 3 * 3600);
  assert.equal(await avisarExtensao(env, madrugada, fetchImpl), null);
  assert.equal(await avisarExtensao(env, s("2026-12-08T17:03:00Z"), fetchImpl), null);
  status(db, "lista", madrugada - 8 * 86400);
  assert.equal(await avisarExtensao(env, s("2026-12-08T17:00:00Z"), fetchImpl), null);
  assert.equal(mensagens.length, 0);
});

test("Amazon e Mercado Livre têm avisos separados na mesma extensão", async () => {
  const { db, mensagens, fetchImpl, env } = ambiente();
  const t0 = s("2026-12-13T18:00:00Z");
  status(db, "lista", t0 - 300);                 // ML lendo
  status(db, "amazon-lista", t0 - 3 * 3600);     // Amazon parada há 3 h
  assert.equal(await avisarExtensao(env, t0, fetchImpl), "silencio");
  assert.equal(mensagens.length, 1);
  assert.match(mensagens[0], /Extensão \(Amazon\) sem ler/);
  status(db, "amazon-lista", t0 + 200);
  assert.equal(await avisarExtensao(env, t0 + 300, fetchImpl), "voltou");
  assert.match(mensagens[1], /Extensão \(Amazon\) voltou/);
});

test("avisos de leitura da extensão ficam desligados sem AVISO_EXTENSAO=1", async () => {
  const { db, env, fetchImpl, mensagens } = ambiente();
  delete env.AVISO_EXTENSAO;
  status(db, "lista", s("2026-12-08T16:00:00Z"));
  assert.equal(await avisarExtensao(env, s("2026-12-08T17:00:00Z"), fetchImpl), null);
  assert.equal(mensagens.length, 0);
});
