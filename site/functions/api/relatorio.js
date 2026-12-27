import {authorized,json,readJsonLimited} from '../_lib.js';

// O bot grava o resumo de cada dia para o painel administrativo.
//  POST (token do bot): {dias:[{data:'2026-12-26',dados:{...},texto?}]} → {gravados}
// Quem lê é /api/admin/relatorio, atrás do login.
const MAX_REQUEST_BYTES=400000,MAX_DIAS=40,MAX_DADOS=16000,MAX_TEXTO=12000;

// Só passam números, textos até `letras`, listas e objetos rasos.
export function limpar(valor,nivel=0,letras=200) {
  if(valor===null||typeof valor==='boolean') return valor;
  if(typeof valor==='number') return Number.isFinite(valor)?valor:null;
  if(typeof valor==='string') return valor.slice(0,letras);
  if(nivel>5||typeof valor!=='object') return null;
  if(Array.isArray(valor)) return valor.slice(0,40).map(item=>limpar(item,nivel+1,letras));
  return Object.fromEntries(Object.entries(valor).slice(0,60).map(([chave,item])=>[chave.slice(0,60),limpar(item,nivel+1,letras)]));
}

function dataValida(valor) {
  if(!/^\d{4}-\d{2}-\d{2}$/.test(String(valor||''))) return false;
  const data=new Date(`${valor}T00:00:00Z`);
  return !Number.isNaN(data.getTime())&&data.toISOString().startsWith(valor);
}

export async function onRequestPost({request,env}) {
  if(!await authorized(request,env.PUBLISH_TOKEN)) return json({error:'unauthorized'},401);
  let body;try{body=await readJsonLimited(request,MAX_REQUEST_BYTES);}catch(error){
    const grande=error?.message==='too_large';
    return json({error:grande?'too_large':'invalid_json'},grande?413:400);
  }
  const dias=Array.isArray(body?.dias)?body.dias:[];
  if(!dias.length||dias.length>MAX_DIAS) return json({error:'invalid_days'},400);
  const agora=Math.floor(Date.now()/1000),linhas=[];
  for(const dia of dias) {
    if(!dataValida(dia?.data)||!dia.dados||typeof dia.dados!=='object'||Array.isArray(dia.dados)) return json({error:'invalid_day'},400);
    const dados=JSON.stringify(limpar(dia.dados));
    if(dados.length>MAX_DADOS) return json({error:'day_too_large'},413);
    linhas.push([dia.data,dados,typeof dia.texto==='string'&&dia.texto?dia.texto.slice(0,MAX_TEXTO):null,agora]);
  }
  // Reenviar o mesmo dia não grava de novo; o histórico não apaga o texto.
  const gravar=env.DB.prepare(`INSERT INTO relatorio_diario(data,dados,texto,atualizado_em) VALUES(?,?,?,?)
    ON CONFLICT(data) DO UPDATE SET dados=excluded.dados,texto=COALESCE(excluded.texto,relatorio_diario.texto),atualizado_em=excluded.atualizado_em
    WHERE relatorio_diario.dados<>excluded.dados OR (excluded.texto IS NOT NULL AND excluded.texto IS NOT relatorio_diario.texto)`);
  await env.DB.batch(linhas.map(linha=>gravar.bind(...linha)));
  return json({gravados:linhas.length});
}
