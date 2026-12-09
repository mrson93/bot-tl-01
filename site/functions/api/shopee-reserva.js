import {authorized,json} from '../_lib.js';

// Reserva da Shopee para o bot (Python): quando a busca geral da API falha,
// o bot usa produtos que já estão no site, com preço lido todo dia pela
// consulta exata (que segue funcionando) e queda real sobre a média de 30 dias.
// O bot confere o preço na hora, pela API, antes de postar.
export const QUEDA_MINIMA=0.10;
export const DIAS_MINIMOS=5;
export const LIMITE_PADRAO=20;

export function consultaReserva(){
  return `WITH h AS (
      SELECT p.offer_id, p.observed_on, MIN(p.price) AS preco
      FROM offer_prices p JOIN offers o ON o.id=p.offer_id
      WHERE o.source='Shopee' AND p.observed_on>=date(?1,'unixepoch','-3 hours','-30 days')
      GROUP BY p.offer_id, p.observed_on),
    m AS (SELECT offer_id, COUNT(*) AS dias, AVG(preco) AS media FROM h GROUP BY offer_id)
    SELECT o.id, o.title, o.price, o.discount, o.rating, o.sales, m.media, m.dias
    FROM offers o JOIN m ON m.offer_id=o.id
    WHERE o.source='Shopee' AND o.availability='active' AND o.price>0
      AND COALESCE(o.last_checked_at,0)>=?1-172800
      AND COALESCE(o.published_at,0)<?1-604800
      AND (o.rating IS NULL OR o.rating>=4)
      AND m.dias>=?2 AND o.price<=m.media*(1-?3)
    ORDER BY o.price/m.media ASC LIMIT ?4`;
}

export function itemDaReserva(linha){
  const preco=Number(linha.price), media=Number(linha.media);
  if(!/^shopee_\d+_\d+$/.test(String(linha.id||''))||!(preco>0)||!(media>0)) return null;
  return {
    oferta_id:String(linha.id), titulo:String(linha.title||'').slice(0,300), preco,
    media_30d:Math.round(media*100)/100, queda:Math.round((1-preco/media)*1000)/10,
    dias:Number(linha.dias)||0,
  };
}

export async function onRequestGet({request,env}){
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  const pedido=Number(new URL(request.url).searchParams.get('limite'));
  const limite=Number.isInteger(pedido)&&pedido>0&&pedido<=50?pedido:LIMITE_PADRAO;
  const agora=Math.floor(Date.now()/1000);
  const {results}=await env.DB.prepare(consultaReserva()).bind(agora,DIAS_MINIMOS,QUEDA_MINIMA,limite).all();
  return json({itens:(results||[]).map(itemDaReserva).filter(Boolean)});
}
