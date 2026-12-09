import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { comandoConvites, garantirAtualizacoes, registrarMembro, textoDoFunil } from "../src/canal.js";
import { handleRequest } from "../src/index.js";

function d1() {
  const banco = new DatabaseSync(":memory:");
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
const membro = (antes, depois, nome, chat = { id: -100, username: "CanalTaBarato" }) => ({
  chat, date: s("2026-12-08T15:00:00Z"), from: { id: 999, first_name: "Pessoa" },
  old_chat_member: { status: antes, user: { id: 999 } }, new_chat_member: { status: depois, user: { id: 999 } },
  ...(nome ? { invite_link: { invite_link: "https://t.me/+abcdefgh", name: nome } } : {}),
});

test("canal: conta entradas por link da landing e saídas, sem guardar quem foi", async () => {
  const db = d1(), env = { MONITOR_DB: db };
  assert.deepEqual(await registrarMembro(membro("left", "member", "lp-b"), env), { origem: "lp-b", tipo: "entradas" });
  await registrarMembro(membro("left", "member", null), env);
  await registrarMembro(membro("member", "left", null), env);
  await registrarMembro(membro("left", "member", "outro-link"), env);
  assert.equal(await registrarMembro(membro("member", "administrator", null), env), null);
  assert.equal(await registrarMembro(membro("left", "member", "lp-a", { id: -5, username: "OutroCanal" }), env), null);
  const linhas = db.banco.prepare("SELECT * FROM canal_entradas ORDER BY origem").all().map((r) => ({ ...r }));
  assert.deepEqual(linhas, [
    { dia: "2026-12-08", origem: "lp-b", entradas: 1, saidas: 0 },
    { dia: "2026-12-08", origem: "outros", entradas: 2, saidas: 1 },
  ]);
  assert.equal(JSON.stringify(linhas).includes("999"), false);
});

test("canal: o webhook passa a pedir chat_member mantendo o resto", async () => {
  const chamadas = [];
  const fetchImpl = async (url, init) => {
    const metodo = url.split("/").pop();
    chamadas.push({ metodo, corpo: JSON.parse(init.body) });
    if (metodo === "getWebhookInfo") return { json: async () => ({ ok: true, result: { url: "https://w.example/telegram", allowed_updates: ["message", "callback_query"] } }) };
    return { json: async () => ({ ok: true, result: true }) };
  };
  const env = { TELEGRAM_BOT_TOKEN: "t", TELEGRAM_WEBHOOK_SECRET: "segredo" };
  assert.equal(await garantirAtualizacoes(env, fetchImpl), true);
  assert.deepEqual(chamadas[1].corpo, { url: "https://w.example/telegram", secret_token: "segredo",
    allowed_updates: ["message", "callback_query", "chat_member"], drop_pending_updates: false });
});

test("canal: /convites cria um link por versão uma vez só e mostra o funil", async () => {
  const db = d1(), criados = [];
  const fetchImpl = async (url, init) => {
    const metodo = url.split("/").pop(), corpo = JSON.parse(init.body);
    if (metodo === "getWebhookInfo") return { json: async () => ({ ok: true, result: { url: "https://w/telegram", allowed_updates: ["message", "chat_member"] } }) };
    if (metodo === "createChatInviteLink") { criados.push(corpo.name); return { json: async () => ({ ok: true, result: { invite_link: `https://t.me/+link${corpo.name.slice(3)}xxxxx` } }) }; }
    if (metodo === "getChatMemberCount") return { json: async () => ({ ok: true, result: 1234 }) };
    return { json: async () => ({ ok: true, result: true }) };
  };
  const env = { MONITOR_DB: db, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_WEBHOOK_SECRET: "x" };
  const agora = s("2026-12-08T15:00:00Z");
  const texto = await comandoConvites(env, agora, fetchImpl);
  await comandoConvites(env, agora, fetchImpl);
  assert.deepEqual(criados, ["lp-a", "lp-b", "lp-c", "lp-d"]);
  assert.match(texto, /entrar\?v=a/);
  assert.equal(db.banco.prepare("SELECT valor FROM lp_info WHERE chave='membros'").get().valor, "1234");
  db.banco.prepare("INSERT INTO lp_metricas VALUES('2026-12-08','a',100,25)").run();
  db.banco.prepare("INSERT INTO canal_entradas VALUES('2026-12-08','lp-a',15,0)").run();
  assert.match(await textoDoFunil(db, agora), /A: 100 → 25 \(25%\) → 15 \(60% dos cliques\)/);
});

test("canal: webhook com chat_member conta sem passar pela checagem do admin", async () => {
  const db = d1();
  const env = { MONITOR_DB: db, TELEGRAM_WEBHOOK_SECRET: "segredo-webhook", TELEGRAM_ADMIN_ID: "1" };
  const resposta = await handleRequest(new Request("https://w.example/telegram", { method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": "segredo-webhook", "Content-Type": "application/json" },
    body: JSON.stringify({ update_id: 1, chat_member: membro("left", "member", "lp-c") }) }), env, async () => { throw new Error("sem rede"); });
  assert.equal(resposta.status, 200);
  assert.equal(db.banco.prepare("SELECT entradas FROM canal_entradas WHERE origem='lp-c'").get().entradas, 1);
});
