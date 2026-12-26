// Conferência ao vivo: o bot diz ao site quais ofertas devem sair em seguida e
// a extensão abre só esses produtos, para confirmar preço e estoque pouco antes
// do post. Leitura duvidosa não é enviada: o bot segue com a cópia que já tem.
import { baixar } from "./amazon/rotinas.js";
import { precoBR } from "./amazon/escolha.js";
import { baixarConferido, comAbaDoMl, mlEmPausa, pausarMl } from "./mercadolivre/rotinas.js";
import { paginaDoProduto } from "./mercadolivre/monitor.js";
import { SITE, comTrava, enviarAoSite, esperar, tokenDoSite } from "./comum.js";

export const ALARMES = { "conferir-precos": { periodo: 5, atraso: 2 } };
const PAUSA_PRODUTO_MS = 3000;
// A Amazon pediu para provar que é gente: para e só volta depois deste tempo.
export const PAUSA_VERIFICACAO_MS = 2 * 3600 * 1000;

const INDISPONIVEL = { preco: null, disponivel: false };
const valorOk = (n) => Number.isFinite(n) && n > 0;

export function amazonPediuVerificacao(html) {
  return /validateCaptcha|\/errors\/captcha|api-services-support@amazon/i.test(String(html));
}

function trecho(html, marca, tamanho) {
  const inicio = html.indexOf(marca);
  return inicio < 0 ? "" : html.slice(inicio, inicio + tamanho);
}

// {preco, disponivel} do produto `asin`, ou null se a página não deixar claro
// (outra variação, preços diferentes entre si ou nenhum sinal de compra).
export function lerProdutoAmazon(texto, asin) {
  const html = String(texto || "");
  const daPagina = html.match(/<input[^>]*\bid="ASIN"[^>]*\bvalue="([A-Z0-9]{10})"/)?.[1]
    || html.match(/<link[^>]*rel="canonical"[^>]*\/dp\/([A-Z0-9]{10})/)?.[1];
  if (daPagina !== asin) return null;
  const estoque = trecho(html, 'id="availability"', 1500).replace(/<[^>]*>/g, " ");
  const comprar = /id="(?:add-to-cart-button|buy-now-button)"/.test(html);
  if (!comprar) {
    return /id="outOfStock"/.test(html) || /N[ãa]o dispon[íi]vel|indispon[íi]vel/i.test(estoque) ? INDISPONIVEL : null;
  }
  const precos = [];
  const campo = html.match(/name="items\[0\.base\]\[customerVisiblePrice\]\[amount\]"[^>]*\bvalue="([\d.]+)"/);
  if (campo) precos.push(Number(campo[1]));
  const bloco = trecho(html, 'id="corePriceDisplay_desktop_feature_div"', 6000) || trecho(html, 'id="corePrice_feature_div"', 6000);
  const destaque = bloco.slice(Math.max(0, bloco.search(/priceToPay|apexPriceToPay/)));
  if (/priceToPay|apexPriceToPay/.test(bloco)) {
    const inteiro = destaque.match(/a-price-whole">\s*([\d.]+)/)?.[1];
    const centavos = destaque.match(/a-price-fraction">\s*(\d{2})/)?.[1];
    const valor = inteiro && centavos ? precoBR(`R$ ${inteiro.replace(/\.$/, "")},${centavos}`)
      : precoBR(destaque.match(/a-offscreen">\s*(R\$[^<]+)/)?.[1]?.replace(/&nbsp;|\u00a0/g, " "));
    if (valor) precos.push(valor);
  }
  const validos = precos.filter(valorOk);
  if (!validos.length || Math.max(...validos) - Math.min(...validos) > 0.01 * Math.max(...validos)) return null;
  return { preco: validos[0], disponivel: true };
}

// Preço em destaque da página do produto no Mercado Livre (o mesmo do cartão).
export function lerProdutoMl(texto) {
  const html = String(texto || "");
  const comprar = /Comprar agora|Adicionar ao carrinho/i.test(html);
  if (!comprar) {
    return /(?:produto|an[úu]ncio)[^<]{0,40}(?:indispon[íi]vel|pausado|finalizado)|sem estoque/i.test(html) ? INDISPONIVEL : null;
  }
  const preco = Number(trecho(html, "ui-pdp-price__second-line", 1500).match(/itemprop="price"[^>]*content="([\d.]+)"/i)?.[1]);
  return valorOk(preco) ? { preco, disponivel: true } : null;
}

async function conferirAmazon(ids, ler, pausa) {
  const leituras = [];
  const { conferenciaAmazonAte = 0 } = await chrome.storage.local.get("conferenciaAmazonAte");
  if (Date.now() < conferenciaAmazonAte) return leituras;
  let falhas = 0;
  for (const [i, id] of ids.entries()) {
    if (i) await esperar(pausa);
    const asin = id.slice("amazon_".length);
    try {
      const html = await ler(`https://www.amazon.com.br/dp/${asin}`);
      if (amazonPediuVerificacao(html)) {
        await chrome.storage.local.set({ conferenciaAmazonAte: Date.now() + PAUSA_VERIFICACAO_MS });
        break;
      }
      const lido = lerProdutoAmazon(html, asin);
      if (lido) leituras.push({ id, ...lido });
      falhas = 0;
    } catch (erro) {
      if (/respondeu 404/.test(String(erro?.message))) { leituras.push({ id, ...INDISPONIVEL }); continue; }
      if (++falhas >= 2) break;   // fora do ar: tenta na próxima
    }
  }
  return leituras;
}

async function conferirMl(ids, pausa) {
  const leituras = [];
  if (!ids.length || await mlEmPausa()) return leituras;
  await comAbaDoMl(async (aba) => {
    for (const [i, id] of ids.entries()) {
      if (i) await esperar(pausa);
      const pagina = await baixarConferido(aba, paginaDoProduto(id.slice("mercadolivre_".length)));
      const lido = pagina.status === 404 ? INDISPONIVEL : pagina.status < 400 ? lerProdutoMl(pagina.html) : null;
      if (lido) leituras.push({ id, ...lido });
    }
  }).catch(pausarMl);   // o que já foi lido continua valendo
  return leituras;
}

export function conferirPrecos({ ler = baixar, pausa = PAUSA_PRODUTO_MS, fetchImpl = fetch } = {}) {
  return comTrava("conferenciaDesde", async () => {
    let resultado;
    try {
      const token = await tokenDoSite();
      const resposta = await fetchImpl(`${SITE}/api/conferencia`, { headers: { Authorization: `Bearer ${token}` } });
      if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
      const pedidos = ((await resposta.json()).pedidos || []).filter((id) => /^(amazon_[A-Z0-9]{10}|mercadolivre_MLB\d{6,15})$/.test(id));
      if (!pedidos.length) return { ok: true, lidos: 0, pedidos: 0 };
      const leituras = [
        ...await conferirAmazon(pedidos.filter((id) => id.startsWith("amazon_")), ler, pausa),
        ...await conferirMl(pedidos.filter((id) => id.startsWith("mercadolivre_")), pausa),
      ];
      if (!leituras.length) throw new Error("Nenhum preço pôde ser confirmado nas páginas dos produtos.");
      await enviarAoSite("/api/conferencia", { leituras }, token, fetchImpl);
      resultado = { ok: true, lidos: leituras.length, pedidos: pedidos.length };
    } catch (erro) {
      resultado = { ok: false, erro: String(erro?.message || erro) };
    }
    await chrome.storage.local.set({ ultimaConferencia: { ...resultado, em: Date.now() } });
    return resultado;
  });
}

export const ROTINAS = { "conferir-precos": () => conferirPrecos() };
