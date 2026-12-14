import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { _zerarCampanha, campanhaCobreHorario, hora, linhaDoUso, runCampanha, textoDoLembrete, textoDoLiberou } from "../src/campanha.js";

// D1 de mentira em cima de um SQLite de verdade.
function d1() {
  const banco = new DatabaseSync(":memory:");
  const db = {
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
  return db;
}

const s = (iso) => Date.parse(iso) / 1000;

function telegramFalso() {
  const chamadas = [];
  let id = 100;
  const fetchImpl = async (url, init) => {
    const metodo = url.split("/").pop();
    const corpo = JSON.parse(init.body);
    chamadas.push({ metodo, ...corpo });
    return { json: async () => ({ ok: true, result: { message_id: ++id } }) };
  };
  return { chamadas, fetchImpl };
}

async function preparar(admin = false, principal = true) {
  _zerarCampanha();
  const db = d1();
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "x", ...(admin ? { TELEGRAM_ADMIN_ID: "1" } : {}),
    ...(principal ? { CAMPANHA_NO_PRINCIPAL: "1" } : {}) };
  await runCampanha(env, s("2026-12-08T10:00:00Z"), async () => ({ json: async () => ({ ok: true, result: {} }) }));
  db.banco.exec("CREATE TABLE store_links(slug TEXT PRIMARY KEY,destination TEXT)");
  db.banco.exec("INSERT INTO store_links VALUES('cupons-natal','https://www.mercadolivre.com.br/natal?matt_word=canaltabarato&matt_tool=71195511')");
  const inserir = db.banco.prepare(`INSERT INTO ml_campanha(id,titulo,categoria,minimo,limite,min_valor,status,resgate_em,inicio,fim,visto_em)
    VALUES(?,?,?,?,?,?,?,?,?,?,?)`);
  // Resgata às 19h e usa das 00h às 09h do dia seguinte.
  inserir.run("111", "R$ 40 OFF", "TODO O SITE", "Compra mínima R$ 199", "Limite de desconto R$ 40", 199, "AVAILABLE",
    s("2026-12-08T22:00:00Z"), s("2026-12-09T03:00:00Z"), s("2026-12-09T12:00:00Z"), s("2026-12-08T10:00:00Z"));
  // Relâmpago: das 13h às 15h.
  inserir.run("222", "15% OFF", "PERFUMES", "Compra mínima R$ 129", "Limite de desconto R$ 30", 129, "AVAILABLE",
    s("2026-12-08T16:00:00Z"), s("2026-12-08T16:00:00Z"), s("2026-12-08T18:00:00Z"), s("2026-12-08T10:00:00Z"));
  return { db, env };
}

test("hora e período de uso vêm dos horários da página", () => {
  assert.equal(hora(s("2026-12-08T22:00:00Z")), "19h");
  assert.equal(hora(s("2026-12-08T16:30:00Z")), "13h30");
  const futuro = { resgate_em: s("2026-12-08T22:00:00Z"), inicio: s("2026-12-09T03:00:00Z"), fim: s("2026-12-09T12:00:00Z") };
  assert.equal(linhaDoUso(futuro), "🛍 Uso das 00h de 09/12 às 09h");
  const relampago = { resgate_em: s("2026-12-08T16:00:00Z"), inicio: s("2026-12-08T16:00:00Z"), fim: s("2026-12-08T18:00:00Z") };
  assert.equal(linhaDoUso(relampago), "🛍 Vale das 13h às 15h");
});

test("lembrete traz valor, mínimo, limite e horários; esgotado vira aviso", () => {
  const c = { titulo: "15% OFF", categoria: "PERFUMES", minimo: "Compra mínima R$ 129", limite: "Limite de desconto R$ 30",
    resgate_em: s("2026-12-08T16:00:00Z"), inicio: s("2026-12-08T16:00:00Z"), fim: s("2026-12-08T18:00:00Z") };
  const texto = textoDoLembrete(c);
  assert.match(texto, /CUPOM DO 12\.12 ÀS 13H · MERCADO LIVRE/);
  assert.match(texto, /15% OFF em perfumes/);
  assert.match(texto, /Compra mínima R\$ 129/);
  assert.match(texto, /Limite de desconto R\$ 30/);
  assert.match(texto, /Resgate a partir das 13h/);
  assert.match(textoDoLembrete(c, s("2026-12-08T16:07:00Z")), /Esgotou às 13h07/);
  // Depois do 12/12, "de Natal".
  assert.match(textoDoLembrete({ ...c, resgate_em: s("2026-12-14T16:00:00Z") }), /CUPOM DE NATAL ÀS 13H/);
});

test("agenda às 8h, lembrete 5 min antes, liberou na hora e esgotou no lembrete", async () => {
  const { db, env } = await preparar();
  const { chamadas, fetchImpl } = telegramFalso();

  await runCampanha(env, s("2026-12-08T11:00:00Z"), fetchImpl);           // 08:00
  assert.equal(chamadas.length, 1);
  assert.match(chamadas[0].text, /CUPONS DO 12\.12 HOJE/);
  assert.match(chamadas[0].text, /13h<\/b>: 15% OFF em perfumes · mín\. R\$ 129/);
  assert.match(chamadas[0].text, /19h<\/b>: R\$ 40 OFF em todo o site/);
  assert.equal(chamadas[0].reply_markup.inline_keyboard[0][0].url, "https://canaltabarato.com.br/loja/cupons-natal?c=telegram");
  await runCampanha(env, s("2026-12-08T11:05:00Z"), fetchImpl);
  assert.equal(chamadas.length, 1, "agenda só uma vez por dia");

  await runCampanha(env, s("2026-12-08T15:54:00Z"), fetchImpl);
  assert.equal(chamadas.length, 1, "6 min antes: ainda não");
  await runCampanha(env, s("2026-12-08T15:55:00Z"), fetchImpl);
  assert.equal(chamadas.length, 2);
  assert.equal(chamadas[1].chat_id, "@CanalTaBaratoCupons", "cupom de categoria: só no canal de cupons");
  assert.match(chamadas[1].text, /CUPOM DO 12\.12 ÀS 13H/);
  const lembrete = 102;
  await runCampanha(env, s("2026-12-08T15:56:00Z"), fetchImpl);
  assert.equal(chamadas.length, 2, "lembrete não repete");

  await runCampanha(env, s("2026-12-08T16:00:00Z"), fetchImpl);
  assert.equal(chamadas.length, 3);
  assert.match(chamadas[2].text, /LIBEROU AGORA · 15% OFF EM PERFUMES/);
  assert.equal(chamadas[2].reply_to_message_id, lembrete);

  // A extensão viu sem orçamento às 13h07: o lembrete ganha "Esgotou às 13h07".
  db.banco.prepare("UPDATE ml_campanha SET status='NO_BUDGET',esgotado_em=? WHERE id='222'").run(s("2026-12-08T16:07:00Z"));
  await runCampanha(env, s("2026-12-08T16:08:00Z"), fetchImpl);
  assert.equal(chamadas.length, 4);
  assert.equal(chamadas[3].metodo, "editMessageText");
  assert.equal(chamadas[3].message_id, lembrete);
  assert.match(chamadas[3].text, /Esgotou às 13h07/);
  await runCampanha(env, s("2026-12-08T16:09:00Z"), fetchImpl);
  assert.equal(chamadas.length, 4, "esgotou só uma vez");

  // Cupom de todo o site: lembrete também no canal principal.
  await runCampanha(env, s("2026-12-08T21:55:00Z"), fetchImpl);
  const lembretes = chamadas.slice(4);
  assert.deepEqual(lembretes.map((c) => c.chat_id), ["@CanalTaBaratoCupons", "@CanalTaBarato"]);
  assert.match(lembretes[0].text, /Resgate a partir das 19h/);
  assert.match(lembretes[0].text, /Uso das 00h de 09\/12 às 09h/);
});

test("padrão: cupom de todo o site fica só no canal de cupons", async () => {
  const { env } = await preparar(false, false);
  const { chamadas, fetchImpl } = telegramFalso();
  await runCampanha(env, s("2026-12-08T21:55:00Z"), fetchImpl);           // lembrete 19h
  await runCampanha(env, s("2026-12-08T22:00:00Z"), fetchImpl);           // liberou 19h
  assert.ok(chamadas.length >= 2);
  assert.ok(chamadas.every((c) => c.chat_id === "@CanalTaBaratoCupons"));
});

test("cupom já esgotado não ganha lembrete nem liberou", async () => {
  const { db, env } = await preparar();
  const { chamadas, fetchImpl } = telegramFalso();
  db.banco.exec("UPDATE ml_campanha SET status='NO_BUDGET' WHERE id='222'");
  await runCampanha(env, s("2026-12-08T15:55:00Z"), fetchImpl);
  await runCampanha(env, s("2026-12-08T16:00:00Z"), fetchImpl);
  assert.equal(chamadas.length, 0);
});

test("radar dos canais de origem não repete horário coberto pela extensão", async () => {
  const { db } = await preparar();
  assert.equal(await campanhaCobreHorario(db, s("2026-12-08T22:00:00Z")), true);
  assert.equal(await campanhaCobreHorario(db, s("2026-12-08T12:00:00Z")), false);
});

test("avisa o admin se a extensão parar de ler a página (no máximo a cada 6 h)", async () => {
  const { env } = await preparar(true);
  const { chamadas, fetchImpl } = telegramFalso();
  await runCampanha(env, s("2026-12-08T11:50:00Z"), fetchImpl);   // leu às 10:00Z: 1h50, ainda não
  assert.equal(chamadas.filter((c) => c.chat_id === "1").length, 0);
  await runCampanha(env, s("2026-12-08T12:10:00Z"), fetchImpl);
  const avisos = chamadas.filter((c) => c.chat_id === "1");
  assert.equal(avisos.length, 1);
  assert.match(avisos[0].text, /não lê a página há 2 h/);
  await runCampanha(env, s("2026-12-08T13:00:00Z"), fetchImpl);
  assert.equal(chamadas.filter((c) => c.chat_id === "1").length, 1);
});

test("cupom resgatado antes: JÁ PODE USAR na hora do uso, respondendo ao lembrete", async () => {
  const { env } = await preparar();
  const { chamadas, fetchImpl } = telegramFalso();
  await runCampanha(env, s("2026-12-08T21:55:00Z"), fetchImpl);          // lembrete 19h (cupons + principal)
  const [lembrete, principal] = [101, 102];
  await runCampanha(env, s("2026-12-08T22:00:00Z"), fetchImpl);          // LIBEROU
  assert.equal(chamadas.length, 3);
  await runCampanha(env, s("2026-12-09T02:59:00Z"), fetchImpl);
  assert.equal(chamadas.length, 3, "antes das 00h: nada");
  await runCampanha(env, s("2026-12-09T03:00:00Z"), fetchImpl);          // 00h
  const usos = chamadas.slice(3);
  assert.deepEqual(usos.map((c) => [c.chat_id, c.reply_to_message_id]),
    [["@CanalTaBaratoCupons", lembrete], ["@CanalTaBarato", principal]]);
  assert.match(usos[0].text, /JÁ PODE USAR · R\$ 40 OFF EM TODO O SITE/);
  assert.match(usos[0].text, /Quem resgatou já pode usar até as 09h\./);
  assert.match(usos[0].text, /Compra mínima R\$ 199/);
  assert.equal(usos[0].reply_markup.inline_keyboard[0][0].url, "https://canaltabarato.com.br/loja/cupons-natal?c=telegram");
  await runCampanha(env, s("2026-12-09T03:01:00Z"), fetchImpl);
  assert.equal(chamadas.length, 5, "uma vez só");
});

test("JÁ PODE USAR mesmo com o resgate esgotado; sem aviso antes, não posta", async () => {
  const { db, env } = await preparar();
  const { chamadas, fetchImpl } = telegramFalso();
  await runCampanha(env, s("2026-12-08T21:55:00Z"), fetchImpl);
  await runCampanha(env, s("2026-12-08T22:00:00Z"), fetchImpl);
  db.banco.prepare("UPDATE ml_campanha SET status='NO_BUDGET',esgotado_em=? WHERE id='111'").run(s("2026-12-08T22:04:00Z"));
  await runCampanha(env, s("2026-12-08T22:05:00Z"), fetchImpl);          // edita os lembretes: esgotou
  const antes = chamadas.length;
  await runCampanha(env, s("2026-12-09T03:00:00Z"), fetchImpl);
  const uso = chamadas.slice(antes)[0];
  assert.match(uso.text, /O resgate esgotou às 19h04, mas quem pegou o cupom já pode usar até as 09h/);

  // Cupom que a extensão só viu depois do resgate (sem lembrete nem liberou): sem aviso de uso.
  const outro = await preparar();
  const t2 = telegramFalso();
  outro.db.banco.exec("UPDATE ml_campanha SET liberado=1");
  await runCampanha(outro.env, s("2026-12-09T03:00:00Z"), t2.fetchImpl);
  assert.equal(t2.chamadas.length, 0);
});

test("LIBEROU diz AGORA na hora e a hora quando sai atrasado ou esgota", () => {
  const c = { titulo: "R$ 100 OFF", categoria: "TODO O SITE", minimo: "Compra mínima R$ 999",
    resgate_em: s("2026-12-08T15:00:00Z"), inicio: s("2026-12-08T15:00:00Z"), fim: s("2026-12-08T16:00:00Z") };
  assert.match(textoDoLiberou(c, { agora: s("2026-12-08T15:04:00Z") }), /LIBEROU AGORA · R\$ 100 OFF EM TODO O SITE/);
  const atrasado = textoDoLiberou(c, { agora: s("2026-12-08T15:06:00Z") });
  assert.match(atrasado, /LIBEROU ÀS 12H · R\$ 100 OFF/);
  assert.match(atrasado, /Resgate antes que acabe/);
  const esgotado = textoDoLiberou(c, { esgotadoEm: s("2026-12-08T15:20:00Z") });
  assert.match(esgotado, /LIBEROU ÀS 12H/);
  assert.match(esgotado, /Esgotou às 12h20/);
  assert.doesNotMatch(esgotado, /Resgate antes que acabe/);
});

test("todo o site sem lembrete: LIBEROU também no principal; esgotou edita o LIBEROU nos dois", async () => {
  const { db, env } = await preparar();
  // Apareceu na página às 12h02, depois da hora do lembrete (11h55).
  db.banco.prepare(`INSERT INTO ml_campanha(id,titulo,categoria,minimo,limite,min_valor,status,resgate_em,inicio,fim,visto_em)
    VALUES(?,?,?,?,?,?,?,?,?,?,?)`).run("333", "R$ 100 OFF", "TODO O SITE", "Compra mínima R$ 999", null, 999, "AVAILABLE",
    s("2026-12-08T15:00:00Z"), s("2026-12-08T15:00:00Z"), s("2026-12-08T16:00:00Z"), s("2026-12-08T15:02:00Z"));
  const t = telegramFalso();
  await runCampanha(env, s("2026-12-08T15:06:00Z"), t.fetchImpl);
  const liberous = t.chamadas.filter((c) => c.metodo === "sendMessage" && /LIBEROU/.test(c.text));
  assert.deepEqual(liberous.map((c) => c.chat_id), ["@CanalTaBaratoCupons", "@CanalTaBarato"]);
  assert.match(liberous[0].text, /LIBEROU ÀS 12H/);
  assert.equal(liberous[0].reply_to_message_id, undefined);
  assert.match(liberous[1].reply_markup.inline_keyboard[0][0].url, /\/loja\/cupons-natal\?c=telegram$/);
  const linha = { ...db.banco.prepare("SELECT liberou_msg,principal_liberou FROM ml_campanha WHERE id='333'").get() };
  assert.ok(linha.liberou_msg > 0 && linha.principal_liberou > 0);
  // Esgotou às 12h20: os dois LIBEROU ganham a marca.
  db.banco.prepare("UPDATE ml_campanha SET status='NO_BUDGET',esgotado_em=? WHERE id='333'").run(s("2026-12-08T15:20:00Z"));
  const t2 = telegramFalso();
  await runCampanha(env, s("2026-12-08T15:21:00Z"), t2.fetchImpl);
  const edicoes = t2.chamadas.filter((c) => c.metodo === "editMessageText");
  assert.deepEqual(edicoes.map((c) => [c.chat_id, c.message_id]),
    [["@CanalTaBaratoCupons", linha.liberou_msg], ["@CanalTaBarato", linha.principal_liberou]]);
  assert.ok(edicoes.every((c) => /Esgotou às 12h20/.test(c.text) && /LIBEROU ÀS 12H/.test(c.text)));
});

test("todo o site com lembrete no principal: LIBEROU fica só no canal de cupons", async () => {
  const { env } = await preparar();
  const t = telegramFalso();
  await runCampanha(env, s("2026-12-08T21:56:00Z"), t.fetchImpl);   // lembrete das 19h
  await runCampanha(env, s("2026-12-08T22:00:00Z"), t.fetchImpl);   // liberou
  const liberous = t.chamadas.filter((c) => c.metodo === "sendMessage" && /LIBEROU/.test(c.text));
  assert.deepEqual(liberous.map((c) => c.chat_id), ["@CanalTaBaratoCupons"]);
  assert.match(liberous[0].text, /LIBEROU AGORA/);
});

test("JÁ PODE USAR no principal responde ao LIBEROU quando não houve lembrete lá", async () => {
  const { db, env } = await preparar();
  db.banco.prepare("UPDATE ml_campanha SET lembrete_msg=-1,principal_msg=NULL,liberado=1,liberou_msg=50,principal_liberou=60 WHERE id='111'").run();
  const t = telegramFalso();
  await runCampanha(env, s("2026-12-09T03:01:00Z"), t.fetchImpl);
  const usos = t.chamadas.filter((c) => c.metodo === "sendMessage" && /JÁ PODE USAR/.test(c.text));
  assert.deepEqual(usos.map((c) => [c.chat_id, c.reply_to_message_id]), [["@CanalTaBaratoCupons", 50], ["@CanalTaBarato", 60]]);
});
