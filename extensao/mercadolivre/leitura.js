// Lê os produtos das páginas "Mais vendidos" e "Ofertas" do Mercado Livre (o HTML traz os
// cartões num bloco de dados `_n.ctx.r={...}`). Sem DOM: roda no service worker.

const IMAGEM_PADRAO = "https://http2.mlstatic.com/D_{square}_NP{2x}_{id}-{size}{sanitized_title}.webp";
const ID = /^MLB\d{6,15}$/;
const FOTO = /^[\w-]{6,80}$/;

// Fecha o objeto JSON que começa em `inicio`, respeitando textos entre aspas.
export function extrairObjeto(texto, inicio) {
  let nivel = 0, emTexto = false, escape = false;
  for (let i = inicio; i < texto.length; i++) {
    const c = texto[i];
    if (emTexto) {
      if (escape) escape = false;
      else if (c === "\\") escape = true;
      else if (c === '"') emTexto = false;
      continue;
    }
    if (c === '"') emTexto = true;
    else if (c === "{") nivel++;
    else if (c === "}" && --nivel === 0) return texto.slice(inicio, i + 1);
  }
  return null;
}

function blocosDeDados(html) {
  const blocos = [];
  for (const achado of html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)) {
    const corpo = achado[1];
    if (!corpo.includes('"polycards"') && !corpo.includes('"polycardContext"')) continue;
    const json = extrairObjeto(corpo, corpo.indexOf("{"));
    if (!json) continue;
    try { blocos.push(JSON.parse(json)); } catch { /* bloco que não é JSON puro */ }
  }
  return blocos;
}

// Todas as listas "polycards" do bloco, com o contexto (modelo de foto) de cada uma.
function listas(no, saida = []) {
  if (!no || typeof no !== "object") return saida;
  if (Array.isArray(no.polycards)) saida.push({ cartoes: no.polycards, contexto: no.polycard_context || {} });
  // Página de Ofertas: items[].card, com o contexto em polycardContext.
  if (Array.isArray(no.items) && no.items.some((i) => i?.card?.components)) {
    saida.push({ cartoes: no.items.map((i) => i?.card).filter(Boolean), contexto: no.polycardContext || no.polycard_context || {} });
  }
  for (const valor of Object.values(no)) listas(valor, saida);
  return saida;
}

function numero(valor) {
  const n = Number(valor);
  return Number.isFinite(n) && n > 0 ? Math.round(n * 100) / 100 : null;
}

function imagem(cartao, contexto) {
  const id = cartao?.pictures?.pictures?.[0]?.id;
  if (!FOTO.test(String(id || ""))) return null;
  return String(contexto.picture_template || IMAGEM_PADRAO)
    .replace("{square}", contexto.picture_square_default || "Q")
    .replace("{2x}", "_2X")
    .replace("{id}", id)
    .replace("{size}", contexto.picture_size_default || "AB")
    .replace("{sanitized_title}", "");
}

function endereco(meta, contexto) {
  const bruto = String(meta?.url || "").split(/[?#]/)[0];
  if (!bruto) return null;
  const url = /^https?:\/\//.test(bruto) ? bruto : `${contexto.url_prefix || "https://"}${bruto}`;
  try {
    const partes = new URL(url);
    if (partes.protocol !== "https:" || !/(^|\.)mercadolivre\.com\.br$/.test(partes.hostname)) return null;
    return `https://${partes.hostname}${partes.pathname}`;
  } catch {
    return null;
  }
}

// Loja oficial: o vendedor do cartão vem como "{label} por <Loja> {icon_cockade}",
// com o ícone de alt "Loja oficial". Sem o ícone, não é loja oficial.
export function lojaOficial(partes) {
  const vendedor = partes.find((p) => p?.type === "seller")?.seller || {};
  const valores = Array.isArray(vendedor.values) ? vendedor.values : [];
  const selo = valores.some((v) => v?.type === "icon" && /^loja oficial$/i.test(String(v?.icon?.alt_text || "")));
  if (!selo) return null;
  const nome = String(vendedor.text || "").match(/\bpor\s+(.+?)\s*\{icon_cockade\}/i)?.[1]
    || valores.find((v) => v?.type === "label")?.label?.text;
  const limpo = String(nome || "").replace(/[{}<>]/g, "").replace(/\s+/g, " ").trim().slice(0, 60);
  return limpo || null;
}

// Parcelas do cartão: "12x {price} sem juros" (só sem juros entra no post) e
// "ou {price_total} em outros meios" (o preço mostrado é o à vista).
export function condicoesDePagamento(preco = {}) {
  const parcelas = preco?.installments || {};
  const texto = String(parcelas.text || "");
  const valores = Array.isArray(parcelas.values) ? parcelas.values : [];
  const valor = numero(valores.find((v) => v?.key === "price")?.price?.value);
  const vezes = Number((texto.match(/(\d{1,2})x/) || [])[1]);
  return {
    installments: parcelas.no_interest === true && vezes >= 2 && valor ? { n: vezes, value: valor } : null,
    cash: /em outros meios/i.test(texto),
  };
}

// Cupom que o próprio cartão mostra (página de Ofertas): "R$ 183 com Cupom" é o
// preço já com ele; "R$ 8 OFF com Cupom", quanto ele tira. Não há código: a
// pessoa ativa na página do produto. "por seguir a loja" fica de fora.
export function cupomDoCartao(partes) {
  const promocoes = partes.flatMap((p) => (p?.type === "promotions" && Array.isArray(p.promotions) ? p.promotions : []));
  const cupom = promocoes.find((p) => p?.type === "coupon" && /^\{\w+\}( OFF)? com cupom$/i.test(String(p.text || "").trim()));
  const valor = numero(cupom?.values?.[0]?.price?.value);
  if (!valor) return null;
  return / OFF /i.test(cupom.text) ? { off: valor } : { price: valor };
}

export function lerCartao(cartao, contexto = {}) {
  const meta = cartao?.metadata || {};
  const partes = Array.isArray(cartao?.components) ? cartao.components : [];
  const titulo = partes.find((p) => p?.type === "title")?.title?.text;
  const preco = partes.find((p) => p?.type === "price")?.price || {};
  const atual = numero(preco.current_price?.value);
  // O preço "de" vem em price_labels ({previous_price}); previous_price fica
  // como reserva caso a página volte ao formato antigo.
  const rotulo = (Array.isArray(preco.price_labels) ? preco.price_labels : [])
    .flatMap((l) => (Array.isArray(l?.values) ? l.values : []))
    .find((v) => v?.key === "previous_price");
  const anterior = numero(rotulo?.price?.value ?? preco.previous_price?.value);
  // De que o preço depende vem num campo à parte: discount_complement nos mais
  // vendidos ("no Pix", "com Cupom") e unit_description na página de Ofertas.
  const complemento = [...(Array.isArray(preco.discount_complement?.values) ? preco.discount_complement.values : [])
    .map((v) => String(v?.label?.text || "")), String(preco.unit_description?.text || "")].join(" ");
  const produto = {
    id: String(meta.id || ""),
    product_id: ID.test(String(meta.product_id || "")) ? meta.product_id : null,
    title: String(titulo || "").replace(/\s+/g, " ").trim().slice(0, 300),
    price: atual,
    original_price: anterior && atual && anterior > atual ? anterior : null,
    image: imagem(cartao, contexto),
    url: endereco(meta, contexto),
    pix: /\bpix\b/i.test(complemento),
    with_coupon: /\bcom cupom\b/i.test(complemento),
    official_store: lojaOficial(partes),
    coupon: cupomDoCartao(partes),
    ...condicoesDePagamento(preco),
  };
  if (!ID.test(produto.id) || !produto.title || !produto.price || !produto.image || !produto.url) return null;
  return produto;
}

// Produtos da página, na ordem em que aparecem (posição = ranking de mais vendidos).
export function lerPagina(html, categoria) {
  const vistos = new Set();
  const produtos = [];
  for (const bloco of blocosDeDados(html)) {
    for (const { cartoes, contexto } of listas(bloco)) {
      for (const cartao of cartoes) {
        const produto = lerCartao(cartao, contexto);
        if (!produto || vistos.has(produto.id)) continue;
        vistos.add(produto.id);
        produtos.push({ ...produto, category: categoria, position: produtos.length + 1 });
      }
    }
  }
  return produtos;
}

export function pediuVerificacao(html, urlFinal = "") {
  return /account-verification|negative_traffic/.test(urlFinal) || /\/gz\/account-verification/.test(html.slice(0, 20000));
}
