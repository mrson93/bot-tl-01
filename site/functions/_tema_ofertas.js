// Ofertas do catálogo dentro das matérias do blog, com o preço de agora.
// A lista de produtos de cada assunto é refeita no máximo a cada 12 h e guarda
// só os códigos; preço, disponibilidade e histórico são lidos na hora.
import {semAcento} from './_busca_texto.js';
import {COLUNAS_STATS,JOIN_STATS} from './_offer_stats.js';
import {html,money,offerPath,shorten,tituloLimpo} from './_site.js';
import {nivelDoPreco} from './_veredito.js';

const VALIDADE_S=12*3600;
export const PRECO_RECENTE_S=3*86400;
const MAXIMO_IDS=60;
export const MINIMO_NO_BLOCO=3;
const MAXIMO_NO_BLOCO=6;
export const SLUG_CREATINA='tipos-de-creatina';

// `busca`: pedaços sem acento para o LIKE. `termos`: um deles precisa estar no
// começo do título. `max` é o mesmo valor do endereço do guia (guias.py).
const ACESSORIOS=['suporte','nicho','prateleira','organizador','capa','capinha','pelicula','adesivo','refil','peca de reposicao','kit acessorios','case para','bolsa para','tampa para','compativel'];
export const TEMAS={
  [SLUG_CREATINA]:{nome:'creatina',plural:'creatinas',busca:['creatin'],termos:['creatina','creatine'],excluir:['hidratacao','cabelo','cabelos','capilar','queratina','shampoo'],semAcessorios:false},
  'melhor-air-fryer-ate-600-reais':{nome:'air fryer',plural:'air fryers',max:600,busca:['air fryer','airfryer','fritadeira'],termos:['air fryer','airfryer','fritadeira eletrica'],excluir:['forma','papel','pincel','cesto para','silicone','forro']},
  'melhor-fone-bluetooth-ate-200-reais':{nome:'fone bluetooth',plural:'fones bluetooth',max:200,busca:['fone'],termos:['fone','fones','earbuds'],excluir:['cabo','adaptador','espuma','ponteira','microfone'],exige:['bluetooth','sem fio','tws']},
  'melhor-power-bank-ate-150-reais':{nome:'power bank',plural:'power banks',max:150,busca:['power bank','powerbank','carregador port'],termos:['power bank','powerbank','carregador portatil'],excluir:['cabo','caixa']},
  'melhor-smartwatch-ate-300-reais':{nome:'smartwatch',plural:'smartwatches',max:300,busca:['smartwatch','rel_gio inteligente'],termos:['smartwatch','relogio inteligente'],excluir:['pulseira','carregador']},
  'melhor-aspirador-vertical-ate-500-reais':{nome:'aspirador vertical',plural:'aspiradores',max:500,busca:['aspirador'],termos:['aspirador'],excluir:['filtro','saco','escova para','automotivo','portatil para carro','robo']},
  'melhor-ventilador-ate-300-reais':{nome:'ventilador',plural:'ventiladores',max:300,busca:['ventilador'],termos:['ventilador'],excluir:['helice','motor','grade','peca']},
  'melhor-parafusadeira-ate-400-reais':{nome:'parafusadeira',plural:'parafusadeiras',max:400,busca:['parafusadeira'],termos:['parafusadeira'],excluir:['broca','bit','bateria para','carregador para','maleta para']},
  'melhor-liquidificador-ate-300-reais':{nome:'liquidificador',plural:'liquidificadores',max:300,busca:['liquidificador'],termos:['liquidificador'],excluir:['copo para','jarra para','lamina','faca para']},
  'melhor-garrafa-termica-ate-150-reais':{nome:'garrafa térmica',plural:'garrafas térmicas',max:150,busca:['garrafa'],termos:['garrafa termica'],excluir:['alca para']},
  'melhor-mochila-para-notebook-ate-200-reais':{nome:'mochila para notebook',plural:'mochilas para notebook',max:200,busca:['mochila'],termos:['mochila'],excluir:['chaveiro','capa de chuva'],exige:['notebook','laptop']},
};

export const normalizar=texto=>semAcento(texto).toLowerCase().replace(/[^a-z0-9.,]+/g,' ').trim();
const contem=(texto,termo)=>` ${texto.replace(/[.,]+(?= |$)/g,'')} `.includes(` ${termo} `);
const INICIO_PALAVRAS=6;

export function doTema(tema,oferta) {
  const titulo=normalizar(oferta?.title),preco=Number(oferta?.price),inicio=titulo.split(' ').slice(0,INICIO_PALAVRAS).join(' ');
  if(!(preco>0)||tema.max&&(preco>tema.max||preco<tema.max*.15)) return false;
  if(!tema.termos.some(termo=>contem(inicio,termo))) return false;
  if(tema.exige&&!tema.exige.some(termo=>contem(titulo,termo))) return false;
  return ![...tema.excluir,...(tema.semAcessorios===false?[]:ACESSORIOS)].some(termo=>contem(titulo,termo));
}

/** O guia que fala deste produto, ou null. */
export const temaDoProduto=oferta=>Object.keys(TEMAS).find(slug=>doTema(TEMAS[slug],oferta))||null;

async function idsDoTema(db,slug,agora) {
  const guardada=await db.prepare('SELECT calculado_em,ids FROM guia_catalogo WHERE slug=?').bind(slug).first();
  const atuais=()=>{try{return JSON.parse(guardada?.ids||'[]');}catch{return [];}};
  if(guardada&&Number(guardada.calculado_em)>agora-VALIDADE_S) return atuais();
  // Só um pedido por vez refaz a lista; os outros usam a anterior.
  const vez=await db.prepare(`INSERT INTO guia_catalogo(slug,calculado_em,ids) VALUES(?1,?2,'[]')
    ON CONFLICT(slug) DO UPDATE SET calculado_em=?2 WHERE calculado_em<=?3 RETURNING slug`).bind(slug,agora,agora-VALIDADE_S).first();
  if(!vez) return atuais();
  try{
    const tema=TEMAS[slug],likes=tema.busca.map((_,i)=>`title LIKE ?${i+4}`).join(' OR ');
    const linhas=await db.prepare(`SELECT id,title,price FROM offers WHERE availability='active'
      AND COALESCE(last_seen_at,published_at)>=?1 AND price BETWEEN ?2 AND ?3 AND (${likes})
      ORDER BY COALESCE(last_seen_at,published_at) DESC LIMIT 400`)
      .bind(agora-PRECO_RECENTE_S,tema.max?tema.max*.15:1,tema.max||100000,...tema.busca.map(b=>`%${b}%`)).all();
    const ids=(linhas.results||[]).filter(o=>doTema(tema,o)).slice(0,MAXIMO_IDS).map(o=>o.id);
    await db.prepare('UPDATE guia_catalogo SET ids=? WHERE slug=?').bind(JSON.stringify(ids),slug).run();
    return ids;
  }catch(erro){
    await db.prepare('UPDATE guia_catalogo SET calculado_em=0 WHERE slug=?').bind(slug).run().catch(()=>{});
    throw erro;
  }
}

/** Ofertas vivas do assunto. Nunca derruba a matéria: na falha, volta vazio. */
export async function ofertasDoTema(env,slug,agora=Math.floor(Date.now()/1000)) {
  if(!TEMAS[slug]) return [];
  try{
    const ids=await idsDoTema(env.DB,slug,agora);
    if(!ids.length) return [];
    const linhas=await env.DB.prepare(`SELECT o.id,o.title,o.price,o.source,o.shop,o.image_url,COALESCE(o.last_seen_at,o.published_at) visto_em,${COLUNAS_STATS}
      FROM offers o ${JOIN_STATS} WHERE o.id IN (${ids.map(()=>'?').join(',')}) AND o.availability='active'`).bind(...ids).all();
    return (linhas.results||[]).filter(o=>Number(o.visto_em)>=agora-PRECO_RECENTE_S&&doTema(TEMAS[slug],o));
  }catch(erro){console.error('Ofertas do guia indisponíveis',erro);return [];}
}

const pct=v=>Math.abs(v).toLocaleString('pt-BR',{maximumFractionDigits:0});
const dia=s=>new Date(Number(s)*1000).toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit'});

// Mesma regra do selo e da página da oferta (_veredito.js).
export function textoHistorico(oferta) {
  const nivel=nivelDoPreco(oferta.price,oferta.history_normal,oferta.history_normal_days);
  if(!nivel) return '';
  if(nivel==='medio') return 'No preço normal';
  return `${pct((oferta.price/oferta.history_normal-1)*100)}% ${nivel==='baixo'?'abaixo':'acima'} do preço normal`;
}

const palavras=titulo=>new Set(normalizar(titulo).split(' ').filter(p=>p.length>2));
function parecido(a,b) {
  const x=palavras(a.title),y=palavras(b.title),iguais=[...x].filter(p=>y.has(p)).length;
  return iguais/Math.max(1,Math.min(x.size,y.size))>=.7;
}

const diferenca=o=>nivelDoPreco(o.price,o.history_normal,o.history_normal_days)?o.price/o.history_normal-1:null;

/** Até 6, do melhor preço contra o próprio normal; revezando as lojas. */
export function melhoresDoTema(ofertas,limite=MAXIMO_NO_BLOCO) {
  const fila=[...ofertas].sort((a,b)=>(diferenca(a)??0)-(diferenca(b)??0)||Number(a.price)-Number(b.price));
  const escolhidas=[],porLoja={};
  for(const teto of [2,limite]) for(const oferta of fila) {
    if(escolhidas.length>=limite) break;
    if(escolhidas.includes(oferta)||(porLoja[oferta.source]||0)>=teto||escolhidas.some(e=>parecido(e,oferta))) continue;
    escolhidas.push(oferta);porLoja[oferta.source]=(porLoja[oferta.source]||0)+1;
  }
  return escolhidas;
}

const irParaLoja=(oferta,texto)=>`<a class="buy offer-cta" href="/go/${encodeURIComponent(oferta.id)}" target="_blank" rel="nofollow sponsored noopener"><span>${html(texto)}</span><b aria-hidden="true">→</b></a>`;

export function blocoDoTema(slug,ofertas) {
  const tema=TEMAS[slug];
  if(!tema||slug===SLUG_CREATINA) return '';
  const lista=melhoresDoTema(ofertas);
  if(lista.length<MINIMO_NO_BLOCO) return '';
  const cartoes=lista.map(o=>{const historico=textoHistorico(o);
    return `<article class="article-offer live-offer"><a href="${html(offerPath(o))}" tabindex="-1" aria-hidden="true"><img src="${html(o.image_url)}" alt="" loading="lazy"></a><div><span>${html(o.source)}</span><h3><a href="${html(offerPath(o))}">${html(shorten(tituloLimpo(o),90))}</a></h3><strong>${html(money(o.price))}</strong><small>${historico?`${html(historico)} · `:''}lido em ${html(dia(o.visto_em))}</small>${irParaLoja(o,'Ver na loja')}</div></article>`;}).join('');
  return `<section class="article-products live-offers"><p class="eyebrow">PREÇO DE AGORA</p><h2>${html(tema.plural[0].toUpperCase()+tema.plural.slice(1))} no nosso catálogo hoje</h2><p class="affiliate-note">Os preços mudam sozinhos aqui quando mudam na loja. Os links podem gerar comissão para o Tá Barato, sem custo adicional para você.</p><div>${cartoes}</div></section>`;
}

// ---- Creatina: preço por dose -------------------------------------------

export const DOSE_G=3;
// Só pote de pó puro. A mesma regra está em thread_semanal.py, e
// tests/creatina_titulos.json confere se as duas concordam.
const FORA=/\b(kit|combo|pack|caps\w*|comprimidos?|tabletes?|gom\w+|gumm\w+|balas?|whey|beta|pre|sabor\w*|gourmet|coqueteleira|hipercal\w*|bcaa|glutamina|hmb|taurina|\d+\s*(?:x|un|unidades|potes|frascos)|cabelos?|capilar|hidratacao|queratina|shampoo|mascara|morango|limao|lemonade|melancia|uva|laranja|abacaxi|maracuja|frutas|tangerina|cereja|maca|baunilha|chocolate|acai|7 ?belo)\b|\+/;

/** Gramas do pote, ou null se o título não permite a conta. */
export function gramasDeCreatina(titulo) {
  const texto=semAcento(titulo).toLowerCase().replace(/\b(?:sabor )?sem sabor\b/g,'');
  if(!/creatin/.test(texto)||FORA.test(texto)) return null;
  const pesos=new Set([...texto.matchAll(/(\d+(?:[.,]\d+)?)\s*(kg|gr?s?|gramas)\b/g)]
    .map(m=>Number(m[1].replace(',','.'))*(m[2]==='kg'?1000:1)).filter(g=>g>=100));
  return pesos.size===1?[...pesos][0]:null;
}

const mediana=valores=>{const v=[...valores].sort((a,b)=>a-b),m=Math.floor(v.length/2);return v.length%2?v[m]:(v[m-1]+v[m])/2;};
const TAMANHOS=[['Até 250 g',100,250],['300 g',251,400],['500 a 600 g',401,700],['900 g a 1 kg',701,1100]];
const peso=g=>g>=1000?`${(g/1000).toLocaleString('pt-BR')} kg`:`${g} g`;

export function analisarCreatinas(ofertas) {
  const potes=[];
  for(const o of ofertas) {
    const gramas=gramasDeCreatina(o.title);
    if(!gramas) continue;
    const pote={...o,gramas,dose:Number(o.price)/(gramas/DOSE_G),creapure:/creapure/i.test(o.title)};
    // O mesmo pote repetido na mesma loja, com o mesmo preço, conta uma vez.
    if(!potes.some(p=>p.source===pote.source&&p.gramas===gramas&&Math.abs(p.price-pote.price)<.01)) potes.push(pote);
  }
  potes.sort((a,b)=>a.dose-b.dose);
  const comuns=potes.filter(p=>!p.creapure),creapure=potes.filter(p=>p.creapure);
  return {potes,creapure,
    mediana:comuns.length?mediana(comuns.map(p=>p.dose)):null,
    tamanhos:TAMANHOS.map(([nome,min,max])=>{const g=comuns.filter(p=>p.gramas>=min&&p.gramas<=max);
      return g.length<2?null:{nome,potes:g.length,preco:mediana(g.map(p=>Number(p.price))),dose:mediana(g.map(p=>p.dose))};}).filter(Boolean)};
}

const TIPOS=[
  ['Monohidratada','Creatina ligada a uma molécula de água','É a forma mais estudada e costuma ser a mais barata','Para a maioria das compras'],
  ['Micronizada','A mesma monohidratada, em pó mais fino','Mistura melhor no líquido e deixa menos grãos no fundo','Quem se incomoda com o pó no fundo do copo'],
  ['Creapure','Marca de monohidratada feita na Alemanha pela Alzchem','Muda a origem da matéria-prima, não o tipo de creatina','Quem aceita pagar mais pela origem'],
  ['HCl (cloridrato)','Creatina ligada a ácido clorídrico','Dissolve com mais facilidade; não se mostrou superior nos estudos','Compare a dose do rótulo antes de pagar mais'],
];
const TIPOS_HTML=`<div class="article-table-wrap" tabindex="0" aria-label="Tipos de creatina"><table class="article-comparison types-table"><thead><tr><th>Tipo</th><th>O que é</th><th>O que muda</th><th>Para quem</th></tr></thead><tbody>${TIPOS.map(([tipo,oque,muda,quem])=>`<tr><th scope="row">${tipo}</th><td data-label="O que é">${oque}</td><td data-label="O que muda">${muda}</td><td data-label="Para quem">${quem}</td></tr>`).join('')}</tbody></table></div>`;

/** Trechos vivos da matéria da creatina. Com poucos potes, ficam vazios. */
export function blocosCreatina(ofertas,agora=Math.floor(Date.now()/1000)) {
  const poucos='<p>Hoje temos poucos potes com preço lido nos últimos dias, então não mostramos a conta. Ela volta sozinha quando houver mais.</p>';
  const vazio={'{{creatina-tipos}}':TIPOS_HTML,'{{creatina-hoje}}':'','{{creatina-tamanhos}}':poucos,'{{creatina-ranking}}':poucos,'{{creatina-creapure}}':''};
  const a=analisarCreatinas(ofertas);
  if(a.potes.length<5) return vazio;
  const barato=a.potes[0],caro=a.potes.at(-1),lojas=[...new Set(a.potes.map(p=>p.source))].sort();
  const nomes=lojas.length>1?`${lojas.slice(0,-1).join(', ')} e ${lojas.at(-1)}`:lojas[0];
  const tabela=(rotulo,cabecalho,linhas)=>`<div class="article-table-wrap" tabindex="0" aria-label="${html(rotulo)}"><table class="article-comparison dose-table"><thead><tr>${cabecalho.map(c=>`<th>${html(c)}</th>`).join('')}</tr></thead><tbody>${linhas.join('')}</tbody></table></div>`;
  return {
    '{{creatina-tipos}}':TIPOS_HTML,
    '{{creatina-hoje}}':`<aside class="dose-now"><p class="eyebrow">HOJE, ${html(dia(agora))}</p><p>Comparamos <b>${a.potes.length} potes</b> de creatina em pó puro (${html(nomes)}). A dose de ${DOSE_G} g vai de <b>${html(money(barato.dose))}</b> a <b>${html(money(caro.dose))}</b>.${a.mediana?` Metade das comuns custa até <b>${html(money(a.mediana))}</b> por dose.`:''}</p></aside>`,
    '{{creatina-tamanhos}}':a.tamanhos.length<2?poucos:tabela('Preço por tamanho do pote',['Tamanho do pote','Potes comparados','Preço do meio','Por dose de 3\u00a0g'],
      a.tamanhos.map(t=>`<tr><th scope="row">${html(t.nome)}</th><td data-label="Potes comparados">${t.potes}</td><td data-label="Preço do meio">${html(money(t.preco))}</td><td data-label="Por dose de 3&nbsp;g"><strong>${html(money(t.dose))}</strong></td></tr>`)),
    '{{creatina-ranking}}':tabela('Menor preço por dose',['Produto','Pote','Preço','Por dose de 3\u00a0g'],
      a.potes.slice(0,10).map(p=>`<tr><th scope="row"><a href="${html(offerPath(p))}">${html(shorten(tituloLimpo(p),80))}</a><a class="dose-buy" href="/go/${encodeURIComponent(p.id)}" target="_blank" rel="nofollow sponsored noopener">Ver na loja (${html(p.source)}) ↗</a></th><td data-label="Pote">${html(peso(p.gramas))}</td><td data-label="Preço">${html(money(p.price))}<small>lido em ${html(dia(p.visto_em))}</small></td><td data-label="Por dose de 3&nbsp;g"><strong>${html(money(p.dose))}</strong></td></tr>`)),
    '{{creatina-creapure}}':a.creapure.length&&a.mediana?`<p>No nosso catálogo de hoje, ${a.creapure.length===1?`a creatina com selo Creapure custa <strong>${html(money(a.creapure[0].dose))}</strong> por dose`:`as ${a.creapure.length} creatinas com selo Creapure custam de <strong>${html(money(a.creapure[0].dose))}</strong> a <strong>${html(money(a.creapure.at(-1).dose))}</strong> por dose`}. Nas comuns, o preço do meio é ${html(money(a.mediana))}.</p>`:'',
  };
}

// ---- Ligações entre as páginas ------------------------------------------

const familia=categoria=>/celular/i.test(categoria||'')?'celular':/pr[aá]tico|entenda/i.test(categoria||'')?'pratico':'compra';

/** Três matérias do mesmo assunto (as seguintes na lista, para todas receberem link) e um guia prático. */
export function materiasLigadas(posts,atual,quantidade=3) {
  const minha=familia(atual.category),iguais=posts.filter(p=>familia(p.category)===minha),aqui=iguais.findIndex(p=>p.slug===atual.slug);
  const seguintes=iguais.map((_,i)=>iguais[(aqui+1+i)%iguais.length]).filter(p=>p.slug!==atual.slug).slice(0,quantidade);
  const pratico=minha==='pratico'?posts.find(p=>familia(p.category)==='compra'):posts.find(p=>familia(p.category)==='pratico');
  return [...seguintes,...(pratico?[pratico]:[])];
}

export async function leiaTambem(env,post) {
  let posts=[];
  try{const r=await env.DB.prepare("SELECT slug,title,category FROM blog_posts WHERE status='published' AND published_at<=? ORDER BY published_at DESC,slug LIMIT 100").bind(Math.floor(Date.now()/1000)).all();posts=r.results||[];}catch{}
  const jaTem=/^## Leia também/m.test(post.body_markdown||''),lista=jaTem?[]:materiasLigadas(posts,post);
  return `<nav class="read-next" aria-label="Continue lendo">${lista.length?`<h2>Leia também</h2><ul>${lista.map(p=>`<li><a href="/blog/${html(p.slug)}">${html(p.title)}</a></li>`).join('')}</ul>`:''}<p><a href="/quedas-de-preco">Quedas de preço</a><a href="/achados">Achados do Instagram</a><a href="/alertas">Criar alerta de preço</a></p></nav>`;
}

/** Link da página do produto para o guia do assunto, se ele estiver no ar. */
export async function linkDoGuia(env,oferta) {
  const slug=temaDoProduto(oferta);
  if(!slug) return '';
  try{
    const post=await env.DB.prepare("SELECT title FROM blog_posts WHERE slug=? AND status='published'").bind(slug).first();
    return post?`<p class="offer-guide">📖 Antes de comprar: <a href="/blog/${slug}">${html(post.title)}</a></p>`:'';
  }catch{return '';}
}
