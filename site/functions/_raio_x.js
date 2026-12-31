import {SITE,footer,head,header,html,money,offerCard,responseHtml} from './_site.js';
import {cachedJson} from './_cache_json.js';
import {MIN_RAIO_X} from './_indexing.js';
import {JOIN_STATS,statsProntos} from './_offer_stats.js';
import {DIAS_NORMAL} from './_preco_normal.js';
import {MARGEM} from './_veredito.js';
import {FAIXAS} from './api/raio-x.js';

// Raio-X dos descontos (/raio-x): os números que o bot mede e publica todo
// domingo (balanco_semanal.py), com a evolução das semanas. Sem nome de loja.
const DIA=86400,NO_GRAFICO=8,NA_TABELA=52;
const GRAFICO_DESDE=3;      // com menos edições a linha não diz nada
const FAIXA_MINIMA=30;      // faixa com menos ofertas que isso fica fora
const QUANTAS_OFERTAS=4,QUEDA_MAXIMA=0.5;   // mais que isso costuma ser troca de variação do anúncio
const NOME_FAIXA={20:'20% a 39%',40:'40% a 59%',60:'60% ou mais'};
const PARTES=[['caiu','Mais baratas que o normal'],['igual','No preço de sempre'],['caro','Mais caras que o normal']];

const milhar=n=>String(n).replace(/\B(?=(\d{3})+$)/g,'.');
const diaMes=dia=>`${dia.slice(8,10)}/${dia.slice(5,7)}`;
const menosDias=(dia,n)=>new Date(Date.parse(`${dia}T12:00:00Z`)-n*DIA*1000).toISOString().slice(0,10);
// Arredonda como o Python (meio vai para o par): o post e a página dão o mesmo número.
const inteiro=v=>{const base=Math.floor(v);return v-base===.5?base+base%2:Math.round(v);};
const porcento=(parte,total)=>total?inteiro(parte*100/total):0;

// As três porcentagens somam 100 (a sobra vai para a maior), como em balanco_semanal.porcentos.
export function porcentos(n) {
  const p=Object.fromEntries(PARTES.map(([k])=>[k,porcento(n[k],n.total)]));
  const maior=PARTES.map(([k])=>k).reduce((a,b)=>n[b]>n[a]?b:a);
  p[maior]+=100-p.caiu-p.igual-p.caro;
  return p;
}

// Da edição mais nova para a mais antiga.
export async function edicoes(env) {
  const {results=[]}=await env.DB.prepare('SELECT dia,numeros FROM raio_x ORDER BY dia DESC LIMIT ?').bind(NA_TABELA).all();
  return results.flatMap(r=>{try{return [{dia:r.dia,...JSON.parse(r.numeros)}];}catch{return [];}});
}
// O Google só recebe a página quando já há semanas para comparar.
export async function raioXNoIndice(env) {
  try{return (await edicoes(env)).length>=MIN_RAIO_X;}catch{return false;}
}

// Ofertas abaixo do preço normal pela mesma conta, uma por categoria.
export async function abaixoDoNormal(env,now,cache) {
  return cachedJson('raio-x:abaixo',2*3600,async()=>{
    await statsProntos(env);
    const {results=[]}=await env.DB.prepare(`SELECT o.id,o.title,o.price,o.rating,o.sales,o.shop,o.image_url,o.source,o.category,o.published_at,
        o.last_checked_at,o.last_seen_at,o.availability,o.coupon_code,o.coupon_expires_at,o.payment_label,s.normal
      FROM offers o ${JOIN_STATS}
      WHERE s.dias_normal>=${DIAS_NORMAL} AND s.normal>0 AND o.price>0 AND o.price<=s.normal*${1-MARGEM} AND o.price>=s.normal*${1-QUEDA_MAXIMA}
        AND o.availability='active' AND COALESCE(o.last_seen_at,o.published_at)>=? AND (o.source!='Shopee' OR (o.sales>=100 AND o.rating>=4.5))
      ORDER BY o.price/s.normal LIMIT 60`).bind(now-2*DIA).all();
    const vistas=new Set();
    return results.filter(o=>!vistas.has(o.category)&&vistas.add(o.category)).slice(0,QUANTAS_OFERTAS);
  },cache);
}

// Só o desconto medido: o que a loja anuncia não aparece nesta página.
const cartao=o=>offerCard({...o,discount:0,original_price:null,price_level:'baixo',
  insight_label:`${porcento(o.normal-o.price,o.normal)}% abaixo do normal (${money(o.normal).replace(/\s/g,' ')})`});

// Larguras em atributos do SVG: a política de segurança do site não aceita style="".
function barra(partes) {
  const vao=.5,vivas=partes.filter(p=>p.valor>0),soma=vivas.reduce((s,p)=>s+p.valor,0),util=100-vao*(vivas.length-1);
  let x=0;
  return `<svg class="rx-bar" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">${vivas.map(p=>{
    const l=p.valor/soma*util,r=`<rect class="rx-${p.classe}" x="${x.toFixed(2)}" y="0" width="${l.toFixed(2)}" height="10"/>`;x+=l+vao;return r;}).join('')}</svg>`;
}

function semana(n) {
  const p=porcentos(n);
  return `<section class="rx-card"><p class="rx-when">Semana de ${diaMes(menosDias(n.dia,6))} a ${diaMes(n.dia)}</p>
<p class="rx-number">${p.caiu}%</p><p class="rx-claim">estavam mesmo mais baratas que o normal</p>
<p class="rx-sub">de ${milhar(n.total)} ofertas com 20% ou mais de desconto anunciado</p>
${barra(PARTES.map(([k])=>({classe:k,valor:n[k]})))}
<ul class="rx-legend">${PARTES.map(([k,nome])=>`<li><i class="rx-${k}"></i><span>${nome}</span><b>${p[k]}%</b><small>${milhar(n[k])}</small></li>`).join('')}</ul></section>`;
}

function faixas(n) {
  const linhas=FAIXAS.map(f=>[f,...(n.faixas?.[f]||[0,0])]).filter(([,ofertas])=>ofertas>=FAIXA_MINIMA);
  if(linhas.length<2) return '';
  const [f,ofertas,caiu]=linhas.at(-1);
  return `<h2>Desconto maior quer dizer preço menor?</h2><p class="rx-sub">Quantas estavam mesmo mais baratas, pelo tamanho do desconto anunciado.</p>
<section class="rx-card"><ul class="rx-bands">${linhas.map(([k,total,baixas])=>`<li><span>${NOME_FAIXA[k]}</span>${
    barra([{classe:'caiu',valor:baixas},{classe:'track',valor:total-baixas}])}<b>${porcento(baixas,total)}%</b></li>`).join('')}</ul>
<p class="rx-foot">Das ${milhar(ofertas)} ofertas que anunciavam ${NOME_FAIXA[f]}, ${milhar(caiu)} ${caiu===1?'estava mais barata':'estavam mais baratas'} que o normal.</p></section>`;
}

function grafico(lista) {
  const pontos=lista.slice(0,NO_GRAFICO).reverse().map(n=>({dia:n.dia,valor:porcentos(n).caiu}));
  const L=420,base=150,topo=44,teto=Math.max(10,...pontos.map(p=>p.valor));
  const x=i=>30+i*(L-60)/(pontos.length-1),y=v=>base-v/teto*(base-topo);
  return `<svg class="rx-chart" viewBox="0 0 ${L} 180" role="img" aria-label="Parte das ofertas mais baratas que o normal em cada semana; os números estão na tabela">
<line class="rx-axis" x1="14" x2="${L-14}" y1="${base}" y2="${base}"/><polyline class="rx-line" points="${pontos.map((p,i)=>`${x(i).toFixed(1)},${y(p.valor).toFixed(1)}`).join(' ')}"/>
${pontos.map((p,i)=>`<circle class="rx-dot" cx="${x(i).toFixed(1)}" cy="${y(p.valor).toFixed(1)}" r="4.5"/><text class="rx-value" x="${x(i).toFixed(1)}" y="${(y(p.valor)-12).toFixed(1)}">${p.valor}%</text><text class="rx-day" x="${x(i).toFixed(1)}" y="${base+20}">${diaMes(p.dia)}</text>`).join('')}</svg>`;
}

function semanas(lista) {
  if(lista.length<2) return '';
  return `<h2>Semana a semana</h2><p class="rx-sub">Parte das ofertas que estava mesmo mais barata que o normal.</p>
<section class="rx-card">${lista.length>=GRAFICO_DESDE?grafico(lista):''}<table class="rx-table"><thead><tr><th scope="col">Domingo</th><th scope="col">Ofertas</th><th scope="col">Mais baratas</th><th scope="col">Preço de sempre</th><th scope="col">Mais caras</th></tr></thead>
<tbody>${lista.map(n=>{const p=porcentos(n);return `<tr><th scope="row">${diaMes(n.dia)}/${n.dia.slice(0,4)}</th><td>${milhar(n.total)}</td><td><b>${p.caiu}%</b></td><td>${p.igual}%</td><td>${p.caro}%</td></tr>`;}).join('')}</tbody></table></section>`;
}

const COMO=`<h2>Como fazemos a conta</h2><ol class="alerts-steps">
<li><span class="alerts-num" aria-hidden="true">1</span><div><strong>Anotamos o preço todo dia</strong><p>De produtos da Amazon, do Mercado Livre, da Shopee e do AliExpress.</p></div></li>
<li><span class="alerts-num" aria-hidden="true">2</span><div><strong>Achamos o preço normal</strong><p>É o do meio entre os dias anotados, nos últimos 90. Só entra produto com 7 dias ou mais.</p></div></li>
<li><span class="alerts-num" aria-hidden="true">3</span><div><strong>Comparamos com o preço de agora</strong><p>5% ou mais abaixo do normal conta como mais barata. 5% ou mais acima, como mais cara.</p></div></li>
</ol>
<p class="alerts-note">Os números valem só para as ofertas que acompanhamos, não para as lojas inteiras. O registro começa quando o produto entra na nossa lista: se ele já chegou em promoção, esse é o preço que conhecemos.</p>
<p class="rx-actions"><a class="alerts-cta" href="/conferir">Conferir um produto pelo link</a></p>`;

export async function paginaRaioX(env,now=Math.floor(Date.now()/1000),cache) {
  const [lista,ofertas]=await Promise.all([edicoes(env).catch(()=>null),abaixoDoNormal(env,now,cache).catch(()=>[])]);
  const atual=lista?.[0],indexable=lista?.length>=MIN_RAIO_X;
  const title='Raio-X dos descontos: quantos são de verdade? | Tá Barato';
  const description=atual?`De ${milhar(atual.total)} ofertas com 20% ou mais de desconto anunciado, ${porcentos(atual).caiu}% estavam mesmo mais baratas que o normal. Números novos todo domingo.`
    :'Todo domingo, comparamos o desconto que as ofertas anunciam com os preços que anotamos.';
  const topo=atual?semana(atual)+faixas(atual)+semanas(lista)
    :!lista?'<section class="rx-card"><p class="rx-claim">Não conseguimos carregar os números agora.</p><p class="rx-sub">Tente de novo em alguns minutos.</p></section>'
    :'<section class="rx-card"><p class="rx-claim">A primeira edição sai no domingo, depois das 18h.</p><p class="rx-sub">Enquanto isso, veja o que já está abaixo do preço normal.</p></section>';
  const bloco=ofertas.length?`<h2>Abaixo do preço normal agora</h2><p class="rx-sub">Medido pela mesma conta. O preço pode mudar na loja.</p>
<div class="offer-grid rx-offers">${ofertas.map(cartao).join('')}</div><p class="rx-actions"><a class="rx-more" href="/quedas-de-hoje">Ver as maiores quedas de hoje →</a></p>`:'';
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical:`${SITE}/raio-x`,indexable})}</head><body>${header('history')}<main class="alerts-page rx-page">
<p class="eyebrow">RAIO-X DOS DESCONTOS</p><h1>Quantos descontos são de verdade?</h1>
<p class="alerts-lead">Todo domingo, comparamos o desconto que as ofertas anunciam com os preços que anotamos.</p>
${topo}${bloco}${COMO}</main>${footer()}</body></html>`,lista?200:503,'public, max-age=300, stale-while-revalidate=900',indexable);
}
