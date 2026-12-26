// Histórico de 30 dias de cada oferta (dias observados, menor preço e média)
// guardado numa tabela pequena. As listas do site calculavam isso a cada
// visita, oferta por oferta: 20 a 50 mil linhas lidas por página e o D1
// passava do limite diário de 5 milhões (13/12/2026). Agora a conta roda no
// máximo uma vez a cada VALIDADE_S, e só um pedido por vez faz a conta.
// Cada oferta ganha um preço por dia: refazer a cada 6 h é mais que suficiente.
export const VALIDADE_S=6*3600;
export const JANELA_S=30*86400;

// Junta as colunas history_days, history_min e history_avg nas consultas.
export const JOIN_STATS='LEFT JOIN offer_stats s ON s.offer_id=o.id';
// Só as linhas da Shopee, pela chave da tabela (o bot usa a média de 30 dias).
export const FAIXA_SHOPEE="offer_id>='shopee_' AND offer_id<'shopee`'";
export const COLUNAS_STATS='COALESCE(s.dias,0) history_days,s.minimo history_min,s.media history_avg';

// Grava só a linha que mudou (meio centavo de folga na média). Apagar e refazer
// a tabela inteira era metade das 100 mil linhas que o D1 grátis deixa gravar
// por dia; passando disso, o banco para até 21h (26/12/2026).
export function consultaRecalculo(){
  return `INSERT INTO offer_stats(offer_id,dias,minimo,media)
    SELECT offer_id,COUNT(*),MIN(price),AVG(price) FROM offer_prices
    WHERE observed_at>=?1 GROUP BY offer_id
    ON CONFLICT(offer_id) DO UPDATE SET dias=excluded.dias,minimo=excluded.minimo,media=excluded.media
    WHERE offer_stats.dias<>excluded.dias OR offer_stats.minimo IS NOT excluded.minimo
      OR offer_stats.media IS NULL OR ABS(offer_stats.media-excluded.media)>=0.005`;
}

// Oferta que ficou sem nenhum preço na janela sai da tabela.
export function consultaLimpeza(){
  return `DELETE FROM offer_stats WHERE NOT EXISTS(
    SELECT 1 FROM offer_prices p WHERE p.offer_id=offer_stats.offer_id AND p.observed_at>=?1)`;
}

// Trava: só quem conseguir avançar o relógio da tabela faz a conta. Os demais
// pedidos (que chegam juntos quando a cópia vence) usam a cópia anterior.
export async function reservarRecalculo(db,tabelaMeta,agora,validade){
  const linha=await db.prepare(`INSERT INTO ${tabelaMeta}(id,calculado_em) VALUES(1,?1)
    ON CONFLICT(id) DO UPDATE SET calculado_em=?1 WHERE calculado_em<=?2
    RETURNING calculado_em`).bind(agora,agora-validade).first();
  return Boolean(linha);
}

export async function garantirStats(db,agora=Math.floor(Date.now()/1000)){
  await db.batch([
    db.prepare('CREATE TABLE IF NOT EXISTS offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER NOT NULL,minimo REAL,media REAL)'),
    db.prepare('CREATE TABLE IF NOT EXISTS offer_stats_meta(id INTEGER PRIMARY KEY CHECK(id=1),calculado_em INTEGER NOT NULL)'),
  ]);
  if(!await reservarRecalculo(db,'offer_stats_meta',agora,VALIDADE_S)) return false;
  try{
    // batch é uma transação: quem lê nunca vê a tabela pela metade.
    await db.batch([
      db.prepare(consultaLimpeza()).bind(agora-JANELA_S),
      db.prepare(consultaRecalculo()).bind(agora-JANELA_S),
    ]);
  }catch(erro){
    // Falhou (ex.: cota do dia): libera a trava para a próxima tentativa.
    await db.prepare('UPDATE offer_stats_meta SET calculado_em=0 WHERE id=1').run().catch(()=>{});
    throw erro;
  }
  return true;
}

// Para páginas: nunca derruba a página por causa do histórico.
export async function statsProntos(env){
  try{await garantirStats(env.DB);}catch{/* usa a cópia que houver */}
}
