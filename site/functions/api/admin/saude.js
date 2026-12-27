import {requireAdmin} from '../../_admin.js';
import {json} from '../../_lib.js';

// Cada consulta lê poucas linhas, por chave; se uma tabela ainda não existe,
// só aquela parte fica vazia.
const CONSULTAS={
  bot:'SELECT dados,atualizado_em FROM saude_bot WHERE id=1',
  extensao:'SELECT tipo,ultimo_ok,ultimo_erro_em,ultimo_erro FROM ml_status LIMIT 20',
  computadores:'SELECT c.nome,c.visto_em,v.desde FROM extensao_computadores c LEFT JOIN extensao_vez v ON v.computador=c.id ORDER BY v.desde IS NULL,c.visto_em DESC LIMIT 4',
  banco:'SELECT dia,lidas,medido_em FROM uso_d1 ORDER BY dia DESC LIMIT 14',
  monitor:'SELECT lido_em FROM monitor_leituras ORDER BY id DESC LIMIT 1',
  fila:'SELECT COUNT(*) AS total FROM (SELECT 1 FROM monitor_fila LIMIT 500)',
  resumo:'SELECT calculado_em FROM offer_stats_meta WHERE id=1',
};

export async function onRequestGet({request,env}) {
  const auth=await requireAdmin(request,env);if(auth.response) return auth.response;
  const nomes=Object.keys(CONSULTAS);
  const linhas=Object.fromEntries(await Promise.all(nomes.map(async nome=>{
    try{return [nome,(await env.DB.prepare(CONSULTAS[nome]).all()).results||[]];}
    catch(error){if(!String(error?.message||error).toLowerCase().includes('no such table')) console.error(JSON.stringify({event:'painel_saude',parte:nome}));return [nome,null];}
  })));
  let bot=null;try{bot=linhas.bot?.[0]?{...JSON.parse(linhas.bot[0].dados),recebido_em:Number(linhas.bot[0].atualizado_em)}:null;}catch{/* retrato estragado: mostra como ausente */}
  return json({
    agora:Math.floor(Date.now()/1000),bot,
    extensao:linhas.extensao||[],
    computadores:linhas.computadores||[],
    banco:(linhas.banco||[]).reverse(),
    monitor_em:Number(linhas.monitor?.[0]?.lido_em)||null,
    monitor_fila:linhas.fila?Number(linhas.fila[0]?.total||0):null,
    resumo_em:Number(linhas.resumo?.[0]?.calculado_em)||null,
  });
}
