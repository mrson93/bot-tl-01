// Escolhe, entre os produtos lidos na página Ofertas do Dia, os que vão para
// o bot: desconto calculado do preço "de" que a própria Amazon mostra, mínimo
// de compras no mês e um limite por leitura. Nada aqui inventa dado: produto
// sem preço "de", sem título ou sem foto da Amazon fica de fora.
const ASIN = /^[A-Z0-9]{10}$/;
const FOTO = /^https:\/\/[\w.-]*(?:media-amazon\.com|ssl-images-amazon\.com)\//;

export function precoBR(texto) {
  const achado = String(texto || "").match(/R\$\s*([\d.]+(?:,\d{1,2})?)/);
  if (!achado) return null;
  const valor = Number(achado[1].replace(/\./g, "").replace(",", "."));
  return Number.isFinite(valor) && valor > 0 ? valor : null;
}

// Cartão sem descrição na foto (comum em livros): o texto do link traz o
// cartão inteiro, "Nome60% offOfertas 12.12R$ 27,41...". Corta o que sobra.
const RESTO_DO_CARTAO = /\d{1,3}\s?%\s?off|Ofertas\s+\d{1,2}\.\d{1,2}|Termina\s+(?:amanh|em\b|hoje)|\bDe:\s*R\$|Pre[çc]o de capa|R\$\s?\d[\d.,]*R\$/i;

export function limparTitulo(titulo) {
  const texto = String(titulo || "").replace(/\s+/g, " ").trim();
  const achado = texto.match(RESTO_DO_CARTAO);
  return (achado ? texto.slice(0, achado.index) : texto).replace(/^[\s\-–|·,]+|[\s\-–|·,]+$/g, "");
}

export function escolherOfertas(itens, { descontoMin = 30, vendasMin = 0, max = 20 } = {}) {
  const vistos = new Set();
  const boas = [];
  for (const item of Array.isArray(itens) ? itens : []) {
    const asin = String(item?.asin || "");
    const titulo = limparTitulo(item?.title);
    const preco = precoBR(item?.price_text);
    const original = precoBR(item?.original_text);
    const foto = String(item?.image || "");
    if (!ASIN.test(asin) || vistos.has(asin) || titulo.length < 3 || !FOTO.test(foto)) continue;
    if (!preco || !original || original <= preco) continue;
    const desconto = Math.floor((1 - preco / original) * 100);
    const vendas = Number(item?.vendas) || 0;
    if (desconto < descontoMin || vendas < vendasMin) continue;
    vistos.add(asin);
    boas.push({
      asin,
      title: titulo.slice(0, 300),
      price: preco,
      original_price: original,
      discount: desconto,
      image: foto,
      sales_month: vendas,
      black_friday: item?.blackFriday === true,
      prime: item?.prime === true,
      low_days: Number.isInteger(item?.menorPrecoDias) && item.menorPrecoDias > 0 ? item.menorPrecoDias : 0,
    });
  }
  // Mais compras no mês primeiro; empate, maior desconto.
  boas.sort((a, b) => b.sales_month - a.sales_month || b.discount - a.discount);
  return boas.slice(0, Math.max(1, Math.min(60, Number(max) || 20)));
}

// Páginas das Ofertas do Dia em rodízio (uma por busca): a geral e as de
// categorias que mais vendem no canal. A página mostra só uns 16 produtos.
export const PAGINAS_OFERTAS = [
  "https://www.amazon.com.br/deals",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-electronics",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-home",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-kitchen",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-beauty",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-health-and-personal-care",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-fashion",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-eletro",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-sports",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-toys-and-games",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-pet-products",
  "https://www.amazon.com.br/deals?bubble-id=deals-collection-grocery",
];

// Nome curto da página para mensagens ("moda", "geral"), para saber qual
// página veio vazia ou não carregou.
export function nomeDaPagina(url) {
  const bolha = /deals-collection-([a-z-]+)/.exec(String(url || ""));
  return bolha ? bolha[1] : "geral";
}

export function paginaDaVez(rodizio) {
  return PAGINAS_OFERTAS[(Number(rodizio) || 0) % PAGINAS_OFERTAS.length];
}

// Busca automática: uma categoria a cada 20 min (as 12 em 4 h), a partir de
// 20% de desconto (o bot ainda exige 15% e confere o histórico) e até 40
// produtos por leitura.
export const PADRAO_BUSCA = { descontoAuto: 20, maxAuto: 40 };
const PADRAO_ANTIGO = { descontoAuto: 30, maxAuto: 20 };

// Quem salvou as opções com os padrões antigos (30% e 20) passa para os
// novos; valor escolhido à mão, diferente do antigo, fica como está.
export function migrarOpcoesBusca(salvas = {}) {
  const novas = {};
  for (const [chave, antigo] of Object.entries(PADRAO_ANTIGO)) {
    if (Number(salvas?.[chave]) === antigo) novas[chave] = PADRAO_BUSCA[chave];
  }
  return novas;
}
