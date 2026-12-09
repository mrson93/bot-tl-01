import test from "node:test";
import assert from "node:assert/strict";
import { DatabaseSync } from "node:sqlite";
import { dadosDoVoto, lerVoto, linhaDeVotos, registrarVoto, tecladoComVotos } from "../src/votos.js";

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

test("votos: botões, leitura e limite de 64 bytes do Telegram", () => {
  assert.deepEqual(linhaDeVotos("radar_shopee_X1", 2, 1), [
    { text: "👍 Funcionou (2)", callback_data: "cv:1:radar_shopee_X1" },
    { text: "👎 Não funcionou (1)", callback_data: "cv:0:radar_shopee_X1" },
  ]);
  assert.deepEqual(lerVoto("cv:0:radar_shopee_X1"), { cupomId: "radar_shopee_X1", voto: 0 });
  assert.equal(lerVoto("cv:2:x"), null);
  assert.equal(lerVoto("rc:del:x"), null);
  assert.equal(dadosDoVoto("x".repeat(70), true), null);
  assert.equal(linhaDeVotos(""), null);
});

test("votos: troca só a linha dos votos e mantém os outros botões", () => {
  const teclado = { inline_keyboard: [[{ text: "📋 Copiar código", copy_text: { text: "A" } }], linhaDeVotos("c1")] };
  assert.deepEqual(tecladoComVotos(teclado, "c1", 3, 0).inline_keyboard, [
    [{ text: "📋 Copiar código", copy_text: { text: "A" } }],
    [{ text: "👍 Funcionou (3)", callback_data: "cv:1:c1" }, { text: "👎 Não funcionou", callback_data: "cv:0:c1" }],
  ]);
});

test("votos: um voto por pessoa (pode mudar), sem guardar o ID em claro", async () => {
  const db = d1();
  const chamadas = [];
  const telegram = async (metodo, corpo) => { chamadas.push([metodo, corpo]); return {}; };
  const env = { MONITOR_DB: db, TELEGRAM_WEBHOOK_SECRET: "s" };
  const mensagem = { chat: { id: -100 }, message_id: 7, reply_markup: { inline_keyboard: [linhaDeVotos("c1")] } };
  const voto = (id, dados) => ({ id: "q", from: { id }, data: dados, message: mensagem });
  assert.equal(await registrarVoto(voto(111, "cv:1:c1"), env, telegram), true);
  await registrarVoto(voto(222, "cv:0:c1"), env, telegram);
  await registrarVoto(voto(111, "cv:0:c1"), env, telegram); // mudou de ideia
  const linhas = db.banco.prepare("SELECT * FROM cupom_votos ORDER BY usuario").all();
  assert.equal(linhas.length, 2);
  assert.ok(linhas.every((l) => !String(l.usuario).includes("111") && !String(l.usuario).includes("222")));
  const ultima = chamadas.filter(([m]) => m === "editMessageReplyMarkup").at(-1)[1];
  assert.deepEqual(ultima.reply_markup.inline_keyboard.at(-1).map((b) => b.text), ["👍 Funcionou", "👎 Não funcionou (2)"]);
  assert.ok(chamadas.some(([m, c]) => m === "answerCallbackQuery" && c.text.startsWith("Valeu")));
  assert.equal(await registrarVoto({ id: "q", from: { id: 1 }, data: "lixo" }, env, telegram), false);
});

test("votos: o webhook aceita o voto de qualquer membro (não só do admin)", async () => {
  const { handleRequest } = await import("../src/index.js");
  const db = d1();
  const env = { MONITOR_DB: db, TELEGRAM_WEBHOOK_SECRET: "segredo-webhook", TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "1" };
  const metodos = [];
  const fetchImpl = async (url) => { metodos.push(String(url).split("/").at(-1)); return new Response('{"ok":true}'); };
  const resposta = await handleRequest(new Request("https://w.example/telegram", { method: "POST",
    headers: { "X-Telegram-Bot-Api-Secret-Token": "segredo-webhook", "Content-Type": "application/json" },
    body: JSON.stringify({ update_id: 2, callback_query: { id: "q", from: { id: 555 }, data: "cv:1:c9",
      message: { chat: { id: -100 }, message_id: 3, reply_markup: { inline_keyboard: [linhaDeVotos("c9")] } } } }) }), env, fetchImpl);
  assert.equal(resposta.status, 200);
  assert.equal(db.banco.prepare("SELECT COUNT(*) n FROM cupom_votos WHERE cupom_id='c9' AND voto=1").get().n, 1);
  assert.deepEqual(metodos, ["answerCallbackQuery", "editMessageReplyMarkup"]);
});
