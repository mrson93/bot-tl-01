import {SITE,html,miniatura,money,offerPath} from './_site.js';
import {diaBrasilia,lerDias} from './_caderno_precos.js';
import {resolveProductLink} from './_product_link.js';
import {gerarLinkShopee,lerShopee} from './_product_search.js';
import {descontoAnunciado} from './api/offers.js';
import {JANELA_DIAS,linhaMedido,veredito} from './_veredito.js';

// "O desconto é de verdade?": recebe o link de um produto e compara o preço de
// agora com os dias que já anotamos. Só lê o que o site tem; a única consulta
// fora é a API da Shopee (preço na hora) e o destino dos links curtos.
const PREFIXO={mercadolivre:'mercadolivre_',shopee:'shopee_',amazon:'amazon_',aliexpress:'aliexpress_'};
const CURTO={mercadolivre:'ml',shopee:'sp',aliexpress:'ae'};
const LOJA={mercadolivre:'Mercado Livre',shopee:'Shopee',amazon:'Amazon',aliexpress:'AliExpress'};
export const LEITURA_VALE_S=2*86400;   // mais velho que isso não é "o preço de agora"
const numero=v=>Number(v)>0?Number(v):0;
const queda=(preco,antigo)=>antigo>preco?(1-preco/antigo)*100:0;

// Tudo que o site anotou de um código: catálogo, caderno das listas e monitor.
async function anotado(env,loja,idProduto,now) {
  const id=PREFIXO[loja]+idProduto,desde=now-JANELA_DIAS*86400;
  const produto='(SELECT id FROM monitor_produtos WHERE loja=?1 AND id_produto=?2)';
  const [ofertas,precos,caderno,leituras,ultima]=(await env.DB.batch([
    env.DB.prepare('SELECT id,title,price,original_price,discount,image_url,availability,last_seen_at,published_at FROM offers WHERE id=?').bind(id),
    env.DB.prepare('SELECT price preco,observed_at em FROM offer_prices WHERE offer_id=? AND observed_at>=? AND price>0').bind(id,desde),
    env.DB.prepare('SELECT precos,anunciado,visto_em FROM caderno_precos WHERE id=?').bind(id),
    env.DB.prepare(`SELECT date(lido_em-10800,'unixepoch') dia,MIN(preco) preco FROM monitor_leituras
      WHERE produto_id=${produto} AND disponivel=1 AND preco>0 AND lido_em>=?3 GROUP BY dia`).bind(loja,idProduto,desde),
    env.DB.prepare(`SELECT l.preco,l.preco_antigo,l.disponivel,l.lido_em,p.nome,p.imagem FROM monitor_leituras l JOIN monitor_produtos p ON p.id=l.produto_id
      WHERE l.produto_id=${produto} ORDER BY l.lido_em DESC LIMIT 1`).bind(loja,idProduto),
  ])).map(r=>r?.results||[]);
  const oferta=ofertas[0]||null,lista=caderno[0]||null,leitura=ultima[0]||null,doCaderno=lerDias(lista?.precos);
  const dias=new Map();
  const anotar=(dia,preco)=>{if(numero(preco)) dias.set(dia,Math.min(preco,dias.get(dia)??Infinity));};
  for(const p of precos) anotar(diaBrasilia(Number(p.em)),Number(p.preco));
  for(const [dia,preco] of doCaderno) anotar(dia,preco);
  for(const l of leituras) anotar(l.dia,Number(l.preco));
  const leiturasDeHoje=[
    oferta&&{preco:numero(oferta.price),em:numero(oferta.last_seen_at)||numero(oferta.published_at),anunciado:descontoAnunciado(oferta),disponivel:oferta.availability!=='unavailable'},
    lista&&{preco:doCaderno.at(-1)?.[1],em:numero(lista.visto_em),anunciado:numero(lista.anunciado),disponivel:true},
    leitura&&{preco:numero(leitura.preco),em:numero(leitura.lido_em),anunciado:queda(Number(leitura.preco),numero(leitura.preco_antigo)),disponivel:leitura.disponivel!==0},
  ].filter(l=>l&&(l.preco>0||!l.disponivel)).sort((a,b)=>b.em-a.em);
  return {idProduto,oferta,dias:[...dias].map(([dia,preco])=>({dia,preco})),ultima:leiturasDeHoje[0]||null,
    nome:oferta?.title||leitura?.nome||null,imagem:oferta?.image_url||leitura?.imagem||null};
}

// pedido: {link, precoVisto (o que aparece para a pessoa), produto (se já reconhecido)}
export async function conferir(env,pedido,now=Math.floor(Date.now()/1000),fetcher=fetch) {
  const produto=pedido.produto||await resolveProductLink(pedido.link,fetcher);
  if(!produto||produto.erro||!PREFIXO[produto.loja]) return {erro:produto?.erro||'nao_reconhecido'};
  const {loja}=produto,visto=numero(pedido.precoVisto);
  const [base,catalogo,aoVivo]=await Promise.all([anotado(env,loja,produto.id_produto,now),
    produto.catalogo&&produto.catalogo!==produto.id_produto?anotado(env,loja,produto.catalogo,now):null,
    loja==='shopee'&&!visto?lerShopee(env,produto.id_produto,fetcher):null]);
  // Anúncio do Mercado Livre sem histórico: vale o da página do catálogo.
  const a=catalogo&&catalogo.dias.length>base.dias.length?catalogo:base;
  const u=visto?{preco:visto,em:now,anunciado:0,disponivel:true}
    :aoVivo?{preco:aoVivo.preco,em:now,disponivel:true,anunciado:Math.abs((a.ultima?.preco||0)-aoVivo.preco)<aoVivo.preco*.01?a.ultima.anunciado:0}
      :a.ultima;
  const antigo=Boolean(u)&&now-u.em>LEITURA_VALE_S;
  const v=veredito(u?.preco||a.dias.at(-1)?.preco,a.dias,{now,anunciado:u?.anunciado||0});
  const ativa=a.oferta&&a.oferta.availability!=='unavailable';
  return {loja,lojaNome:LOJA[loja],id:a.idProduto,nome:aoVivo?.nome||a.nome||produto.nome||null,imagem:a.imagem||aoVivo?.imagem||null,
    preco:u?.preco||null,em:u?.em||null,visto:Boolean(visto),antigo,semEstoque:u?.disponivel===false,v,
    pagina:a.oferta?`${SITE}${offerPath(a.oferta)}`:null,alerta:CURTO[loja]?`${CURTO[loja]}_${produto.id_produto}`:null,
    linkLoja:ativa?`${SITE}/go/${encodeURIComponent(a.oferta.id)}`:loja==='shopee'?await gerarLinkShopee(env,produto.id_produto,fetcher):null};
}

export function resultadoDa(r) {
  if(r.erro) return 'nao_reconhecido';
  if(!r.v) return 'sem_historico';
  if(r.semEstoque) return 'sem_estoque';
  if(!r.v.normal) return r.v.dias?'formando':'sem_historico';
  return r.antigo?'antigo':r.v.inflado?'inflado':r.v.nivel;
}

// Só totais por dia; nunca derruba a resposta.
export async function contarConferencia(env,origem,r,now) {
  try{
    await env.DB.prepare(`INSERT INTO conferencias(dia,origem,resultado,quantidade) VALUES(?,?,?,1)
      ON CONFLICT(dia,origem,resultado) DO UPDATE SET quantidade=quantidade+1`).bind(diaBrasilia(now),origem,resultadoDa(r)).run();
  }catch(erro){console.error(JSON.stringify({event:'conferencia',result:'failed',reason:String(erro?.message||erro).slice(0,80)}));}
}

const quando=em=>new Date(em*1000).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}).replace(', ',', às ').replace(':','h');
const reais=v=>money(v).replace(/\s/g,' ');
export const NAO_RECONHECIDO='Não reconheci esse produto. Mande o link da página do produto na Amazon, no Mercado Livre, na Shopee ou no AliExpress.';

// O que dizer, igual no bot e no site: título, detalhe e observação.
export function resposta(r) {
  const tipo=resultadoDa(r),v=r.v,podeAlerta=Boolean(r.alerta);
  const comecar=podeAlerta?'Crie um alerta e a gente começa a anotar hoje.':`${r.lojaNome==='Amazon'?'A Amazon':'Esta loja'} ainda não entra nos alertas de preço.`;
  if(tipo==='nao_reconhecido') return {tipo,emoji:'❓',titulo:'Não reconheci esse link',detalhe:NAO_RECONHECIDO,nota:''};
  if(tipo==='sem_historico') return {tipo,emoji:'🔎',titulo:'Ainda não acompanhamos este produto',detalhe:'Sem preços de dias anteriores, não dá para dizer se o desconto é de verdade.',nota:comecar};
  if(tipo==='sem_estoque') return {tipo,emoji:'📦',titulo:'Sem estoque na última leitura',detalhe:v.normal?`O preço normal dele é ${reais(v.normal)}.`:'',nota:podeAlerta?'Crie um alerta para saber quando voltar.':''};
  if(tipo==='formando') return {tipo,emoji:'⏳',titulo:'Histórico em formação',detalhe:`Anotamos ${v.dias} ${v.dias===1?'dia':'dias'} de preço. A partir de 7 já dá para dizer.`,nota:podeAlerta?'Crie um alerta para acompanhar.':''};
  if(tipo==='antigo') return {tipo,emoji:'📊',titulo:`Preço normal: ${reais(v.normal)}`,detalhe:`A última leitura foi em ${quando(r.em)}: ${reais(r.preco)}.`,nota:'Para saber se o de hoje está bom, informe também o preço que aparece na loja.'};
  const [titulo,...resto]=v.texto.split(': '),detalhe=resto.join(': ');
  return {tipo,emoji:v.emoji,titulo,detalhe:`${detalhe[0].toUpperCase()}${detalhe.slice(1)}.`,nota:''};
}

export function numerosDa(r) {
  const v=r.v;
  return v?.normal?{normal:v.normal,menor:v.menor,maior:v.maior,dias:v.dias}:null;
}
export const lidoEm=r=>r.visto?'Preço informado por você':r.em&&!r.antigo&&!r.semEstoque?`Preço lido em ${quando(r.em)}`:'';

export function respostaDaConferencia(r) {
  if(r.erro) return {text:html(NAO_RECONHECIDO)};
  const t=resposta(r),n=numerosDa(r),julgado=['baixo','medio','alto','inflado'].includes(t.tipo);
  const linhas=[`${t.emoji} <b>${html(t.titulo)}</b>${julgado?`: ${html(t.detalhe.replace(/\.$/,'').replace(/^./,c=>c.toLowerCase()))}`:''}`];
  if(!julgado&&t.detalhe) linhas.push(html(t.detalhe));
  linhas.push('',`<b>${html(String(r.nome||`Produto ${r.lojaNome}`).slice(0,160))}</b>`,`🛒 ${r.lojaNome}`);
  if(r.preco&&!r.antigo&&!r.semEstoque) linhas.push(`💰 ${r.visto?'Você está vendo':'Agora'}: ${html(money(r.preco))}`);
  if(julgado&&linhaMedido(r.v)) linhas.push(linhaMedido(r.v));
  if(n) linhas.push(`📊 Em ${n.dias} dias anotados: menor ${html(money(n.menor))} · maior ${html(money(n.maior))}`);
  if(t.nota) linhas.push('',html(t.nota)+(t.tipo==='antigo'?' Assim: <code>/conferir link 199,90</code>':''));
  if(r.loja==='amazon'&&t.tipo!=='sem_historico') linhas.push('','A Amazon ainda não entra nos alertas de preço.');
  const rodape=[lidoEm(r),r.linkLoja?'Link de afiliado':''].filter(Boolean).join('. ');
  if(rodape) linhas.push('',`<i>${html(rodape)}.</i>`);
  const [curto,...id]=String(r.alerta||'').split('_');
  const botoes=[...(r.alerta?[[{text:'🔔 Me avise quando baixar',callback_data:`b:${curto}:${id.join('_')}`}]]:[]),
    [...(r.linkLoja?[{text:'🛒 Ver na loja',url:r.linkLoja}]:[]),...(r.pagina?[{text:'📈 Ver histórico',url:r.pagina}]:[])]].filter(l=>l.length);
  return {text:linhas.join('\n'),...(botoes.length?{markup:{inline_keyboard:botoes}}:{})};
}

// Para a página /conferir: só o que ela mostra.
export function dadosDaPagina(r,bot) {
  const t=resposta(r);
  if(r.erro) return t;
  return {...t,cor:['baixo','medio','alto','inflado'].includes(t.tipo)?r.v.nivel:'',nome:r.nome?String(r.nome).slice(0,160):null,loja:r.lojaNome,
    imagem:/^https:\/\//.test(r.imagem||'')?miniatura(r.imagem):null,
    preco:r.antigo||r.semEstoque?null:r.preco,visto:r.visto,numeros:numerosDa(r),
    medido:['baixo','medio','alto','inflado'].includes(t.tipo)?linhaMedido(r.v):'',lido:lidoEm(r),
    links:{alerta:r.alerta?`https://t.me/${bot}?start=${r.alerta}`:null,loja:r.linkLoja,historico:r.pagina}};
}
