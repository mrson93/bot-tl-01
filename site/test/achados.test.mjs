import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { onRequestPost } from "../functions/api/achados.js";
import { onRequestGet } from "../functions/achados.js";
import { onRequestGet as paginaStories } from "../functions/stories.js";
import { limparLista } from "../functions/_achados.js";

function d1() {
  const banco = new DatabaseSync(":memory:");
  const stmt = (sql) => {
    let args = [];
    return { bind(...a) { args = a; return this; },
      async all() { return { results: banco.prepare(sql).all(...args) }; },
      async run() { banco.prepare(sql).run(...args); return {}; } };
  };
  return { prepare: stmt, async batch(l) { for (const s of l) await s.run(); return []; } };
}

const item = (n, extra = {}) => ({ titulo: `Produto ${n}`, preco: 29.9, antes: 49.9, queda: 40, media_30d: true,
  loja: "Shopee", imagem: "https://down-br.img.susercontent.com/file/x.jpg", link: `https://go.canaltabarato.com.br/a${n}`, ...extra });
const lista = (id, criado, tema = "5 ACHADOS DE CASA ATÉ R$ 50") => ({ id, tema, criado_em: criado, itens: [1, 2, 3, 4, 5].map((n) => item(n)) });
const post = (env, corpo, token = "t") => onRequestPost({ env, request: new Request("https://s/api/achados", {
  method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" }, body: JSON.stringify(corpo) }) });

test("achados: só o bot grava, a página mostra a última lista e as anteriores", async () => {
  const env = { DB: d1(), PUBLISH_TOKEN: "t" };
  assert.equal((await post(env, lista("2026121220-casa50", 1765580400), "x")).status, 401);
  assert.equal((await post(env, { ...lista("2026121220-casa50", 1), itens: [item(1, { link: "https://evil.com/x" })] })).status, 400);
  assert.equal((await post(env, lista("2026121120-quedas", 1765494000, "CAIU DE PREÇO ESTA SEMANA"))).status, 201);
  assert.equal((await post(env, lista("2026121220-casa50", 1765580400))).status, 201);
  const pagina = await (await onRequestGet({ env })).text();
  assert.ok(pagina.indexOf("5 ACHADOS DE CASA") < pagina.indexOf("CAIU DE PREÇO"));
  assert.match(pagina, /href="https:\/\/go\.canaltabarato\.com\.br\/a1"/);
  assert.match(pagina, /1\. Shopee/);
  assert.match(pagina, /média de 30 dias/);
  assert.match(pagina, /Posts anteriores/);
});

test("achados: página vazia antes do primeiro carrossel e lista inválida recusada", async () => {
  const vazio = { prepare: () => ({ bind() { return this; }, all: async () => { throw new Error("no such table: achados"); } }) };
  assert.match(await (await onRequestGet({ env: { DB: vazio } })).text(), /O próximo post sai hoje às 20h/);
  assert.equal(limparLista({ id: "x", tema: "a", itens: [item(1)] }), null);
  assert.equal(limparLista({ ...lista("2026121220-casa50", 1), itens: [item(1, { imagem: "https://evil.com/a.jpg" })] }).itens[0].imagem, "");
});

test("top 5 dos Stories: no topo de /achados e /stories, sem apagar os carrosséis", async () => {
  const env = { DB: d1(), PUBLISH_TOKEN: "t" };
  const agora = Math.floor(Date.now() / 1000);
  assert.equal((await post(env, lista("2026122120-quedas", agora - 7200, "CAIU DE PREÇO"))).status, 201);
  assert.equal((await post(env, lista("2026122212-top5", agora - 3600, "TOP 5 DO DIA"))).status, 201);
  assert.equal((await post(env, lista("2026122219-top5", agora, "TOP 5 DA NOITE"))).status, 201);
  const resposta = await onRequestGet({ env });
  assert.equal(resposta.headers.get("cache-control"), "public, max-age=15");
  const pagina = await resposta.text();
  assert.ok(pagina.indexOf("TOP 5 DA NOITE") < pagina.indexOf("TOP 5 DO DIA"));
  assert.ok(pagina.indexOf("TOP 5 DO DIA") < pagina.indexOf("CAIU DE PREÇO"));
  assert.match(pagina, /href="#top5"/);
  const stories = await (await paginaStories({ env })).text();
  assert.match(stories, /TOP 5 DA NOITE/);
  assert.doesNotMatch(stories, /Nenhum Story ativo|0 ofertas ativas/);
  for (let i = 0; i < 40; i++) await post(env, lista(`20270101${String(i).padStart(2, "0")}-top5`, agora + i, "TOP 5"));
  assert.match(await (await onRequestGet({ env })).text(), /CAIU DE PREÇO/);
});

test("top 5 vencido sai da página; foto da Shopee é aceita", async () => {
  const env = { DB: d1(), PUBLISH_TOKEN: "t" };
  await post(env, lista("2026120112-top5", Math.floor(Date.now() / 1000) - 27 * 3600, "TOP 5 VELHO"));
  assert.doesNotMatch(await (await onRequestGet({ env })).text(), /TOP 5 VELHO/);
  const foto = "https://cf.shopee.com.br/file/br-11134207-x";
  assert.equal(limparLista({ ...lista("2026121220-casa50", 1), itens: [item(1, { imagem: foto })] }).itens[0].imagem, foto);
});
