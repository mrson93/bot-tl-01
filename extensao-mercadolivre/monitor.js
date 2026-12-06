// Preço e estoque de um produto de catálogo do Mercado Livre (/p/<id>), lidos
// dos dados estruturados que a própria página publica (JSON-LD "Product").
// Usado pelo monitor de preços: a API do Mercado Livre recusa (403) a lista de
// vendedores do catálogo desde 23/11/2026.

export const paginaDoProduto = (id) => `https://www.mercadolivre.com.br/p/${id}`;

function produtos(no, saida = []) {
  if (!no || typeof no !== "object") return saida;
  if (Array.isArray(no)) { for (const item of no) produtos(item, saida); return saida; }
  if (no["@type"] === "Product") saida.push(no);
  if (Array.isArray(no["@graph"])) produtos(no["@graph"], saida);
  // Produto com variações (cor, tamanho): cada uma é um "Product" com o próprio productID.
  if (Array.isArray(no.hasVariant)) produtos(no.hasVariant, saida);
  return saida;
}

function precoDaOferta(ofertas) {
  const lista = Array.isArray(ofertas) ? ofertas : [ofertas];
  let melhor = null;
  for (const oferta of lista) {
    if (!oferta || typeof oferta !== "object") continue;
    const valor = Number(oferta.price ?? oferta.lowPrice);
    if (!Number.isFinite(valor) || valor <= 0) continue;
    const disponivel = /InStock|LimitedAvailability|OnlineOnly/i.test(String(oferta.availability || ""));
    if (!melhor || (disponivel && !melhor.disponivel) || (disponivel === melhor.disponivel && valor < melhor.preco)) {
      melhor = { preco: valor, disponivel };
    }
  }
  return melhor;
}

// {preco, disponivel, nome} do produto `id` ou null. Página com variações:
// só a variação com o mesmo productID (a cor/tamanho monitorado); sem ela,
// nada (o preço de outra variação seria falso).
export function lerProduto(html, id = null) {
  const todos = [];
  for (const achado of String(html).matchAll(/<script[^>]*type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/g)) {
    try { produtos(JSON.parse(achado[1]), todos); } catch { /* bloco que não é JSON */ }
  }
  const alvo = String(id || "").toUpperCase();
  const comId = todos.filter((p) => String(p.productID || "").toUpperCase() === alvo);
  const candidatos = comId.length ? comId : (todos.length === 1 && !todos[0].productID ? todos : []);
  for (const produto of candidatos) {
    const oferta = precoDaOferta(produto.offers);
    if (oferta) return { ...oferta, nome: String(produto.name || "").replace(/\s+/g, " ").trim().slice(0, 200) || null };
  }
  return null;
}
