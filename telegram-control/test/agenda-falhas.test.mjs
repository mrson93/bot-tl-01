import assert from "node:assert/strict";
import test from "node:test";
import { runScheduledTasks } from "../src/index.js";

test("agenda: GitHub fora do ar não encerra o radar no meio, e o erro continua aparecendo", async () => {
  let radarTerminou = false;
  const vazio = { bind() { return this; }, async run() { return {}; }, async first() { return null; }, async all() { return { results: [] }; } };
  const env = { MONITOR_DB: { prepare: () => vazio }, TELEGRAM_BOT_TOKEN: "t", TELEGRAM_ADMIN_ID: "9", RADAR_CUPONS_CANAIS: "canalum",
    GITHUB_TOKEN: "g", GITHUB_REPOSITORY: "dono/repo" };
  const fetchImpl = async (url) => {
    if (String(url).startsWith("https://t.me/s/")) {
      await new Promise((ok) => setTimeout(ok, 60));
      radarTerminou = true;
      return new Response("");
    }
    if (String(url).includes("api.telegram.org")) return Response.json({ ok: true, result: { message_id: 1 } });
    return new Response("{}", { status: 401 });
  };
  await assert.rejects(runScheduledTasks({ scheduledTime: Date.parse("2026-11-27T16:01:00Z") }, env, fetchImpl));
  assert.equal(radarTerminou, true);
});
