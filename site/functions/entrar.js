import {SITE,head,html,miniatura,money,responseHead,responseHtml,shorten} from './_site.js';
import {discoveryRows} from './_discovery.js';
import {CANAL_PADRAO,garantirTabelas,linkValido,versaoValida} from './_landing.js';

// Página de anúncio do canal (/entrar?v=a..d): um objetivo só, entrar no
// @CanalTaBarato. Cada versão muda o título e as provas; o botão leva ao link
// de convite da versão, para o bot contar quem entrou por ela. Fora do Google.
const SELOS={baixo:'🟢 Preço baixo',inflado:'',medio:'',alto:''};

export function textosDaVersao(versao,queda=null) {
  const comuns=['Preço conferido no histórico antes de postar','Cupons avisados na hora em que liberam','Grátis, sem spam e sem grupo bagunçado: é um canal'];
  if(versao==='b'){
    const titulo=queda?`Esse custava ${money(queda.antes)} e hoje sai por ${money(queda.agora)}.`:'Tem produto custando bem menos hoje do que semana passada.';
    return {titulo,lead:'A gente acompanha o preço todo dia e posta quando cai de verdade.',provas:comuns};
  }
  if(versao==='c') return {titulo:'Cupons do Mercado Livre e da Shopee avisados na hora em que liberam.',
    lead:'Lembrete 5 minutos antes, aviso quando libera e quando esgota.',provas:['Lembrete antes de cada cupom com hora marcada',comuns[0],comuns[2]]};
  if(versao==='d') return {titulo:'As melhores ofertas do dia no seu Telegram. Grátis.',
    lead:'Mercado Livre, Shopee, Amazon e AliExpress em um lugar só.',provas:comuns};
  return {titulo:'Ofertas que a gente confere antes de postar.',
    lead:'Se o desconto é falso, não vai pro canal.',provas:comuns};
}

function cartao(o) {
  const selo=SELOS[o.price_level]||'';
  return `<li class="lp-offer"><img src="${html(miniatura(o.image_url))}" alt="" loading="lazy" width="72" height="72"><span><strong>${html(shorten(o.title,70))}</strong><span class="lp-price">${html(money(o.price))}${selo?` · ${selo}`:''}</span></span></li>`;
}

export async function dadosDaPagina(env,versao,cache) {
  let ofertas=[],queda=null,link=CANAL_PADRAO,membros=0;
  try{
    const quedas=await discoveryRows(env,'drops',24,undefined,cache);
    const lows=await discoveryRows(env,'lows',24,undefined,cache);
    const vistas=new Set();
    ofertas=[...lows,...quedas].filter(o=>o?.image_url&&o.availability!=='unavailable'&&!vistas.has(o.id)&&vistas.add(o.id)).slice(0,3);
    const q=quedas.find(o=>Number(o.previous_price)>Number(o.price)*1.15);
    if(q) queda={antes:Number(q.previous_price),agora:Number(q.price)};
  }catch{ /* sem ofertas, a página continua de pé */ }
  try{
    await garantirTabelas(env.DB);
    const convite=await env.DB.prepare('SELECT link FROM lp_convites WHERE versao=?').bind(versao).first();
    if(linkValido(convite?.link)) link=convite.link;
    const info=await env.DB.prepare("SELECT valor,atualizado_em FROM lp_info WHERE chave='membros'").first();
    if(info&&Date.now()/1000-Number(info.atualizado_em)<7*86400) membros=Number(info.valor)||0;
  }catch{ /* sem banco: botão vai direto ao canal */ }
  return {ofertas,queda,link,membros};
}

export function paginaEntrar({versao,ofertas=[],queda=null,link=CANAL_PADRAO,membros=0,minimoMembros=1000,pixel=''}) {
  const t=textosDaVersao(versao,queda);
  const title='Canal Tá Barato no Telegram: ofertas conferidas';
  const description='Ofertas reais do Mercado Livre, Shopee, Amazon e AliExpress, com preço conferido no histórico. Grátis no Telegram.';
  const contador=membros>=minimoMembros?`<p class="lp-members">${membros.toLocaleString('pt-BR')} pessoas já recebem</p>`:'';
  const lista=ofertas.length?`<section class="lp-today"><h2>Algumas de hoje</h2><ul>${ofertas.map(cartao).join('')}</ul></section>`:'';
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical:`${SITE}/entrar`,indexable:false})}<script src="/entrar.js?v=20261208-1" defer></script></head><body class="lp-body" data-versao="${html(versao)}" data-pixel="${html(pixel)}"><main class="lp-page">
<p class="lp-brand">TÁ <strong>BARATO</strong> · canal no Telegram</p>
<h1>${html(t.titulo)}</h1>
<p class="lp-lead">${html(t.lead)}</p>
<a class="lp-cta" data-lp-cta href="${html(link)}" rel="noopener noreferrer">Entrar no canal</a>
${contador}
<ul class="lp-proofs">${t.provas.map(p=>`<li>✅ ${html(p)}</li>`).join('')}</ul>
${lista}
<a class="lp-cta lp-cta-bottom" data-lp-cta href="${html(link)}" rel="noopener noreferrer">Quero receber as ofertas</a>
<p class="lp-note">Grátis. Links oficiais das lojas; podemos ganhar comissão, sem custo para você. <a href="/privacidade">Privacidade</a></p>
</main>
<div class="lp-consent" data-lp-consent hidden><p>Usamos o Pixel da Meta para medir os anúncios. Você aceita?</p><button type="button" data-lp-aceitar>Aceitar</button><button type="button" data-lp-recusar>Recusar</button></div>
</body></html>`,200,'public, max-age=600, stale-while-revalidate=3600',false);
}

export async function onRequestGet({request,env}) {
  const versao=versaoValida(new URL(request.url).searchParams.get('v'));
  const dados=await dadosDaPagina(env,versao);
  const pixel=/^\d{8,20}$/.test(String(env.META_PIXEL_ID||''))?String(env.META_PIXEL_ID):'';
  const minimoMembros=Number(env.LP_MIN_MEMBROS)||1000;
  return paginaEntrar({versao,...dados,minimoMembros,pixel});
}

export async function onRequestHead(context) {
  return responseHead(await onRequestGet(context));
}
