import {html,money,shorten,slugify} from './_site.js';
import {safeUrl} from './_lib.js';
import {extractProductSpecs,SPEC_LABELS} from './_product_specs.js';
import {productLinks,productSpecs as editorialSpecs} from './_blog_products.js';
import {imageForProduct} from './_blog_product_images.js';
import {coverForPost} from './_blog_covers.js';
export {extractProductSpecs} from './_product_specs.js';

export function comparisonTable(offers=[]) {
  if(!offers.length)return '';
  const enriched=offers.map(offer=>({...offer,specs:extractProductSpecs(offer.title)}));
  const keys=Object.keys(SPEC_LABELS).filter(key=>enriched.some(offer=>offer.specs[key])).slice(0,4);
  const specHeaders=keys.length?keys.map(key=>`<th>${SPEC_LABELS[key]}</th>`).join(''):'<th>Especificações informadas</th>';
  const rows=enriched.map(offer=>{
    const specs=keys.length?keys.map(key=>`<td data-label="${html(SPEC_LABELS[key])}">${html(offer.specs[key]||'Não informado')}</td>`).join(''):'<td data-label="Especificações">Não informado no título</td>';
    return `<tr><th scope="row"><a href="/go/${encodeURIComponent(offer.id)}" target="_blank" rel="nofollow sponsored noopener">${html(offer.title)}<small>Ver produto ↗</small></a></th>${specs}<td data-label="Preço de referência"><strong>${html(money(offer.price))}</strong><small>Pode mudar</small></td></tr>`;
  }).join('');
  return `<p class="article-table-note">A comparação técnica usa as informações disponíveis no catálogo. Confirme a ficha completa com a loja ou o fabricante.</p><div class="article-table-wrap" tabindex="0" aria-label="Tabela comparativa com rolagem horizontal em telas médias"><table class="article-comparison"><thead><tr><th>Produto</th>${specHeaders}<th>Preço de referência</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}

export function editorialProductCard(product,postSlug='',placement='model-card') {
  const imageUrl=imageForProduct(product);
  const image=imageUrl?`<img src="${html(imageUrl)}" alt="${html(product.name)}" loading="lazy" decoding="async">`:'<span class="article-product-placeholder" aria-hidden="true">✦</span>';
  const brand=product.brand?`<span>${html(product.brand)}</span>`:'';
  const summary=product.summary?`<p>${html(product.summary)}</p>`:'';
  const specs=Object.entries(editorialSpecs(product.specs_json||product.specs)).slice(0,4);
  const specList=specs.length?`<dl class="product-spec-list">${specs.map(([key,value])=>`<div><dt>${html(key)}</dt><dd>${html(value)}</dd></div>`).join('')}</dl>`:'';
  const checkedAt=formatPriceDate(product.price_checked_at);
  const precoLabel=precoDoGuia(product),price=precoLabel?`<div class="product-price-panel"><span>Preço estimado</span><strong>${html(precoLabel)}</strong><small>${checkedAt?`Consultado em ${html(checkedAt)} · `:''}Pode mudar</small></div>`:'';
  const links=productLinks(product);
  const actions=links.length?`<div class="product-store-links" aria-label="Lojas para ${html(product.name)}">${links.map(link=>`<a class="buy store-${html(link.store||'outro')}" data-editorial-store="${html(link.store||'outro')}" href="${html(link.affiliate_url)}" target="_blank" rel="nofollow sponsored noopener"><span>${html(storeAction(link))}</span><b aria-hidden="true">→</b></a>`).join('')}</div>`:'';
  return `<article class="article-offer editorial-product" data-editorial-post="${html(postSlug)}" data-editorial-product="${html(product.id)}" data-editorial-placement="${html(placement)}">${image}<div>${brand}<h3>${html(product.name)}</h3>${summary}${specList}${price}${actions}</div></article>`;
}

// Preço de guia consultado há mais de 30 dias não é mais referência: some.
const PRECO_GUIA_VALE_S=30*86400;
function precoDoGuia(product) {
  const lido=Number(product.price_checked_at);
  return lido>0&&Date.now()/1000-lido>PRECO_GUIA_VALE_S?'':product.price_label||'';
}

export function formatPriceDate(value) {
  const timestamp=Number(value);
  if(!Number.isFinite(timestamp)||timestamp<=0)return '';
  return new Date(timestamp*1000).toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo'});
}

function storeAction(link={}) {
  if(link.store==='amazon')return 'Conferir na Amazon';
  if(link.store==='mercado-livre')return 'Conferir no Mercado Livre';
  const label=String(link.label||'loja').trim();
  return /^(ver|conferir|comprar)\b/i.test(label)?label:`Conferir em ${label}`;
}

export function editorialComparisonTable(products=[],postSlug='') {
  if(!products.length)return '';
  const enriched=products.map(product=>({...product,specs:editorialSpecs(product.specs_json||product.specs)}));
  const keys=[...new Set(enriched.flatMap(product=>Object.keys(product.specs)))].slice(0,5),hasPrice=enriched.some(precoDoGuia),hasLinks=enriched.some(product=>productLinks(product).length);
  const headers=keys.map(key=>`<th>${html(key)}</th>`).join('');
  const rows=enriched.map(product=>{const links=productLinks(product),precoLabel=precoDoGuia(product),checkedAt=precoLabel?formatPriceDate(product.price_checked_at):'';return `<tr data-editorial-post="${html(postSlug)}" data-editorial-product="${html(product.id)}" data-editorial-placement="comparison-table"><th scope="row">${html(product.name)}</th>${keys.map(key=>`<td data-label="${html(key)}">${html(product.specs[key]||'Não informado')}</td>`).join('')}${hasPrice?`<td data-label="Preço estimado"><strong>${html(precoLabel||'—')}</strong>${checkedAt?`<small>Consulta: ${html(checkedAt)}</small>`:''}</td>`:''}${hasLinks?`<td data-label="Onde comprar"><div class="comparison-store-links">${links.map(link=>`<a data-editorial-store="${html(link.store||'outro')}" href="${html(link.affiliate_url)}" target="_blank" rel="nofollow sponsored noopener">${html(storeAction(link))} →</a>`).join('')||'<small>Sem link de compra disponível</small>'}</div></td>`:''}</tr>`;}).join('');
  return `<p class="article-table-note">Comparação baseada nas fichas técnicas cadastradas para esta matéria. Preços são estimativas da data indicada e podem mudar; confirme o valor atual na loja.</p><div class="article-table-wrap" tabindex="0" aria-label="Tabela comparativa de produtos"><table class="article-comparison editorial-comparison"><thead><tr><th>Produto</th>${headers}${hasPrice?'<th>Preço estimado</th>':''}${hasLinks?'<th>Onde comprar</th>':''}</tr></thead><tbody>${rows}</tbody></table></div>`;
}

export function articleSidebarAd() {
  return `<aside class="article-ad-sidebar" aria-label="Publicidade"><span>Publicidade</span><ins class="adsbygoogle" data-ad-client="ca-pub-5239970037930660" data-ad-slot="3688125182" data-ad-format="auto" data-full-width-responsive="true"></ins></aside>`;
}

export function articleSummary(post={},blocks={}) {
  const summary=String(post.excerpt||'').trim();
  if(!summary)return '';
  const answer=String(post.body_markdown||'').match(/(?:^|\n)## Resposta rápida\s*\n([\s\S]*?)(?=\n##\s|\s*$)/i)?.[1]?.trim();
  const recommendation=answer?`<div class="article-summary-answer">${renderArticleBody(answer,blocks)}</div>`:'';
  return `<section class="article-summary" aria-labelledby="article-summary-title"><p class="eyebrow">EM POUCAS PALAVRAS</p><h2 id="article-summary-title">Resumo da matéria</h2><p>${html(summary)}</p>${recommendation}</section>`;
}

export function articleBodyWithoutQuickAnswer(markdown='') {
  return String(markdown).replace(/(?:^|\n)## Resposta rápida\s*\n[\s\S]*?(?=\n##\s|\s*$)/i,'\n').trim();
}

function inline(value='') {
  const links=[];
  const text=String(value).replace(/\[([^\]\n]+)\]\((https:\/\/[^\s)]+)\)/g,(match,label,url)=>{
    const safe=safeUrl(url);if(!safe)return match;
    const token=`BLOGMARK${links.length}TOKEN`;
    links.push(`<a href="${html(safe)}" rel="noopener noreferrer">${html(label)}</a>`);return token;
  });
  return html(text)
    .replace(/\*\*([^*\n]+)\*\*/g,'<strong>$1</strong>')
    .replace(/_([^_\n]+)_/g,'<em>$1</em>')
    .replace(/BLOGMARK(\d+)TOKEN/g,(_,index)=>links[Number(index)]||'');
}

function headingId(value,seen) {
  const base=slugify(String(value).replace(/[*_]/g,''))||'secao',count=(seen.get(base)||0)+1;
  seen.set(base,count);return count===1?base:`${base}-${count}`;
}

export function articleTableOfContents(markdown='') {
  const seen=new Map(),items=[];
  for(const raw of String(markdown).replace(/\r/g,'').split('\n').slice(0,1200)){
    const match=raw.trim().match(/^(#{2,3})\s+(.+)$/);if(!match)continue;
    items.push({level:match[1].length,title:match[2].replace(/[*_]/g,''),id:headingId(match[2],seen)});
  }
  if(items.filter(item=>item.level===2).length<2)return '';
  return `<nav class="article-toc" aria-label="Sumário da matéria"><strong>Nesta matéria</strong><ol>${items.map(item=>`<li class="level-${item.level}"><a href="#${html(item.id)}">${html(item.title)}</a></li>`).join('')}</ol></nav>`;
}

export function renderArticleBody(markdown='',blocks={}) {
  const lines=String(markdown).replace(/\r/g,'').split('\n').slice(0,1200);
  const output=[],seenHeadings=new Map();let paragraph=[],list=[];
  const flushParagraph=()=>{if(paragraph.length){output.push(`<p>${inline(paragraph.join(' '))}</p>`);paragraph=[];}};
  const flushList=()=>{if(list.length){output.push(`<ul>${list.map(item=>`<li>${inline(item)}</li>`).join('')}</ul>`);list=[];}};
  for(const raw of lines){
    const line=raw.trim();
    if(!line){flushParagraph();flushList();continue;}
    if(Object.hasOwn(blocks,line)){
      flushParagraph();flushList();output.push(blocks[line]);continue;
    }
    const heading=line.match(/^(#{2,3})\s+(.+)$/);
    if(heading){flushParagraph();flushList();const level=heading[1].length,id=headingId(heading[2],seenHeadings);output.push(`<h${level} id="${html(id)}">${inline(heading[2])}</h${level}>`);continue;}
    const item=line.match(/^[-*]\s+(.+)$/);
    if(item){flushParagraph();list.push(item[1]);continue;}
    flushList();paragraph.push(line);
  }
  flushParagraph();flushList();
  return output.join('');
}

export function blogCard(post) {
  const cover=coverForPost(post);
  const image=cover?`<img src="${html(cover)}" alt="" loading="lazy">`:'<span aria-hidden="true">✦</span>';
  const date=post.published_at?new Date(Number(post.published_at)*1000).toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo'}):'';
  return `<article class="blog-card"><a class="blog-card-media" href="/blog/${html(post.slug)}">${image}</a><div><p class="eyebrow">${html(post.category||'GUIA DE COMPRA')}</p><h2><a href="/blog/${html(post.slug)}">${html(post.title)}</a></h2><p>${html(shorten(post.excerpt,190))}</p><small>${html(date)}</small><a class="blog-read" href="/blog/${html(post.slug)}">Ler matéria →</a></div></article>`;
}
