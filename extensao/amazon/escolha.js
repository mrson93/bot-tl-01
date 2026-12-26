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
  const texto = String(titulo || "").replace(/\s+/g, " ").trim()
    .replace(/^An[úu]ncio patrocinado\s*[–—:-]\s*/i, "");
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

// Páginas em rodízio (uma por leitura): a vitrine das Ofertas do Dia e buscas
// por palavra. Até 21/12/2026 eram 12 categorias das Ofertas do Dia, mas a
// Amazon ignora a categoria do endereço (bubble-id) e mostrava sempre os
// mesmos 16 produtos; a busca mostra 48. Tipos parecidos ficam separados para
// a reserva (até 12 h no site) ter sempre produtos variados.
const BUSCAS = ["perfume", "air fryer", "tenis", "racao", "creatina", "organizador",
  "maquiagem", "panela", "mochila", "whey", "protetor solar"];
// Palavras que entram em rodízio, dia a dia (desde a 2.5.0: com 11 fixas, quase
// metade das ofertas lidas já tinha saído no canal). Sem acento e sem número.
const OUTRAS_BUSCAS = ["fralda", "cafe", "fone bluetooth", "ventilador", "cafeteira", "parafusadeira",
  "brinquedo", "livro", "jogo de cama", "shampoo", "garrafa termica", "aspirador de po", "liquidificador",
  "relogio", "caixa de som", "camiseta", "toalha de banho", "hidratante corporal", "carregador",
  "ferramentas", "sabao liquido", "escova secadora", "smartwatch", "chaleira eletrica", "mala de viagem",
  "desodorante", "potes hermeticos", "lampada led", "jogo de tabuleiro"];
export const PALAVRAS = [...BUSCAS, ...OUTRAS_BUSCAS];
const paginaDaPalavra = (palavra) => `https://www.amazon.com.br/s?k=${encodeURIComponent(palavra)}`;
export const paginasCom = (palavras) => ["https://www.amazon.com.br/deals", ...palavras.map(paginaDaPalavra)];
export const PAGINAS_OFERTAS = paginasCom(BUSCAS);

// Sempre 11 buscas por dia, para a volta continuar em 4 h e o preço não
// envelhecer: as 5 que mais trouxeram produto novo na última vez e as 6 que
// estão há mais tempo sem ser lidas. No primeiro dia, sem medida, as de antes.
export const MELHORES_POR_DIA = 5;
export function palavrasDoDia(rendimento = {}) {
  const medidas = PALAVRAS.filter((p) => rendimento[p]);
  if (!medidas.length) return [...BUSCAS];
  const melhores = medidas.filter((p) => rendimento[p].novas > 0)
    .sort((a, b) => rendimento[b].novas - rendimento[a].novas).slice(0, MELHORES_POR_DIA);
  const outras = PALAVRAS.filter((p) => !melhores.includes(p))
    .sort((a, b) => String(rendimento[a]?.dia || "").localeCompare(String(rendimento[b]?.dia || "")));
  return [...melhores, ...outras].slice(0, BUSCAS.length);
}

// Produto novo = não enviado nos últimos 7 dias (o prazo do bot para repetir).
const VISTO_MS = 7 * 86400 * 1000;
export function contarNovas(asins, vistos = {}, agora = Date.now()) {
  const guardar = Object.fromEntries(Object.entries(vistos).filter(([, em]) => agora - em < VISTO_MS));
  let novas = 0;
  for (const asin of asins) {
    if (!guardar[asin]) { novas += 1; guardar[asin] = agora; }
  }
  return { novas, vistos: guardar };
}
// Busca traz de tudo, até vendedor sem histórico: só entra o que a própria
// Amazon diz ter 50+ compras no mês (o mesmo mínimo do bot nas outras lojas).
export const VENDAS_MIN_BUSCA = 50;

export const ehBusca = (url) => new URL(url).pathname === "/s";

// Nome curto da página ("geral", "busca-perfume"), para saber qual página
// rende, veio vazia ou não carregou. O site aceita só letras e hífen.
export function nomeDaPagina(url) {
  if (!ehBusca(url)) return "geral";
  return `busca-${(new URL(url).searchParams.get("k") || "").toLowerCase().replace(/[^a-z]+/g, "-")}`;
}

export function paginaDaVez(rodizio, paginas = PAGINAS_OFERTAS) {
  return paginas[(Number(rodizio) || 0) % paginas.length];
}

// Busca automática: uma página a cada 20 min (as 12 em 4 h), a partir de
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
