import {requireAdmin} from '../../_admin.js';
import {json} from '../../_lib.js';

// 12 semanas mais as 12 anteriores, para o painel comparar os períodos.
export const DIAS=168;

export async function onRequestGet({request,env}) {
  const auth=await requireAdmin(request,env);if(auth.response) return auth.response;
  let linhas=[],ultimo=null;
  try {
    const [resumos,texto]=await env.DB.batch([
      env.DB.prepare('SELECT data,dados,atualizado_em FROM relatorio_diario ORDER BY data DESC LIMIT ?').bind(DIAS),
      env.DB.prepare('SELECT data,texto FROM relatorio_diario WHERE texto IS NOT NULL ORDER BY data DESC LIMIT 1'),
    ]);
    linhas=resumos.results||[];ultimo=(texto.results||[])[0]||null;
  } catch(error) {
    if(!String(error?.message||error).toLowerCase().includes('no such table')) throw error;
  }
  const dias=[];
  for(const linha of linhas) {try{dias.push({data:linha.data,...JSON.parse(linha.dados)});}catch{/* linha estragada não derruba o painel */}}
  return json({dias:dias.reverse(),atualizado_em:Number(linhas[0]?.atualizado_em)||null,relatorio:ultimo});
}
