// Lê os cupons com hora marcada da página da campanha do Mercado Livre
// (https://www.mercadolivre.com.br/natal, bloco "lightning-scheduled-coupons"
// dentro de `_n.ctx.r={...}`). Cada cupom traz valor, onde vale, compra
// mínima, limite, situação e os horários de resgate e de uso: o radar do
// canal posta o lembrete, o "LIBEROU AGORA" e o "esgotou" só com esses fatos.
import { extrairObjeto } from "./leitura.js";
import { valorEmReais } from "./cupons.js";

export const PAGINA_CAMPANHA = "https://www.mercadolivre.com.br/natal";
const CAMPANHA = /^\d{4,15}$/;

function dados(html) {
  for (const achado of String(html).matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)) {
    const corpo = achado[1];
    if (!corpo.startsWith("_n.ctx.r=") || !corpo.includes('"benefit_mode"')) continue;
    const json = extrairObjeto(corpo, corpo.indexOf("{"));
    try { return json ? JSON.parse(json) : null; } catch { return null; }
  }
  return null;
}

// Blocos com "groupings" de cupons (o nome do bloco muda a cada campanha).
function blocos(no, saida = []) {
  if (!no || typeof no !== "object") return saida;
  if (Array.isArray(no)) { for (const item of no) blocos(item, saida); return saida; }
  if (Array.isArray(no.groupings) && no.groupings.some((g) => Array.isArray(g?.coupons))) { saida.push(no); return saida; }
  for (const valor of Object.values(no)) blocos(valor, saida);
  return saida;
}

function epoch(iso) {
  const ms = Date.parse(String(iso || ""));
  return Number.isFinite(ms) ? Math.floor(ms / 1000) : null;
}

const texto = (valor, limite) => String(valor || "").replace(/\s+/g, " ").trim().slice(0, limite);

export function lerCupomDaCampanha(bruto, resgates = new Map()) {
  const id = String(bruto?.campaign_id || "");
  const titulo = texto(bruto?.title?.text, 40);
  if (!CAMPANHA.test(id) || !/OFF/i.test(titulo) || !bruto?.benefit_mode) return null;
  const inicio = epoch(bruto.start_date);
  const fim = epoch(bruto.expiration_date);
  if (!inicio || !fim) return null;
  const minimo = texto(bruto?.amount?.min_amount, 60);
  const limite = texto(bruto?.amount?.cap_amount, 60);
  // Cupom "futuro": resgata antes (rescue_date) e usa depois (start_date).
  const resgate = epoch(bruto.rescue_date) || resgates.get(id) || inicio;
  return {
    id,
    title: titulo,
    category: texto(String(bruto.category || "").replace(/^Em\s+/i, ""), 60),
    min_text: minimo,
    cap_text: limite,
    min_value: /sem compra m[ií]nima/i.test(minimo) ? 0 : valorEmReais(minimo),
    cap_value: valorEmReais(limite),
    status: texto(bruto?.status?.id, 20).toUpperCase(),
    rescue_at: Math.min(resgate, inicio),
    starts_at: inicio,
    expires_at: fim,
  };
}

export function lerCampanha(html) {
  const vistos = new Map();
  for (const bloco of blocos(dados(html))) {
    const resgates = new Map();
    for (const c of Array.isArray(bloco.campaigns) ? bloco.campaigns : []) {
      const quando = epoch(c?.extra_config?.rescue_date);
      if (quando) resgates.set(String(c.campaign_id), quando);
    }
    for (const grupo of bloco.groupings) {
      for (const bruto of Array.isArray(grupo?.coupons) ? grupo.coupons : []) {
        const cupom = lerCupomDaCampanha(bruto, resgates);
        if (cupom && !vistos.has(cupom.id)) vistos.set(cupom.id, cupom);
      }
    }
  }
  return [...vistos.values()];
}

// Quando ler de novo: de minuto em minuto perto de um horário (5 min antes
// até 5 min depois do resgate, e nos 30 min seguintes para ver se esgotou);
// a cada 2 min nos 15 min antes de toda hora cheia, das 7h às 23h (cupom que
// aparece na página em cima da hora ainda ganha o lembrete); fora disso, a
// cada 15 min. `agora` em segundos.
export const NORMAL_MINUTOS = 15;
export function antesDaHoraCheia(agora) {
  const brt = new Date((agora - 3 * 3600) * 1000);
  return brt.getUTCHours() >= 7 && brt.getUTCMinutes() >= 45;
}
export function horaDeLer(eventos, ultimaLeitura, agora) {
  if (!ultimaLeitura || agora - ultimaLeitura >= NORMAL_MINUTOS * 60) return true;
  const perto = (eventos || []).some((t) => agora >= t - 5 * 60 && agora <= t + 30 * 60);
  if (perto && agora - ultimaLeitura >= 55) return true;
  return antesDaHoraCheia(agora) && agora - ultimaLeitura >= 115;
}
