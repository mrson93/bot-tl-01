// Conferência ao vivo: o bot diz ao site quais ofertas devem sair em seguida e
// a extensão abre só esses produtos, para confirmar preço e estoque pouco antes
// do post. Leitura duvidosa não é enviada: o bot segue com a cópia que já tem.
// Aqui também ficam a releitura lenta das ofertas antigas do site (relerAntigas) e
// a leitura do produto que o dono pediu no painel (lerProdutoDoPainel).
import { baixar } from "./amazon/rotinas.js";
import { precoBR } from "./amazon/escolha.js";
import { baixarConferido, comAbaDoMl, mlEmPausa, pausarMl } from "./mercadolivre/rotinas.js";
import { extrairObjeto } from "./mercadolivre/leitura.js";
import { paginaDoProduto } from "./mercadolivre/monitor.js";
import { SITE, comTrava, enviarAoSite, esperar, tokenDoSite } from "./comum.js";

export const ALARMES = {
  "conferir-precos": { periodo: 5, atraso: 2 },
  "reler-antigas": { periodo: 30, atraso: 4 },
  "produto-do-painel": { periodo: 1, atraso: 1 },
};
const PAUSA_PRODUTO_MS = 3000;
// Releitura das antigas: sem pressa entre uma página e outra. Se a loja pedir
// verificação, só esta fila para por 24 h; as outras leituras voltam em 2 h.
const PAUSA_ANTIGAS_MS = 8000;
export const PAUSA_FILA_MS = 24 * 3600 * 1000;
// A Amazon pediu para provar que é gente: para e só volta depois deste tempo.
export const PAUSA_VERIFICACAO_MS = 2 * 3600 * 1000;

const PEDIDO = /^(amazon_[A-Z0-9]{10}|mercadolivre_MLB\d{6,15})$/;
const NOMES = { amazon: "Amazon", mercadolivre: "Mercado Livre" };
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

// Descontos que a página do produto aplica ou oferece (Pix, cupons), do bloco
// "benefits". undefined = não deu para ler: fica o que o cartão disse.
function descontosMl(html) {
  const marca = '"benefits":';
  const inicio = html.indexOf(`${marca}{`);
  if (inicio < 0) return undefined;
  try {
    const { coupons } = JSON.parse(extrairObjeto(html, inicio + marca.length));
    return Array.isArray(coupons) ? coupons : [];
  } catch { return undefined; }
}

// De que o preço em destaque depende: price_decrement já está dentro dele.
function condicoesMl(descontos) {
  const dentro = descontos.filter((d) => d?.resolution === "price_decrement" && d.status === "applied");
  return { pix: dentro.some((d) => d.source === "pix"), com_cupom: dentro.some((d) => /coupon/i.test(String(d.source))) };
}

// Cupom de ativar ("R$ 183 com Cupom"), com a regra dele (20%, até R$ 15), ou
// null. Cupom por seguir a loja ou que pede compra maior fica de fora: o rótulo
// dele é outro.
function lerCupomMl(cupons) {
  for (const cupom of cupons) {
    const rotulo = String(cupom?.label || "").trim().match(/^R\$\s*([\d.]+(?:,\d{1,2})?)( OFF)? com cupom$/i);
    if (!rotulo || !["available", "applied"].includes(cupom.status)) continue;
    const valor = Number(rotulo[1].replace(/\./g, "").replace(",", "."));
    const regra = cupom.discount || {};
    return {
      [rotulo[2] ? "off" : "price"]: valor,
      ...(regra.mode === "percentage" ? { percent: Number(regra.value) || null, cap: Number(regra.cap?.value) || null } : {}),
      ...(regra.mode === "fixed" ? { fixed: Number(regra.value) || null } : {}),
    };
  }
  return null;
}

// Preço em destaque da página do produto no Mercado Livre (o mesmo do cartão).
export function lerProdutoMl(texto) {
  const html = String(texto || "");
  const comprar = /Comprar agora|Adicionar ao carrinho/i.test(html);
  if (!comprar) {
    return /(?:produto|an[úu]ncio)[^<]{0,40}(?:indispon[íi]vel|pausado|finalizado)|sem estoque/i.test(html) ? INDISPONIVEL : null;
  }
  const preco = Number(trecho(html, "ui-pdp-price__second-line", 1500).match(/itemprop="price"[^>]*content="([\d.]+)"/i)?.[1]);
  if (!valorOk(preco)) return null;
  const descontos = descontosMl(html);
  return { preco, disponivel: true, ...(descontos ? { ...condicoesMl(descontos), cupom: lerCupomMl(descontos) } : {}) };
}

const ENTIDADES = { amp: "&", quot: '"', lt: "<", gt: ">", nbsp: " ", "#39": "'", "#x27": "'" };
const limpo = (texto, limite = 300) => String(texto || "").replace(/&(amp|quot|lt|gt|nbsp|#39|#x27);/g, (_, e) => ENTIDADES[e])
  .replace(/\s+/g, " ").trim().slice(0, limite) || null;

// Nome, foto e preço "De" da página já aberta, para o post pedido no painel.
export function detalhesAmazon(texto) {
  const html = String(texto || "");
  const bloco = trecho(html, 'id="corePriceDisplay_desktop_feature_div"', 9000);
  return {
    nome: limpo(html.match(/id="productTitle"[^>]*>([^<]{3,600})</)?.[1]),
    imagem: html.match(/"large":"(https:\/\/m\.media-amazon\.com\/images\/I\/[^"]+)"/)?.[1]
      || html.match(/data-old-hires="(https:\/\/m\.media-amazon\.com\/images\/I\/[^"]+)"/)?.[1] || null,
    original: precoBR(limpo(trecho(bloco, "basisPrice", 1500).match(/a-offscreen">\s*(R\$[^<]+)/)?.[1])),
  };
}

export function detalhesMl(texto) {
  const html = String(texto || "");
  const antes = html.match(/ui-pdp-price__original-value[^>]*aria-label="Antes: ([\d.]+) reais(?: com (\d{1,2}) centavos)?/);
  const destaque = trecho(html, "ui-pdp-price__second-line", 3000).split("ui-pdp-price__subtitles")[0];
  return {
    nome: limpo(html.match(/ui-pdp-title"[^>]*>([^<]{3,600})</)?.[1]),
    imagem: html.match(/property="og:image" content="(https:\/\/[a-z0-9.]*mlstatic\.com\/[^"]+)"/)?.[1] || null,
    original: antes ? Number(antes[1].replace(/\./g, "")) + Number(antes[2] || 0) / 100 : null,
    pix: /no Pix/i.test(destaque.replace(/<[^>]*>/g, " ")),
  };
}

// As duas devolvem { leituras, tentados, verificacao }: `tentados` são as páginas
// que abriram (com preço claro ou não) e `verificacao`, se a loja pediu uma.
async function conferirAmazon(ids, ler, pausa, detalhes = () => ({})) {
  const leituras = [], tentados = [];
  let verificacao = false;
  const { conferenciaAmazonAte = 0 } = await chrome.storage.local.get("conferenciaAmazonAte");
  if (Date.now() < conferenciaAmazonAte) return { leituras, tentados, verificacao };
  let falhas = 0;
  for (const [i, id] of ids.entries()) {
    if (i) await esperar(pausa);
    const asin = id.slice("amazon_".length);
    try {
      const html = await ler(`https://www.amazon.com.br/dp/${asin}`);
      if (amazonPediuVerificacao(html)) {
        await chrome.storage.local.set({ conferenciaAmazonAte: Date.now() + PAUSA_VERIFICACAO_MS });
        verificacao = true;
        break;
      }
      const lido = lerProdutoAmazon(html, asin);
      tentados.push(id);
      if (lido) leituras.push({ id, ...lido, ...detalhes(html) });
      falhas = 0;
    } catch (erro) {
      if (/respondeu 404/.test(String(erro?.message))) { tentados.push(id); leituras.push({ id, ...INDISPONIVEL }); continue; }
      if (++falhas >= 2) break;   // fora do ar: tenta na próxima
    }
  }
  return { leituras, tentados, verificacao };
}

async function conferirMl(ids, pausa, detalhes = () => ({})) {
  const leituras = [], tentados = [];
  let verificacao = false;
  if (!ids.length || await mlEmPausa()) return { leituras, tentados, verificacao };
  await comAbaDoMl(async (aba) => {
    for (const [i, id] of ids.entries()) {
      if (i) await esperar(pausa);
      const pagina = await baixarConferido(aba, paginaDoProduto(id.slice("mercadolivre_".length)));
      const lido = pagina.status === 404 ? INDISPONIVEL : pagina.status < 400 ? lerProdutoMl(pagina.html) : null;
      if (pagina.status === 404 || pagina.status < 400) tentados.push(id);
      if (lido) leituras.push({ id, ...lido, ...detalhes(pagina.html) });
    }
  }).catch(async (erro) => {   // o que já foi lido continua valendo
    verificacao = /pediu verifica/i.test(String(erro?.message || erro));
    await pausarMl(erro);
  });
  return { leituras, tentados, verificacao };
}

export function conferirPrecos({ ler = baixar, pausa = PAUSA_PRODUTO_MS, fetchImpl = fetch } = {}) {
  return comTrava("conferenciaDesde", async () => {
    let resultado;
    try {
      const token = await tokenDoSite();
      const resposta = await fetchImpl(`${SITE}/api/conferencia`, { headers: { Authorization: `Bearer ${token}` } });
      if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
      const pedidos = ((await resposta.json()).pedidos || []).filter((id) => PEDIDO.test(id));
      if (!pedidos.length) return { ok: true, lidos: 0, pedidos: 0 };
      const leituras = [
        ...(await conferirAmazon(pedidos.filter((id) => id.startsWith("amazon_")), ler, pausa)).leituras,
        ...(await conferirMl(pedidos.filter((id) => id.startsWith("mercadolivre_")), pausa)).leituras,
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

// O dono colou no painel (/admin/conteudo) o link de um produto da Amazon ou do
// Mercado Livre: abre a página e devolve preço, nome e foto para a prévia.
export function lerProdutoDoPainel({ ler = baixar, fetchImpl = fetch, lerMl = conferirMl } = {}) {
  return comTrava("painelDesde", async () => {
    try {
      const token = await tokenDoSite();
      const resposta = await fetchImpl(`${SITE}/api/conteudo`, { headers: { Authorization: `Bearer ${token}` } });
      if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
      const pedidos = ((await resposta.json()).produtos || []).filter((id) => PEDIDO.test(id));
      if (!pedidos.length) return { ok: true, lidos: 0, pedidos: 0 };
      const da = (loja) => pedidos.filter((id) => id.startsWith(`${loja}_`));
      const leituras = [
        ...(await conferirAmazon(da("amazon"), ler, PAUSA_PRODUTO_MS, detalhesAmazon)).leituras,
        ...(await lerMl(da("mercadolivre"), PAUSA_PRODUTO_MS, detalhesMl)).leituras,
      ];
      const falhas = pedidos.filter((id) => !leituras.some((lida) => lida.id === id));
      await enviarAoSite("/api/conteudo", { leituras, falhas }, token, fetchImpl);
      const resultado = { ok: !falhas.length, lidos: leituras.length, pedidos: pedidos.length,
        ...(falhas.length ? { erro: "A página do produto pedido no painel não pôde ser lida." } : {}) };
      await chrome.storage.local.set({ ultimoProdutoDoPainel: { ...resultado, em: Date.now() } });
      return resultado;
    } catch (erro) {
      return { ok: false, erro: String(erro?.message || erro) };
    }
  });
}

// Ofertas antigas do site que ainda recebem clique: poucas páginas a cada 30 min.
// O site escolhe quais (/api/fila-precos) e guarda o que foi lido.
export function relerAntigas({ ler = baixar, pausa = PAUSA_ANTIGAS_MS, fetchImpl = fetch, lerMl = conferirMl } = {}) {
  return comTrava("filaDesde", async () => {
    const { filaPausa = {} } = await chrome.storage.local.get("filaPausa");
    const emPausa = (loja) => Date.now() < (filaPausa[loja] || 0);
    if (emPausa("amazon") && emPausa("mercadolivre")) return null;
    let resultado;
    try {
      const token = await tokenDoSite();
      const resposta = await fetchImpl(`${SITE}/api/fila-precos`, { headers: { Authorization: `Bearer ${token}` } });
      if (!resposta.ok) throw new Error(`O site respondeu ${resposta.status}`);
      const fila = ((await resposta.json()).fila || []).filter((id) => PEDIDO.test(id) && !emPausa(id.split("_")[0]));
      const da = (loja) => fila.filter((id) => id.startsWith(`${loja}_`));
      const lojas = { amazon: await conferirAmazon(da("amazon"), ler, pausa), mercadolivre: await lerMl(da("mercadolivre"), pausa) };
      const juntar = (campo) => Object.values(lojas).flatMap((loja) => loja[campo]);
      const leituras = juntar("leituras"), tentados = juntar("tentados");
      const pediram = Object.keys(lojas).filter((loja) => lojas[loja].verificacao);
      for (const loja of pediram) filaPausa[loja] = Date.now() + PAUSA_FILA_MS;
      if (pediram.length) await chrome.storage.local.set({ filaPausa });
      if (tentados.length) await enviarAoSite("/api/fila-precos", { tentados, leituras }, token, fetchImpl);
      resultado = pediram.length
        ? { ok: false, erro: `Verificação pedida (${pediram.map((loja) => NOMES[loja]).join(" e ")}): esta releitura volta em 24 h.` }
        : { ok: true, lidos: leituras.length, pedidos: fila.length };
    } catch (erro) {
      resultado = { ok: false, erro: String(erro?.message || erro) };
    }
    await chrome.storage.local.set({ ultimaReleitura: { ...resultado, em: Date.now() } });
    return resultado;
  });
}

export const ROTINAS = {
  "conferir-precos": () => conferirPrecos(),
  "reler-antigas": () => relerAntigas(),
  "produto-do-painel": () => lerProdutoDoPainel(),
};
