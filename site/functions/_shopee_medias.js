// Média de 30 dias do preço de cada produto da Shopee (menor preço de cada
// dia), guardada numa tabela pequena. A conta lê o histórico inteiro (~50 mil
// linhas) e o bot pedia isso ~90 vezes por dia: passava do limite diário de
// leituras do D1 e o site inteiro dava 500 até a meia-noite UTC (12/12/2026).
// Agora a conta roda no máximo uma vez a cada VALIDADE_S.
export const VALIDADE_S=4*3600;

export function consultaRecalculo(){
  return `INSERT INTO shopee_medias(offer_id,media,dias)
    WITH h AS (
      SELECT p.offer_id, p.observed_on, MIN(p.price) AS preco
      FROM offer_prices p JOIN offers o ON o.id=p.offer_id
      WHERE o.source='Shopee' AND p.observed_on>=date(?1,'unixepoch','-3 hours','-30 days')
      GROUP BY p.offer_id, p.observed_on)
    SELECT offer_id, AVG(preco), COUNT(*) FROM h GROUP BY offer_id`;
}

// Cria as tabelas e recalcula se a cópia tiver mais de VALIDADE_S.
export async function garantirMedias(db,agora=Math.floor(Date.now()/1000)){
  await db.batch([
    db.prepare('CREATE TABLE IF NOT EXISTS shopee_medias(offer_id TEXT PRIMARY KEY,media REAL NOT NULL,dias INTEGER NOT NULL)'),
    db.prepare('CREATE TABLE IF NOT EXISTS shopee_medias_meta(id INTEGER PRIMARY KEY CHECK(id=1),calculado_em INTEGER NOT NULL)'),
  ]);
  const meta=await db.prepare('SELECT calculado_em FROM shopee_medias_meta WHERE id=1').first();
  if(meta&&agora-Number(meta.calculado_em)<VALIDADE_S) return false;
  // batch é uma transação: quem lê nunca vê a tabela vazia no meio da troca.
  await db.batch([
    db.prepare('DELETE FROM shopee_medias'),
    db.prepare(consultaRecalculo()).bind(agora),
    db.prepare('INSERT INTO shopee_medias_meta(id,calculado_em) VALUES(1,?) ON CONFLICT(id) DO UPDATE SET calculado_em=excluded.calculado_em').bind(agora),
  ]);
  return true;
}
