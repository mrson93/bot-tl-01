// A fresh catalog entry is useful to visitors, but should not become a search
// landing page until its own price history adds information beyond the retailer.
export const MIN_PRICE_HISTORY_DAYS=7;
export const MIN_COLLECTION_OFFERS=3;
// AdSense recusou o site por "conteúdo de baixo valor" (19/10/2026): 87% das
// páginas no índice eram ofertas curtas, com metade do texto igual entre elas,
// e lojas pequenas quase vazias. Desde 17/12/2026 as ofertas ficam fora da
// busca (continuam abertas para quem chega pelos posts) e só as lojas grandes
// entram. OFFERS_IN_INDEX=true volta ao critério antigo (7 dias de histórico).
export const OFFERS_IN_INDEX=false;
export const MIN_STORE_OFFERS=20;
// Raio-X dos descontos: só entra na busca com 4 semanas para comparar.
export const MIN_RAIO_X=4;

export function indexableOffer(offer,observations,emIndice=OFFERS_IN_INDEX) {
  return Boolean(emIndice)&&offer?.availability==='active'&&Number(observations)>=MIN_PRICE_HISTORY_DAYS;
}

export function indexableStore(count) {
  return Number(count)>=MIN_STORE_OFFERS;
}

export function indexableCollection(count) {
  return Number(count)>=MIN_COLLECTION_OFFERS;
}
