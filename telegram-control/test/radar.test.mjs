import assert from "node:assert/strict";
import test from "node:test";
import { apagarCupomDoRadar, botoesDoPost, desescapar, formatarRegra, textoDoPost, codigosDoTexto, lojaDoTexto, mensagensDaPagina, radarAtivo, regraDoCupom, runRadarCupons } from "../src/radar.js";

const msg = (texto, iso) => `<div class="tgme_widget_message_text js-message_text" dir="auto">${texto}</div><div><time datetime="${iso}"></time></div>`;

test("radar: lê códigos, loja e regra no formato do canal", () => {
  assert.deepEqual(codigosDoTexto("🎟️ VALEHOJE R$300 OFF acima de R$2299 🎟️ CHEGOUOFF 10% OFF"), ["VALEHOJE", "CHEGOUOFF"]);
  assert.deepEqual(codigosDoTexto("CUPONS!! MERCADO LIVRE Usa logoooooo"), []);
  assert.deepEqual(codigosDoTexto("use o cupom BLACK20 acima de R$ 99"), ["BLACK20"]);
  assert.equal(lojaDoTexto("CUPOM MERCADO LIVRE").slug, "mercadolivre");
  assert.equal(lojaDoTexto("cupom na magalu"), null);
  assert.equal(regraDoCupom("🎟️ VALEHOJE R$300 OFF acima de R$2299 🎟️ CHEGOUOFF", "VALEHOJE"), "R$300 OFF acima de R$2299");
  const pagina = msg("Shopee: use o cupom <b>BLACK20</b>", "2026-11-27T15:00:00+00:00");
  assert.deepEqual(mensagensDaPagina(pagina), [{ texto: "Shopee: use o cupom BLACK20", linhas: ["Shopee: use o cupom BLACK20"], momento: Date.parse("2026-11-27T15:00:00Z") / 1000 }]);
  assert.equal(radarAtivo(Date.parse("2026-11-27T13:00:00Z")), true);    // 10:00
  assert.equal(radarAtivo(Date.parse("2026-11-27T05:00:00Z")), false);   // 02:00
  assert.deepEqual(botoesDoPost({ codigo: "BLACK20", loja: "Shopee", slug: "shopee" }).inline_keyboard,
    [[{ text: "📋 Copiar código", copy_text: { text: "BLACK20" } }], [{ text: "🛒 Ativar na Shopee", url: "https://canaltabarato.com.br/loja/shopee?c=telegram" }],
      [{ text: "👍 Funcionou", callback_data: "cv:1:radar_shopee_BLACK20" }, { text: "👎 Não funcionou", callback_data: "cv:0:radar_shopee_BLACK20" }]]);
  assert.equal(botoesDoPost({ codigo: "X1234", loja: "Shopee", slug: "shopee", linkSlug: "cupons-shopee" }).inline_keyboard[1][0].url,
    "https://canaltabarato.com.br/loja/cupons-shopee?c=telegram");
});

function fakeDb() {
  const radar = new Map(), coupons = new Map(), horarios = new Map(), sqls = [];
  const prepare = (sql) => ({
    args: [], bind(...a) { this.args = a; return this; },
    async run() {
      sqls.push(sql);
      if (sql.startsWith("INSERT OR IGNORE INTO radar_cupons")) { const [chave, loja, codigo, canal, regra] = this.args; if (!radar.has(chave)) radar.set(chave, { chave, loja, codigo, canal, regra, visto_em: this.args[5], status: "novo" }); }
      if (sql.startsWith("UPDATE radar_cupons SET status='publicado'")) Object.assign(radar.get(this.args.at(-1)), { status: "publicado", mensagem_canal: this.args[0], cupom_id: this.args[1], link_slug: this.args[2], regra_v: 3, nota: this.args[3], ultimo_visto: this.args[4], regra_unica: this.args[5] });
      if (sql.startsWith("UPDATE radar_cupons SET status='encerrado'")) radar.get(this.args[0]).status = "encerrado";
      if (sql.startsWith("UPDATE radar_cupons SET status='apagado'")) radar.get(this.args[0]).status = "apagado";
      if (sql.startsWith("UPDATE radar_cupons SET regra=?,nota=?,regra_unica=?")) Object.assign(radar.get(this.args[3]), { regra: this.args[0], nota: this.args[1], regra_unica: this.args[2] });
      if (sql.includes("INSERT INTO coupons")) coupons.set(this.args[0], { id: this.args[0], code: this.args[2], expires_at: this.args[7] });
      if (sql.startsWith("UPDATE coupons SET expires_at")) coupons.get(this.args[2]).expires_at = this.args[1];
      if (sql.startsWith("DELETE FROM radar_cupons") && radar.get(this.args[0])?.status === "novo") radar.delete(this.args[0]);
      if (sql.startsWith("DELETE FROM coupons")) coupons.delete(this.args[0]);
      if (sql.startsWith("INSERT OR IGNORE INTO radar_horarios")) { const [chave, loja, slug, alvo] = this.args; if (!horarios.has(chave)) horarios.set(chave, { chave, loja, slug, alvo, aviso: null, liberado: 0 }); }
      if (sql.startsWith("UPDATE radar_horarios SET aviso")) horarios.get(this.args[1]).aviso = this.args[0];
      if (sql.startsWith("UPDATE radar_horarios SET liberado")) horarios.get(this.args[0]).liberado = 1;
      return {};
    },
    async first() {
      if (sql.includes("FROM store_links")) return this.args[0] === "cupons-shopee" ? { destination: "https://s.shopee.com.br/cupons" } : null;
      if (sql.includes("FROM radar_cupons WHERE chave=?")) return radar.get(this.args[0]) || null;
      return null;
    },
    async all() {
      if (sql.includes("FROM radar_horarios") && sql.includes("aviso IS NULL")) return { results: [...horarios.values()].filter((h) => !h.liberado && h.aviso === null && h.alvo > this.args[0] && h.alvo <= this.args[1]) };
      if (sql.includes("FROM radar_horarios")) return { results: [...horarios.values()].filter((h) => !h.liberado && h.alvo <= this.args[0]) };
      if (sql.includes("WHERE chave IN")) return { results: this.args.filter((c) => radar.has(c)).map((chave) => ({ ...radar.get(chave) })) };
      if (sql.includes("COALESCE(ultimo_visto,visto_em)<?")) return { results: [...radar.values()].filter((r) => r.status === "publicado" && (r.ultimo_visto || r.visto_em) < this.args[0]) };
      if (sql.includes("link_slug IS NULL")) return { results: [...radar.values()].filter((r) => r.status === "publicado" && (!String(r.link_slug || "").startsWith("cupons-") || !r.regra_v)) };
      if (sql.includes("status='publicado'")) return { results: [...radar.values()].filter((r) => r.status === "publicado") };
      return { results: [] };
    },
  });
  return { radar, coupons, horarios, sqls, prepare };
}

function fakeFetch(paginas) {
  const telegram = [];
  let i = 0;
  const impl = async (url, init) => {
    const u = String(url);
    if (u.startsWith("https://t.me/s/")) return new Response(paginas[Math.min(i++, paginas.length - 1)]);
    if (u.includes("api.telegram.org")) { const metodo = u.split("/").pop(); telegram.push([metodo, JSON.parse(init.body)]); return Response.json({ ok: true, result: { message_id: 40 + telegram.length } }); }
    throw new Error(`inesperado ${u}`);
  };
  return { impl, telegram };
}

test("radar: publica sozinho os códigos novos de Shopee, Amazon e Mercado Livre, sem repetir", async () => {
  const db = fakeDb();
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "999", RADAR_CUPONS_CANAIS: "sddescontos", RADAR_PRINCIPAL_POR_DIA: "12" };
  const pagina = msg("🚨 CUPOM SHOPEE: 🎟️ BLACK20 R$20 OFF acima de R$99", "2026-11-27T15:58:00+00:00")
    + msg("Magalu cupom: MAGA99", "2026-11-27T15:59:00+00:00")
    + msg("Cupom Shopee antigo: VELHO10", "2026-11-27T05:00:00+00:00");
  const { impl, telegram } = fakeFetch([pagina]);
  const quando = { scheduledTime: Date.parse("2026-11-27T16:00:00Z") };   // 13:00, minuto par
  assert.deepEqual(await runRadarCupons(quando, env, impl), { publicados: 1, encerrados: 0 });
  assert.deepEqual(await runRadarCupons({ scheduledTime: Date.parse("2026-11-27T16:02:00Z") }, env, impl), { publicados: 0, encerrados: 0 });
  // Agora roda todo minuto; página igual à anterior não toca no banco.
  const leituras = telegram.length;
  assert.deepEqual(await runRadarCupons({ scheduledTime: Date.parse("2026-11-27T16:01:00Z") }, env, impl), { publicados: 0, encerrados: 0 });
  assert.equal(telegram.length, leituras);
  const [post, copia, aviso] = telegram;
  assert.equal(post[0], "sendPhoto");
  // Cópia no canal principal (onde está o público), com os mesmos botões.
  assert.equal(copia[1].chat_id, "@CanalTaBarato");
  assert.equal(copia[1].caption, post[1].caption);
  assert.equal(post[1].photo, "https://canaltabarato.com.br/img/cupom-shopee.jpg");
  assert.equal(post[1].chat_id, "@CanalTaBaratoCupons");
  assert.match(post[1].caption, /<code>BLACK20<\/code>/);
  assert.match(post[1].caption, /💸 R\$ 20 OFF\n🛒 Compra mínima R\$ 99/);
  assert.equal(aviso[1].chat_id, "999");
  assert.equal(aviso[1].reply_markup.inline_keyboard[0][0].callback_data, "rc:del:shopee:BLACK20");
  assert.equal(db.coupons.get("radar_shopee_BLACK20").code, "BLACK20");
  assert.equal(post[1].reply_markup.inline_keyboard[1][0].url, "https://canaltabarato.com.br/loja/cupons-shopee?c=telegram");
});

test("radar: quando o canal diz que esgotou, o post é apagado do canal; o botão Apagar tira tudo", async () => {
  const db = fakeDb();
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "999", RADAR_CUPONS_CANAIS: "sddescontos", RADAR_PRINCIPAL_POR_DIA: "12" };
  const p1 = msg("CUPOM SHOPEE 🎟️ BLACK20 R$20 OFF", "2026-11-27T15:58:00+00:00");
  const p2 = p1 + msg("BLACK20 ESGOTOU 😭", "2026-11-27T16:03:00+00:00");
  const { impl, telegram } = fakeFetch([p1, p2]);
  await runRadarCupons({ scheduledTime: Date.parse("2026-11-27T16:00:00Z") }, env, impl);
  const r = await runRadarCupons({ scheduledTime: Date.parse("2026-11-27T16:04:00Z") }, env, impl);
  assert.equal(r.encerrados, 1);
  // Post com menos de 48 h: some do canal, sem virar "❌ CUPOM ENCERRADO".
  assert.ok(telegram.some(([m]) => m === "deleteMessage"));
  assert.ok(!telegram.some(([m, c]) => /CUPOM ENCERRADO/.test(c?.caption || c?.text || "")));
  assert.equal(db.radar.get("shopee:BLACK20").status, "encerrado");
  assert.ok(db.coupons.get("radar_shopee_BLACK20").expires_at <= Date.parse("2026-11-27T16:04:00Z") / 1000);
  assert.equal(await apagarCupomDoRadar(env, "shopee:BLACK20", impl), true);
  assert.ok(telegram.some(([m]) => m === "deleteMessage"));
  assert.equal(db.coupons.has("radar_shopee_BLACK20"), false);
  assert.equal(await apagarCupomDoRadar(env, "x:y", impl), false);
});

test("radar: cópia no canal principal respeita o teto do dia e some junto quando o cupom acaba", async () => {
  const db = fakeDb();
  let copiadosHoje = 0;
  const prepare = db.prepare;
  db.prepare = (sql) => {
    const p = prepare(sql);
    if (sql.includes("COUNT(*) AS n FROM radar_cupons WHERE principal_em")) p.first = async () => ({ n: copiadosHoje });
    if (sql.startsWith("UPDATE radar_cupons SET mensagem_principal")) {
      p.run = async function () { Object.assign(db.radar.get(this.args[2]), { mensagem_principal: this.args[0], principal_em: this.args[1] }); copiadosHoje += 1; return {}; };
    }
    return p;
  };
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "999", RADAR_CUPONS_CANAIS: "sddescontos", RADAR_PRINCIPAL_POR_DIA: "1" };
  const p1 = msg("CUPOM SHOPEE 🎟️ BLACK20 R$20 OFF", "2026-11-27T15:58:00+00:00")
    + msg("CUPOM AMAZON 🎟️ PRIME30 R$30 OFF", "2026-11-27T15:58:30+00:00");
  const p2 = p1 + msg("BLACK20 ESGOTOU 😭", "2026-11-27T16:03:00+00:00");
  const { impl, telegram } = fakeFetch([p1, p2]);
  await runRadarCupons({ scheduledTime: Date.parse("2026-11-27T16:00:00Z") }, env, impl);
  const noPrincipal = telegram.filter(([m, c]) => m === "sendPhoto" && c.chat_id === "@CanalTaBarato");
  assert.equal(noPrincipal.length, 1);   // teto de 1 por dia
  await runRadarCupons({ scheduledTime: Date.parse("2026-11-27T16:04:00Z") }, env, impl);
  const apagados = telegram.filter(([m]) => m === "deleteMessage").map(([, c]) => c.chat_id);
  assert.ok(db.radar.get("shopee:BLACK20").mensagem_principal);
  assert.ok(apagados.includes("@CanalTaBarato"));
  assert.ok(apagados.includes("@CanalTaBaratoCupons"));
});

test("radar: R$ codificado na página vira R$ no post (sem quebrar o HTML)", () => {
  assert.equal(desescapar("R&#036;300 OFF &#33;&#33; &amp; &#x24;5"), "R$300 OFF !! & $5");
  const texto = textoDoPost({ loja: "Mercado Livre", codigo: "VALEHOJE", regra: formatarRegra("R&#036;300 OFF acima de R&#036;2299 <b>") });
  assert.match(texto, /CUPOM DISPONÍVEL · MERCADO LIVRE<\/b>\n\n🔑 Código: <code>VALEHOJE<\/code>\n💸 R\$ 300 OFF\n🛒 Compra mínima R\$ 2\.299/);
});

test("radar: desconto, compra mínima e máximo em formato fixo", () => {
  assert.equal(formatarRegra("200 de 799 RÁPIDOOOOO&#33;&#33;"), "R$ 200 OFF · compra mínima R$ 799");
  assert.equal(formatarRegra("15% acima de 79 máx 60"), "15% OFF · compra mínima R$ 79 · máximo R$ 60");
  assert.equal(formatarRegra("12% OFF acima de R&#036;599 máx R&#036;300 em Tech"), "12% OFF · compra mínima R$ 599 · máximo R$ 300");
  assert.equal(formatarRegra("30% OFF acima de R$299,90"), "30% OFF · compra mínima R$ 299,90");
  assert.equal(formatarRegra("15% OFF máx R$1.000"), "15% OFF · máximo R$ 1.000");
  assert.equal(formatarRegra("150 OFF em 1 unidade"), "R$ 150 OFF");
  assert.equal(formatarRegra("CORRE logo"), "");
});

test("radar: post publicado com o atalho da loja (perfil) é refeito quando a página de cupons aparece", async () => {
  const db = fakeDb();
  db.radar.set("mercadolivre:VALEHOJE", { chave: "mercadolivre:VALEHOJE", loja: "Mercado Livre", codigo: "VALEHOJE", status: "publicado",
    mensagem_canal: 11, regra: "R$ 300 OFF", link_slug: "mercadolivre", regra_v: 2 });
  const base = db.prepare;
  db.prepare = (sql) => {
    const st = base(sql);
    if (sql.includes("FROM store_links")) st.first = async function () { return this.args[0] === "cupons-mercadolivre" ? { destination: "https://www.mercadolivre.com.br/cupons?matt_tool=1" } : null; };
    if (sql.startsWith("UPDATE radar_cupons SET regra=")) st.run = async function () { Object.assign(db.radar.get(this.args[2]), { link_slug: this.args[1], regra_v: 2 }); return {}; };
    return st;
  };
  const { impl, telegram } = fakeFetch([""]);
  await runRadarCupons({ scheduledTime: Date.parse("2026-11-28T03:00:00Z") }, { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "1" }, impl);
  const edicao = telegram.find(([m]) => m === "editMessageCaption");
  assert.equal(edicao[1].reply_markup.inline_keyboard[1][0].url, "https://canaltabarato.com.br/loja/cupons-mercadolivre?c=telegram");
  assert.equal(db.radar.get("mercadolivre:VALEHOJE").link_slug, "cupons-mercadolivre");
});

test("radar: formato do @baixouprecofcupons (regra antes do código) e aviso do cartão", async () => {
  const db = fakeDb();
  const pagina = msg("CUPOM MERCADO LIVRE 💛 🟡 R$200 OFF acima de R$500 🎟 Cupom: BFMP100 🔗 https://mercadolivre.com/sec/x *Válido cartão Mercado Pago", "2026-11-28T15:58:00+00:00")
    + msg("Mercado Livre: use o cupom SOLTO10", "2026-11-28T15:59:00+00:00");   // sem regra: não publica
  const { impl, telegram } = fakeFetch([pagina]);
  const r = await runRadarCupons({ scheduledTime: Date.parse("2026-11-28T16:00:00Z") },
    { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "1", RADAR_CUPONS_CANAIS: "baixouprecofcupons" }, impl);
  assert.equal(r.publicados, 1);
  const post = telegram.find(([m, c]) => m === "sendPhoto" && c.chat_id === "@CanalTaBaratoCupons");
  assert.match(post[1].caption, /🔑 Código: <code>BFMP100<\/code>\n💸 R\$ 200 OFF\n🛒 Compra mínima R\$ 500\n💳 Só no cartão Mercado Pago/);
  assert.equal(db.radar.has("mercadolivre:SOLTO10"), false);
});

test("radar: cupom que some do canal de origem por 12 h vira encerrado (post de mais de 47 h é editado)", async () => {
  const db = fakeDb();
  db.radar.set("shopee:VELHO20", { chave: "shopee:VELHO20", loja: "Shopee", codigo: "VELHO20", status: "publicado", mensagem_canal: 9,
    visto_em: Date.parse("2026-11-26T01:00:00Z") / 1000, ultimo_visto: Date.parse("2026-11-28T02:00:00Z") / 1000, link_slug: "cupons-shopee", regra_v: 3 });
  const { impl, telegram } = fakeFetch([""]);
  const r = await runRadarCupons({ scheduledTime: Date.parse("2026-11-28T16:00:00Z") }, { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "1" }, impl);
  assert.equal(r.encerrados, 1);
  assert.equal(db.radar.get("shopee:VELHO20").status, "encerrado");
  assert.ok(telegram.some(([m, c]) => m === "editMessageCaption" && /CUPOM ENCERRADO/.test(c.caption)));
});

test("radar: regra de mensagem com um código só corrige o cupom tirado de uma lista", async () => {
  const db = fakeDb();
  db.radar.set("mercadolivre:BFMP100", { chave: "mercadolivre:BFMP100", loja: "Mercado Livre", codigo: "BFMP100", status: "publicado",
    regra: "R$ 1.200 OFF · compra mínima R$ 4.000", mensagem_canal: 20, link_slug: "cupons-mercadolivre", regra_v: 3, regra_unica: 0,
    visto_em: Date.parse("2026-11-28T01:00:00Z") / 1000, ultimo_visto: Date.parse("2026-11-28T15:00:00Z") / 1000 });
  const pagina = msg("CUPOM MERCADO LIVRE 💛 🟡 R$200 OFF acima de R$500 🎟 Cupom: BFMP100 *Válido cartão Mercado Pago", "2026-11-28T01:30:00+00:00");
  const { impl, telegram } = fakeFetch([pagina, pagina]);
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "1", RADAR_CUPONS_CANAIS: "baixouprecofcupons" };
  await runRadarCupons({ scheduledTime: Date.parse("2026-11-28T16:00:00Z") }, env, impl);
  const linha = db.radar.get("mercadolivre:BFMP100");
  assert.equal(linha.regra, "R$ 200 OFF · compra mínima R$ 500");
  assert.equal(linha.regra_unica, 1);
  const edicao = telegram.find(([m]) => m === "editMessageCaption");
  assert.match(edicao[1].caption, /💸 R\$ 200 OFF\n🛒 Compra mínima R\$ 500\n💳 Só no cartão Mercado Pago/);
  // Já corrigido: não edita de novo.
  const antes = telegram.length;
  await runRadarCupons({ scheduledTime: Date.parse("2026-11-28T16:02:00Z") }, env, impl);
  assert.equal(telegram.filter(([m]) => m === "editMessageCaption").length, telegram.slice(0, antes).filter(([m]) => m === "editMessageCaption").length);
});

import { horarioDoCupom, textoDoHorario } from "../src/radar.js";

test("radar: cupom com hora marcada (\"Pra resgatar às 13h\") vira lembrete e depois LIBEROU", () => {
  const dozeBrt = Date.parse("2026-12-05T15:00:00Z") / 1000;            // 12:00 em Brasília
  assert.equal(horarioDoCupom("🚨 SAINDO!! CUPOM MERCADO LIVRE\nPra resgatar às 13h.", dozeBrt),
    Date.parse("2026-12-05T16:00:00Z") / 1000);
  // "às 00h" dito às 23h é a meia-noite seguinte.
  const vinteTres = Date.parse("2026-12-06T02:00:00Z") / 1000;
  assert.equal(horarioDoCupom("Resgate liberado às 00h", vinteTres), Date.parse("2026-12-06T03:00:00Z") / 1000);
  assert.equal(horarioDoCupom("Cupom MELI10 15% OFF", dozeBrt), null);
  assert.equal(horarioDoCupom("CUPOM 12.12\nResgate AGORA e use às 00h!! ⏰️", vinteTres), null);
  assert.equal(horarioDoCupom("Resgate e use às 00h", vinteTres), null);
  const texto = textoDoHorario({ nome: "Mercado Livre", slug: "mercadolivre" }, Date.parse("2026-12-05T16:00:00Z") / 1000);
  assert.match(texto, /CUPOM DO MERCADO LIVRE ÀS 13H/);
  assert.match(texto, /#MercadoLivre/);
});


test("radar: cupom com hora marcada só ganha lembrete 5 min antes e LIBEROU na hora", async () => {
  const db = fakeDb();
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", RADAR_CUPONS_CANAIS: "sddescontos" };
  const pagina = msg("🚨🚨 SAINDO!! CUPOM MERCADO LIVRE 🎟️ Pra resgatar às 13h. Entre no app e resgate", "2026-12-05T15:00:00+00:00");
  const { impl, telegram } = fakeFetch([pagina]);
  await runRadarCupons({ scheduledTime: Date.parse("2026-12-05T15:00:00Z") }, env, impl);     // 12:00: só guarda
  assert.equal(telegram.length, 0);
  await runRadarCupons({ scheduledTime: Date.parse("2026-12-05T15:50:00Z") }, env, impl);     // 12:50: ainda não
  assert.equal(telegram.length, 0);
  await runRadarCupons({ scheduledTime: Date.parse("2026-12-05T15:55:00Z") }, env, impl);     // 12:55: lembrete
  assert.equal(telegram.length, 1);
  assert.match(telegram[0][1].text, /CUPOM DO MERCADO LIVRE ÀS 13H/);
  assert.match(telegram[0][1].text, /daqui a 5 minutos/);
  await runRadarCupons({ scheduledTime: Date.parse("2026-12-05T15:56:00Z") }, env, impl);     // não repete
  assert.equal(telegram.length, 1);
  await runRadarCupons({ scheduledTime: Date.parse("2026-12-05T16:00:00Z") }, env, impl);     // 13:00: liberou
  assert.equal(telegram.length, 2);
  assert.match(telegram[1][1].text, /LIBEROU AGORA/);
  assert.equal(telegram[1][1].reply_to_message_id, 41);
});

const CUPOM_NOVO = msg("🚨 CUPOM SHOPEE: 🎟️ BLACK20 R$20 OFF acima de R$99", "2026-11-27T15:58:00+00:00");
const envRadar = (db, canais = "sddescontos") => ({ MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "999", RADAR_CUPONS_CANAIS: canais });
const as = (hora) => ({ scheduledTime: Date.parse(`2026-11-27T${hora}:00Z`) });

test("radar: cupom recusado pelo Telegram é tentado de novo na próxima leitura", async () => {
  const db = fakeDb(), { impl, telegram } = fakeFetch([CUPOM_NOVO]);
  const recusa = async (url, init) => String(url).includes("api.telegram.org")
    ? Response.json({ ok: false, error_code: 429 }, { status: 429 }) : impl(url, init);
  assert.equal((await runRadarCupons(as("16:00"), envRadar(db), recusa)).publicados, 0);
  assert.equal((await runRadarCupons(as("16:10"), envRadar(db), impl)).publicados, 1);
  assert.equal(telegram[0][0], "sendPhoto");
  assert.equal(db.radar.get("shopee:BLACK20").status, "publicado");
});

test("radar: envio sem resposta clara não é repetido (o post pode ter saído)", async () => {
  const db = fakeDb(), { impl, telegram } = fakeFetch([CUPOM_NOVO]);
  const duvida = async (url, init) => {
    if (String(url).endsWith("/sendPhoto")) throw new Error("rede");
    return String(url).includes("api.telegram.org") ? Response.json({ ok: false, error_code: 429 }, { status: 429 }) : impl(url, init);
  };
  await runRadarCupons(as("16:00"), envRadar(db), duvida);
  await runRadarCupons(as("16:10"), envRadar(db), impl);
  assert.equal(telegram.filter(([metodo]) => metodo.startsWith("send")).length, 0);
});

test("radar: canal de origem fora do ar não impede a leitura dos outros", async () => {
  const db = fakeDb(), { impl } = fakeFetch([CUPOM_NOVO]);
  const umFora = async (url, init) => {
    if (String(url) === "https://t.me/s/canalum") throw new Error("rede");
    return impl(url, init);
  };
  assert.equal((await runRadarCupons(as("16:00"), envRadar(db, "canalum,canaldois"), umFora)).publicados, 1);
});

test("radar: falha no aviso LIBEROU fica registrada no log", async () => {
  const db = fakeDb(), linhas = [], original = console.error;
  db.horarios.set("h", { chave: "h", loja: "Shopee", slug: "shopee", alvo: as("16:00").scheduledTime / 1000, aviso: null, liberado: 0 });
  console.error = (linha) => linhas.push(linha);
  try {
    await runRadarCupons(as("16:00"), envRadar(db), async (url) => String(url).includes("api.telegram.org")
      ? Response.json({ ok: false, error_code: 403 }) : new Response(""));
  } finally { console.error = original; }
  assert.ok(linhas.some((linha) => linha.includes("radar_envio_failed") && linha.includes("telegram_sendMessage_403")));
});
