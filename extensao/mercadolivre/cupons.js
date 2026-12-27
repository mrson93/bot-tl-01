// Lê os cupons públicos da página https://www.mercadolivre.com.br/cupons
// (bloco de dados `_n.ctx.r={...}`, landingData.groupings[].rawCoupons).
// Fica só com cupons de campanha ("Em produtos selecionados"); os de seguidor,
// de loja específica e da aba "Meus cupons" são pessoais e ficam de fora.
import { extrairObjeto } from "./leitura.js";

const GRUPOS_PESSOAIS = new Set(["my_page", "recommended"]);
const CAMPANHA = /^\d{4,15}$/;

export function valorEmReais(texto) {
  const achado = String(texto || "").match(/R\$\s*([\d.]+(?:,\d{1,2})?)/);
  if (!achado) return null;
  const valor = Number(achado[1].replace(/\./g, "").replace(",", "."));
  return Number.isFinite(valor) && valor > 0 ? valor : null;
}

function dados(html) {
  for (const achado of html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)) {
    const corpo = achado[1];
    if (!corpo.startsWith("_n.ctx.r=") || !corpo.includes("rawCoupons")) continue;
    const json = extrairObjeto(corpo, corpo.indexOf("{"));
    try { return json ? JSON.parse(json) : null; } catch { return null; }
  }
  return null;
}

function epoch(iso) {
  const ms = Date.parse(String(iso || ""));
  return Number.isFinite(ms) ? Math.floor(ms / 1000) : null;
}

// Código que o cliente digita. Só nos cupons de digitar (INPUT_CODE): nos
// outros, `code` é um token pessoal da conta e não pode sair daqui.
export function codigoDeDigitar(bruto) {
  const codigo = String(bruto?.code || "").trim().toUpperCase();
  return bruto?.activation_type === "INPUT_CODE" && /^[A-Z0-9]{4,20}$/.test(codigo) ? codigo : "";
}

// Lista de produtos onde o cupom vale: o "Conferir" do cupom já ativado, ou
// o padrão da campanha (lista.mercadolivre.com.br/_Container_<campanha>). O
// padrão às vezes abre vazio: `products_checked` diz se o link veio da página.
function listaDaPagina(conferir) {
  try {
    const url = new URL(String(conferir || ""));
    if (url.protocol === "https:" && url.hostname === "lista.mercadolivre.com.br") return url.href;
  } catch { /* sem link */ }
  return "";
}

export function linkDosProdutos(campanha, conferir) {
  return listaDaPagina(conferir) || `https://lista.mercadolivre.com.br/_Container_${campanha}?coupon_campaign_id=${campanha}`;
}

export function lerCupom(bruto, grupo, conferir) {
  const titulo = String(bruto?.title?.text || "").replace(/\s+/g, " ").trim();
  const subtitulo = String(bruto?.initial_subtitle?.text || "").trim();
  const campanha = String(bruto?.campaign_id || "");
  if (!CAMPANHA.test(campanha) || !titulo || titulo.length > 120) return null;
  if (/seguidor/i.test(titulo) || bruto?.is_new_follower_coupon) return null;
  if (!/^Em produtos selecionados/i.test(subtitulo)) return null;
  const info = bruto?.future_coupon_info || {};
  const minimo = String(bruto?.amount?.min_amount || "").trim();
  const limite = String(bruto?.amount?.cap_amount || "").trim();
  return {
    id: campanha,
    title: titulo,
    min_text: minimo.slice(0, 60),
    cap_text: limite.slice(0, 60),
    min_value: /sem compra m[ií]nima/i.test(minimo) ? 0 : valorEmReais(minimo),
    cap_value: valorEmReais(limite),
    starts_at: epoch(info.start_date),
    expires_at: epoch(info.expiration_date),
    group: String(grupo || "").slice(0, 30),
    products_url: linkDosProdutos(campanha, conferir),
    products_checked: Boolean(listaDaPagina(conferir)),
    code: codigoDeDigitar(bruto),
  };
}

// Cupons de campanha da página, sem repetir (o mesmo cupom aparece em vários grupos).
export function lerCupons(html) {
  const grupos = dados(html)?.appProps?.pageProps?.landingData?.groupings;
  if (!Array.isArray(grupos)) return [];
  // Links "Conferir" dos cupons exibidos (vêm nos cartões, não nos dados brutos).
  const conferir = new Map();
  for (const grupo of grupos) {
    for (const exibido of Array.isArray(grupo?.coupons) ? grupo.coupons : []) {
      if (exibido?.action?.type === "link" && exibido?.campaignId) conferir.set(String(exibido.campaignId), exibido.action.value);
    }
  }
  const vistos = new Map();
  for (const grupo of grupos) {
    if (GRUPOS_PESSOAIS.has(grupo?.key)) continue;
    for (const bruto of Array.isArray(grupo?.rawCoupons) ? grupo.rawCoupons : []) {
      const cupom = lerCupom(bruto, grupo.key, conferir.get(String(bruto?.campaign_id || "")));
      if (cupom && !vistos.has(cupom.id)) vistos.set(cupom.id, cupom);
    }
  }
  return [...vistos.values()];
}
