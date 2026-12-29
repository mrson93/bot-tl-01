// Histórico de 30 dias de cada oferta (dias observados, menor preço e média)
// guardado numa tabela pequena. As listas do site calculavam isso a cada
// visita, oferta por oferta: 20 a 50 mil linhas lidas por página e o D1
// passava do limite diário de 5 milhões (13/12/2026). Agora a conta roda no
// máximo uma vez a cada VALIDADE_S, e só um pedido por vez faz a conta.
// Cada oferta ganha um preço por dia: refazer a cada 8 h é mais que suficiente.
export const VALIDADE_S=8*3600;
export const JANELA_S=30*86400;
// O preço normal (_veredito.js) olha 90 dias, sem contar hoje: só muda quando
// vira o dia. Por isso é refeito uma vez por dia, na primeira conta do dia.
export const JANELA_NORMAL_S=90*86400;

// Junta as colunas history_* nas consultas.
export const JOIN_STATS='LEFT JOIN offer_stats s ON s.offer_id=o.id';
// Só as linhas da Shopee, pela chave da tabela (o bot usa a média de 30 dias).
export const FAIXA_SHOPEE="offer_id>='shopee_' AND offer_id<'shopee`'";
export const COLUNAS_STATS='COALESCE(s.dias,0) history_days,s.minimo history_min,s.media history_avg,s.normal history_normal,COALESCE(s.dias_normal,0) history_normal_days';

// Grava só a linha que mudou (meio centavo de folga na média). Apagar e refazer
// a tabela inteira era metade das 100 mil linhas que o D1 grátis deixa gravar
// por dia; passando disso, o banco para até 21h (26/12/2026).
export function consultaRecalculo(){
  return `INSERT INTO offer_stats(offer_id,dias,minimo,media)
    SELECT offer_id,COUNT(*),MIN(price),AVG(price) FROM offer_prices WHERE observed_at>=?1 GROUP BY offer_id
    ON CONFLICT(offer_id) DO UPDATE SET dias=excluded.dias,minimo=excluded.minimo,media=excluded.media
    WHERE offer_stats.dias<>excluded.dias OR offer_stats.minimo IS NOT excluded.minimo
      OR offer_stats.media IS NULL OR ABS(offer_stats.media-excluded.media)>=0.005`;
}

// Mediana dos dias anteriores a hoje: a lista ordenada de cada oferta e o valor
// (ou os dois valores) do meio. Com funções de janela a mesma conta lia 442 mil
// linhas; assim lê 126 mil (medido no D1 em 28/12/2026).
// ?1 = início dos 90 dias, ?2 = começo do dia de hoje.
// soNovas: só quem ainda não tem preço normal, como a oferta que acabou de
// entrar no site trazendo os dias do caderno.
export function consultaNormal(soNovas=false){
  return `UPDATE offer_stats SET normal=x.normal,dias_normal=x.n
    FROM (SELECT offer_id,n,ROUND((json_extract(j,'$['||((n-1)/2)||']')+json_extract(j,'$['||(n/2)||']'))/2,2) normal
      FROM (SELECT offer_id,COUNT(*) n,json_group_array(price) j
        FROM (SELECT offer_id,price FROM offer_prices WHERE observed_at>=?1 AND observed_at<?2${
          soNovas?' AND offer_id IN(SELECT offer_id FROM offer_stats WHERE normal IS NULL)':''} ORDER BY offer_id,price)
        GROUP BY offer_id)) x
    WHERE x.offer_id=offer_stats.offer_id AND (offer_stats.normal IS NOT x.normal OR offer_stats.dias_normal IS NOT x.n)`;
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
  const preparo=await db.batch([
    db.prepare('CREATE TABLE IF NOT EXISTS offer_stats(offer_id TEXT PRIMARY KEY,dias INTEGER NOT NULL,minimo REAL,media REAL,normal REAL,dias_normal INTEGER)'),
    db.prepare('CREATE TABLE IF NOT EXISTS offer_stats_meta(id INTEGER PRIMARY KEY CHECK(id=1),calculado_em INTEGER NOT NULL)'),
    db.prepare('SELECT calculado_em FROM offer_stats_meta WHERE id=1'),
  ]);
  const anterior=Number(preparo?.[2]?.results?.[0]?.calculado_em)||0,hoje=agora-(agora-3*3600)%86400;
  if(!await reservarRecalculo(db,'offer_stats_meta',agora,VALIDADE_S)) return false;
  try{
    // batch é uma transação: quem lê nunca vê a tabela pela metade.
    await db.batch([
      db.prepare(consultaLimpeza()).bind(agora-JANELA_S),
      db.prepare(consultaRecalculo()).bind(agora-JANELA_S),
      db.prepare(consultaNormal(anterior>=hoje)).bind(agora-JANELA_NORMAL_S,hoje),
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
