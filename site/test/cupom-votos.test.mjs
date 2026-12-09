import test from "node:test";
import assert from "node:assert/strict";
import { couponCard, cupomComFalhas, ordenarCupons } from "../functions/cupons.js";
import { miniatura } from "../functions/_site.js";

test("cupons: muitas falhas relatadas vão para o fim dos ativos", () => {
  const lista = [
    { id: "a", votos_sim: 0, votos_nao: 4 },
    { id: "b", ended: true },
    { id: "c", votos_sim: 5, votos_nao: 4 },
    { id: "d" },
  ];
  assert.deepEqual(ordenarCupons(lista).map((c) => c.id), ["c", "d", "a", "b"]);
  assert.equal(cupomComFalhas({ votos_sim: 0, votos_nao: 2 }), false);
  assert.match(couponCard({ id: "x", source: "Shopee", code: "A1", votos_sim: 2 }), /👍 2 pessoas disseram que funcionou/);
  assert.match(couponCard({ id: "x", source: "Shopee", code: "A1", votos_nao: 3 }), /⚠️ 3 pessoas disseram que não funcionou/);
  assert.doesNotMatch(couponCard({ id: "x", source: "Shopee", code: "A1" }), /coupon-votes/);
});

test("fotos: miniatura de 320 px da Shopee; o resto não muda", () => {
  assert.equal(miniatura("https://cf.shopee.com.br/file/br-11134207-820lp-mq3kdrcwzhmr8e"),
    "https://cf.shopee.com.br/file/br-11134207-820lp-mq3kdrcwzhmr8e_tn");
  assert.equal(miniatura("https://cf.shopee.com.br/file/abc_tn"), "https://cf.shopee.com.br/file/abc_tn");
  const ml = "https://http2.mlstatic.com/D_Q_NP_2X_890665-MLA116158791678_092026-AB.webp";
  assert.equal(miniatura(ml), ml);
  assert.equal(miniatura(null), "");
});
