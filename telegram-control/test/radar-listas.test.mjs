// Leitura de mensagens com vários cupons, cupons sem código e listas grandes,
// com SQLite de verdade no lugar do D1.
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import test from "node:test";
import { _zerarConferencia, apagarCupomDoRadar, cuponsDaMensagem, juntarRegras, mensagensDaPagina, pareceDeVendedor,
  resgatesDaMensagem, runRadarCupons } from "../src/radar.js";

const msg = (texto, hora = "15:58") => `<div class="tgme_widget_message_text js-message_text" dir="auto">${texto.replaceAll("\n", "<br/>")}</div><div><time datetime="2026-12-24T${hora}:00+00:00"></time></div>`;
const ler = (texto) => mensagensDaPagina(msg(texto))[0];
const as = (hora) => ({ scheduledTime: Date.parse(`2026-12-24T${hora}:00Z`) });

function banco() {
  const sql = new DatabaseSync(":memory:");
  sql.exec(`CREATE TABLE coupons(id TEXT PRIMARY KEY,source TEXT,code TEXT,title TEXT,kind TEXT,condition TEXT,destination TEXT,
    active_at INTEGER,expires_at INTEGER,published_at INTEGER,verified_at INTEGER);
    CREATE TABLE store_links(slug TEXT PRIMARY KEY,destination TEXT);
    INSERT INTO store_links VALUES('cupons-shopee','https://s.shopee.com.br/x'),('cupons-mercadolivre','https://www.mercadolivre.com.br/cupons')`);
  const prepare = (q) => { let a = []; return { bind(...x) { a = x; return this; },
    async run() { sql.prepare(q).run(...a); return {}; }, async first() { return sql.prepare(q).get(...a) ?? null; },
    async all() { return { results: sql.prepare(q).all(...a) }; } }; };
  return { sql, prepare };
}

function cenario(paginas, canais = "canalum") {
  _zerarConferencia();
  const db = banco(), enviados = [];
  let id = 40;
  const impl = async (url, init) => {
    const u = String(url);
    if (u.startsWith("https://t.me/s/")) return new Response(paginas[u.split("/").pop()]);
    const corpo = JSON.parse(init.body);
    id += 1;
    enviados.push({ metodo: u.split("/").pop(), id, ...corpo });
    return Response.json({ ok: true, result: { message_id: id } });
  };
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "999", RADAR_CUPONS_CANAIS: canais };
  return { db, enviados, impl, env, noCanal: () => enviados.filter((e) => e.chat_id === "@CanalTaBaratoCupons"),
    rodar: (hora) => runRadarCupons(as(hora), env, impl) };
}

test("vários cupons: regra acima do código", () => {
  const cupons = cuponsDaMensagem(ler("CUPOM MERCADO LIVRE 💛\n\n🟡 10% OFF acima de R$149 (limitado a R$40)\n🎟️ Cupom: IDMELI356\n🔗 https://meli.la/a\n\n🟡 15% OFF acima de R$89 (limitado a R$40)\n🎟️ Cupom: MELIJS\n🔗 https://meli.la/b"));
  assert.deepEqual(cupons.map((c) => [c.codigo, c.regra]), [
    ["IDMELI356", "10% OFF · compra mínima R$ 149 · máximo R$ 40"], ["MELIJS", "15% OFF · compra mínima R$ 89 · máximo R$ 40"]]);
});

test("vários cupons: regra abaixo do código, com a categoria de cada um", () => {
  const cupons = cuponsDaMensagem(ler("CUPONS MERCADO LIVRE\n🎟️ MELI8J\n15% OFF máx R$40 em Moda & Bem-Estar\nNa lista: https://meli.la/a\n🎟️ 7WMELI\n15% OFF máx de R$80 em Móveis\nNa lista: https://meli.la/b"));
  assert.deepEqual(cupons.map((c) => [c.regra, c.nota]), [
    ["15% OFF · máximo R$ 40", "Só em Moda & Bem-Estar"], ["15% OFF · máximo R$ 80", "Só em Móveis"]]);
});

test("vários cupons: na dúvida de quem é o desconto, não inventa", () => {
  const cupons = cuponsDaMensagem(ler("Shopee\n20% OFF\n🎟 AAAA10\n10% OFF\n🎟 BBBB20\n5% OFF"));
  assert.deepEqual(cupons.map((c) => c.regra), ["", ""]);
});

test("dois canais se completam; no desacordo fica a condição mais dura", () => {
  assert.equal(juntarRegras("15% OFF · máximo R$ 40", "15% OFF · compra mínima R$ 1.159,90"), "15% OFF · compra mínima R$ 1.159,90 · máximo R$ 40");
  assert.equal(juntarRegras("R$ 40 OFF · compra mínima R$ 199", "R$ 40 OFF · compra mínima R$ 119"), "R$ 40 OFF · compra mínima R$ 199");
  assert.equal(juntarRegras("10% OFF", "15% OFF"), null);
  assert.equal(pareceDeVendedor("30% OFF · compra mínima R$ 1 · máximo R$ 500"), true);
  assert.equal(pareceDeVendedor("30% OFF · compra mínima R$ 79"), false);
  assert.equal(pareceDeVendedor("30% OFF"), false);
});

test("o mínimo que só o segundo canal informa entra no post já publicado, uma vez", async () => {
  const c = cenario({ canalum: msg("CUPOM MERCADO LIVRE\n🎟️ MELIWE\n10% OFF máx R$40 em Lojas Oficiais"),
    canaldois: msg("CUPOM MERCADO LIVRE\n10% OFF acima de R$89 (limitado a R$40)\n🎟️ Cupom: MELIWE") }, "canalum,canaldois");
  await c.rodar("16:00");
  await c.rodar("16:10");
  const [post, edicao, ...resto] = c.noCanal();
  assert.equal(resto.length, 0);
  assert.equal(edicao.message_id, post.id);
  assert.match(edicao.caption, /10% OFF\n🛒 Compra mínima R\$ 89\n🔝 Desconto máximo R\$ 40\n📌 Só em Lojas Oficiais/);
  assert.match(c.db.sql.prepare("SELECT condition FROM coupons").get().condition, /compra mínima R\$ 89/);
});

test("cupom sem código: só com condição clara e sem confundir com produto", () => {
  const resgates = (texto) => resgatesDaMensagem(ler(texto)).map((r) => [r.regra, r.nota]);
  assert.deepEqual(resgates("CUPOM NA SHOPEE 🧡\n🟠 R$30 OFF acima de R$299\n🟠 R$90 OFF acima de R$899"),
    [["R$ 30 OFF · compra mínima R$ 299", ""], ["R$ 90 OFF · compra mínima R$ 899", ""]]);
  assert.deepEqual(resgates("🚨 CORRE 25% OFF SHOPEE 🚨\n🎟️ 25% OFF limitado a R$20!!!\nCUPOM: RESGATE AQUI\nVálido em itens com entrega full!!"),
    [["25% OFF · máximo R$ 20", "Só em itens com entrega Full"]]);
  for (const texto of ["CUPOM SHOPEE\nCupons até R$100 off\nRESGATE AQUI", "CUPONS SHOPEE\n• R$30 off - APP TODOO",
    "CUPOM SHOPEE 20% OFF limitado R$20\nSó consegue resgatar se clicar no link abaixo", "Cupom Amazon 20% OFF acima de R$50\nFritadeira\n✅ R$ 305",
    "CUPOM MERCADO LIVRE\nR$40 OFF acima de R$199\nResgate o Cupom", "CUPOM MAGALU\nR$40 OFF acima de R$199"]) {
    assert.deepEqual(resgates(texto), [], texto);
  }
});

test("cupons sem código saem num post só, vão ao site como voucher e não repetem no dia", async () => {
  const pagina = msg("CUPOM NA SHOPEE\nR$30 OFF acima de R$299\nR$90 OFF acima de R$899");
  const c = cenario({ canalum: pagina, canaldois: msg("CUPOM SHOPEE resgate\nR$30 OFF acima de R$299", "15:59") }, "canalum,canaldois");
  await c.rodar("16:00");
  await c.rodar("16:10");
  assert.equal(c.noCanal().length, 1);
  assert.match(c.noCanal()[0].caption, /CUPONS PARA RESGATAR · SHOPEE[\s\S]*Não precisa de código/);
  assert.equal(c.noCanal()[0].reply_markup.inline_keyboard.at(-1)[0].url, "https://canaltabarato.com.br/loja/cupons-shopee?c=telegram");
  const site = c.db.sql.prepare("SELECT id,code,title,kind,condition FROM coupons ORDER BY id").all().map((l) => ({ ...l }));
  assert.deepEqual(site[0], { id: "radar_shopee_resgate-30reais-20261224", code: "", title: "R$ 30 OFF", kind: "voucher", condition: "compra mínima R$ 299" });
  assert.equal(site.length, 2);
});

const LISTA = "CUPONS ATIVOS MERCADO LIVRE\n" + ["AAAA10", "BBBB10", "CCCC10", "DDDD10"].map((c, i) => `🟡 ${i + 11}% OFF acima de R$79\n🎟 Cupom: ${c}\n🔗 meli.la/x`).join("\n")
  + "\n🟡 30% OFF acima de R$1 (limite de R$500)\n🎟 Cupom: VENDEDOR30";

test("lista grande vira um post só, sem cupom de vendedor, e é refeita quando um acaba", async () => {
  const paginas = { canalum: msg(LISTA) };
  const c = cenario(paginas);
  assert.equal((await c.rodar("16:00")).publicados, 4);
  const [post] = c.noCanal();
  assert.equal(c.noCanal().length, 1);
  assert.match(post.caption, /<code>AAAA10<\/code>\n💸 11% OFF · compra mínima R\$ 79\n\n🔑 <code>BBBB10<\/code>/);
  assert.doesNotMatch(post.caption, /VENDEDOR30/);
  paginas.canalum += msg("AAAA10 ESGOTOU", "16:05");
  assert.equal((await c.rodar("16:10")).encerrados, 1);
  const edicao = c.noCanal().at(-1);
  assert.equal(edicao.metodo, "editMessageCaption");
  assert.equal(edicao.message_id, post.id);
  assert.doesNotMatch(edicao.caption, /AAAA10/);
  assert.match(edicao.caption, /BBBB10/);
  assert.equal(c.noCanal().some((e) => e.metodo === "deleteMessage"), false);
});

test("lista grande: some do canal quando todos vencem; o botão Apagar tira tudo", async () => {
  const paginas = { canalum: msg(LISTA) };
  const c = cenario(paginas);
  await c.rodar("16:00");
  const aviso = c.enviados.find((e) => e.chat_id === "999");
  const chave = aviso.reply_markup.inline_keyboard[0][0].callback_data.slice("rc:del:".length);
  const outro = cenario({ canalum: msg(LISTA) });
  await outro.rodar("16:00");
  assert.equal(await apagarCupomDoRadar(outro.env, chave, outro.impl), true);
  assert.equal(outro.db.sql.prepare("SELECT COUNT(*) AS n FROM coupons").get().n, 0);
  assert.equal(outro.noCanal().at(-1).metodo, "deleteMessage");
  // 12 h depois da última vez que apareceu.
  paginas.canalum = "";
  await runRadarCupons({ scheduledTime: Date.parse("2026-12-25T07:00:00Z") }, c.env, c.impl);
  assert.equal(c.noCanal().filter((e) => e.metodo === "deleteMessage").length, 1);
});
