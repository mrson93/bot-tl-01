import {safeUrl} from './_lib.js';
import {NUMERO,lerNumero} from './_story_numeros.js';

const SHORT_CODE=/^(?:[A-Za-z0-9]{8}|[a-f0-9]{16})$/;

const ir=(destino)=>new Response(null,{status:302,headers:{
  Location:destino,
  'Cache-Control':'no-store',
  'Referrer-Policy':'no-referrer',
}});

/** canaltabarato.com.br/237: o número impresso no Story. */
async function abrirNumero(env,slug) {
  const story=await lerNumero(env.DB,slug);
  const link=story&&safeUrl(story.link,env.ALLOWED_DESTINATION_HOSTS);
  if(!link) return ir('/stories');
  // O programa do Mercado Livre pede o endereço oficial sem encurtador: abre a
  // página do produto no site, e o botão de lá leva à loja.
  if(/(^|\.)(mercadolivre\.com\.br|meli\.la)$/.test(new URL(link).hostname)) {
    const pagina=await env.DB.prepare('SELECT id FROM offers WHERE id=?').bind(story.offer_id).first();
    return ir(pagina?`/oferta/${encodeURIComponent(story.offer_id)}`:'/stories');
  }
  return ir(link);
}

export function onRequestGet(context) {
  const slug=String(context.params.slug||'');
  // Banco fora (cota do dia): a página dos Stories tem cópia de reserva.
  if(NUMERO.test(slug)) return abrirNumero(context.env,slug).catch(()=>ir('/stories'));
  // Só os códigos do encurtador pertencem a esta rota. Qualquer outro nome
  // continua para os arquivos e páginas normais do site.
  if(!SHORT_CODE.test(slug)) return context.next();
  return ir(`https://go.canaltabarato.com.br/${slug}`);
}
