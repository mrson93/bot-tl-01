import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { conferirPedido, montarEstado, runControles, VALIDADE_S } from "../src/controles.js";
import { runScheduledTasks } from "../src/index.js";
import { SETTINGS } from "../src/settings.js";

const MODOS = { normal: { label: "Normal", detail: "15 min" }, economico: { label: "Econômico", detail: "30 min" }, pausado: { label: "Pausado", detail: "parado" } };
const AGORA = Date.parse("2026-12-27T18:01:00Z") / 1000;   // minuto 1: não é hora de reler
const VARS = { BOT_MODE: "normal", MAX_POSTS_POR_DIA: "60", SEGREDO_QUALQUER: "xyz", PERCENTUAL_SHOPEE: "30", PERCENTUAL_MERCADOLIVRE: "30", PERCENTUAL_AMAZON: "25", PERCENTUAL_ALIEXPRESS: "15" };

function banco() {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../../site/migrations/0040_controles.sql", import.meta.url), "utf8"));
  return { db, prepare(sql) { let args = []; const s = () => db.prepare(sql); return {
    bind(...a) { args = a; return this; }, async first() { return s().get(...args) ?? null; },
    async run() { return { meta: { changes: Number(s().run(...args).changes) } }; } }; } };
}
function cenario({ itens, antes, vars = VARS, criado = AGORA - 20, quebrarEm = 0, quebrarSempre = false } = {}) {
  const MONITOR_DB = banco(), variaveis = { ...vars }, avisos = [], ritmo = [], auditoria = [];
  if (itens) MONITOR_DB.db.prepare("INSERT INTO controle_pedidos(itens,antes,criado_em) VALUES(?,?,?)").run(JSON.stringify(itens), JSON.stringify(antes), criado);
  let gravacoes = 0;
  const gh = {
    getVariables: async () => ({ ...variaveis }),
    setVariable: async (nome, valor) => { gravacoes += 1; if (gravacoes === quebrarEm || (quebrarSempre && gravacoes >= quebrarEm)) throw new Error("github"); variaveis[nome] = String(valor); },
    recordAudit: async (linhas) => auditoria.push(...linhas), recalcularRitmo: async (m) => ritmo.push(m), avisar: async (t) => avisos.push(t),
  };
  return { env: { MONITOR_DB }, variaveis, avisos, ritmo, auditoria, gh, rodar: (agora = AGORA) => runControles({ MONITOR_DB }, agora, MODOS, gh),
    pedido: () => MONITOR_DB.db.prepare("SELECT estado,erro FROM controle_pedidos ORDER BY id DESC").get(),
    estado: () => JSON.parse(MONITOR_DB.db.prepare("SELECT dados FROM controle_estado").get()?.dados || "null") };
}

test("aplica, registra, avisa no Telegram e atualiza o retrato", async () => {
  const c = cenario({ itens: { MAX_POSTS_POR_DIA: "50", BOT_MODE: "economico" }, antes: { MAX_POSTS_POR_DIA: "60", BOT_MODE: "normal" } });
  assert.equal(await c.rodar(), "feito");
  assert.equal(c.variaveis.MAX_POSTS_POR_DIA, "50"); assert.equal(c.variaveis.BOT_MODE, "economico");
  assert.deepEqual(c.ritmo, ["economico"]); assert.equal(c.pedido().estado, "feito");
  assert.deepEqual(c.auditoria.map((l) => [l.key, l.before, l.after, l.via]), [["MAX_POSTS_POR_DIA", "60", "50", "Painel"], ["BOT_MODE", "normal", "economico", "Painel"]]);
  assert.match(c.avisos[0], /Limite diário de ofertas: 60 → 50/); assert.match(c.avisos[0], /Normal → Econômico/);
  assert.equal(c.estado().modo.valor, "economico");
  assert.equal(await c.rodar(), null, "não aplica duas vezes"); assert.equal(c.avisos.length, 1);
});

test("recusa o que não é ajuste, valor ruim, soma errada e todas as lojas desligadas", () => {
  const erro = (itens, antes) => conferirPedido(itens, antes, VARS, MODOS).erro;
  assert.match(erro({ SEGREDO_QUALQUER: "1" }, { SEGREDO_QUALQUER: "xyz" }), /não permitida/);
  assert.match(erro({ constructor: "1" }, { constructor: "" }), /não permitida/);
  assert.match(erro({ BOT_MODE: "constructor" }, { BOT_MODE: "normal" }), /desconhecido/);
  assert.match(erro({ MAX_POSTS_POR_DIA: "999" }, { MAX_POSTS_POR_DIA: "60" }), /máximo permitido/);
  assert.match(erro({ PERCENTUAL_SHOPEE: "40" }, { PERCENTUAL_SHOPEE: "30" }), /100%/);
  assert.equal(conferirPedido({ PERCENTUAL_SHOPEE: "40", PERCENTUAL_AMAZON: "15" }, { PERCENTUAL_SHOPEE: "30", PERCENTUAL_AMAZON: "25" }, VARS, MODOS).ok, true);
  const lojas = ["SHOPEE_ATIVA", "ALIEXPRESS_ATIVA", "MERCADOLIVRE_ATIVA"];
  assert.match(erro(Object.fromEntries(lojas.map((l) => [l, "false"])), Object.fromEntries(lojas.map((l) => [l, "true"]))), /Pelo menos uma loja/);
  assert.match(erro({ MAX_POSTS_POR_DIA: "60" }, { MAX_POSTS_POR_DIA: "60" }), /já estão ativos/);
  assert.match(erro({}, {}), /Nenhuma/);
});

test("valor que mudou no Telegram enquanto ele editava não é atropelado", async () => {
  const c = cenario({ itens: { MAX_POSTS_POR_DIA: "50" }, antes: { MAX_POSTS_POR_DIA: "80" } });
  assert.equal(await c.rodar(), "erro");
  assert.equal(c.variaveis.MAX_POSTS_POR_DIA, "60"); assert.match(c.pedido().erro, /mudou para 60/); assert.equal(c.avisos.length, 0);
});

test("falha no meio desfaz tudo; se nem desfazer der, diz para conferir", async () => {
  const itens = { PERCENTUAL_SHOPEE: "40", PERCENTUAL_AMAZON: "15" }, antes = { PERCENTUAL_SHOPEE: "30", PERCENTUAL_AMAZON: "25" };
  const c = cenario({ itens, antes, quebrarEm: 2 });
  assert.equal(await c.rodar(), "erro");
  assert.equal(c.variaveis.PERCENTUAL_SHOPEE, "30"); assert.match(c.pedido().erro, /Nada mudou/); assert.equal(c.auditoria.length, 0);
  const pior = cenario({ itens, antes, quebrarEm: 2, quebrarSempre: true });
  await pior.rodar(); assert.match(pior.pedido().erro, /Confira os ajustes/);
});

test("pedido velho é descartado, não aplicado de surpresa", async () => {
  const c = cenario({ itens: { MAX_POSTS_POR_DIA: "50" }, antes: { MAX_POSTS_POR_DIA: "60" }, criado: AGORA - VALIDADE_S - 1 });
  assert.equal(await c.rodar(), "vencido"); assert.equal(c.variaveis.MAX_POSTS_POR_DIA, "60"); assert.equal(c.pedido().estado, "erro");
});

test("histórico ou aviso com defeito não transformam ajuste feito em erro", async () => {
  const c = cenario({ itens: { MAX_POSTS_POR_DIA: "50" }, antes: { MAX_POSTS_POR_DIA: "60" } });
  c.gh.recordAudit = c.gh.avisar = async () => { throw new Error("x"); };
  assert.equal(await c.rodar(), "feito"); assert.equal(c.pedido().estado, "feito");
});

test("sem pedido, relê os valores de 5 em 5 minutos; sem tabela, fica quieto", async () => {
  const c = cenario();
  assert.equal(await c.rodar(), null); assert.equal(c.estado(), null);
  assert.equal(await c.rodar(AGORA + 4 * 60), "lido"); assert.equal(c.estado().ajustes.find((a) => a.chave === "MAX_POSTS_POR_DIA").valor, "60");
  const quebrado = { prepare() { return { bind() { return this; }, async first() { throw new Error("no such table"); } }; } };
  assert.equal(await runControles({ MONITOR_DB: quebrado }, AGORA, MODOS, {}), null);
  assert.equal(await runControles({}, AGORA, MODOS, {}), null);
});

test("o retrato só leva ajustes da lista e mostra o histórico com nomes", () => {
  const vars = { ...VARS, BOT_CONFIG_AUDIT: JSON.stringify([{ at: "2026-12-27T10:00:00Z", key: "BOT_MODE", before: "normal", after: "pausado" }, { at: "2026-12-27T11:00:00Z", key: "AMAZON_ATIVA", before: "false", after: "true", via: "Painel" }]) };
  const estado = montarEstado(vars, MODOS);
  assert.ok(!JSON.stringify(estado).includes("xyz"));
  assert.equal(estado.categorias[0].nome, "Canais");
  assert.deepEqual(estado.historico.map((h) => [h.nome, h.de, h.para, h.via]), [["Amazon ativa", "Desativado", "Ativo", "Painel"], ["Ritmo do bot", "Normal", "Pausado", "Telegram"]]);
  assert.deepEqual(montarEstado({ BOT_CONFIG_AUDIT: "{ruim" }, MODOS).historico, []);
});

test("o padrão mostrado é o mesmo que o bot usa quando a variável não existe", () => {
  const yml = readFileSync(new URL("../../.github/workflows/bot.yml", import.meta.url), "utf8");
  for (const [chave, ajuste] of Object.entries(SETTINGS)) {
    const linha = yml.match(new RegExp(`^\\s*${chave}: .*vars\\.${chave} \\|\\| '([^']*)'`, "m"));
    if (linha) assert.equal(ajuste.default, linha[1], chave);
  }
});

test("de ponta a ponta pelo relógio do Worker, só com a internet simulada", async () => {
  const c = cenario({ itens: { MAX_POSTS_POR_DIA: "50" }, antes: { MAX_POSTS_POR_DIA: "60" }, vars: { ...VARS, BOT_MODE: "pausado" } });
  const variaveis = { ...VARS, BOT_MODE: "pausado", RELATORIO_DIARIO_ATIVO: "false" }, telegram = [];
  const rede = async (url, opcoes = {}) => {
    const endereco = String(url);
    if (endereco.includes("api.telegram.org")) { telegram.push(JSON.parse(opcoes.body)); return Response.json({ ok: true, result: {} }); }
    const nome = endereco.match(/actions\/variables\/([A-Z_]+)/)?.[1];
    if (nome && opcoes.method === "PATCH") { variaveis[nome] = JSON.parse(opcoes.body).value; return new Response(null, { status: 204 }); }
    if (nome) return Response.json({ name: nome, value: variaveis[nome] ?? "" });
    if (endereco.includes("/actions/variables")) return Response.json({ total_count: Object.keys(variaveis).length, variables: Object.entries(variaveis).slice(...((p) => [(p - 1) * 30, p * 30])(Number(new URL(endereco).searchParams.get("page") || 1))).map(([name, value]) => ({ name, value })) });
    return Response.json({});
  };
  const env = { ...c.env, GITHUB_TOKEN: "t", GITHUB_OWNER: "o", GITHUB_REPO: "r", TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "123" };
  await runScheduledTasks({ scheduledTime: AGORA * 1000 }, env, rede).catch(() => {});
  assert.equal(variaveis.MAX_POSTS_POR_DIA, "50"); assert.equal(c.pedido().estado, "feito");
  assert.equal(JSON.parse(variaveis.BOT_CONFIG_AUDIT).at(-1).via, "Painel");
  assert.ok(telegram.some((m) => /Ajuste feito pelo painel/.test(m.text) && String(m.chat_id) === "123"));
});
