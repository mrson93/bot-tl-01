import {SITE,footer,head,header,html,money,notFound,offerPath,responseHtml,shorten,tituloLimpo} from '../_site.js';
import {articleBodyWithoutQuickAnswer,articleSidebarAd,articleSummary,articleTableOfContents,comparisonTable,editorialComparisonTable,editorialProductCard,renderArticleBody} from '../_blog.js';
import {coverForPost} from '../_blog_covers.js';
import {ensureMissingGuideModels} from '../_editorial_seed.js';
import {productLinks} from '../_blog_products.js';
import {SLUG_CREATINA,blocoDoTema,blocosCreatina,leiaTambem,ofertasDoTema} from '../_tema_ofertas.js';

function relatedOffer(offer) {
  const checkedAt=Number(offer.last_checked_at)>0?new Date(Number(offer.last_checked_at)*1000).toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo'}):'';
  return `<article class="article-offer related-offer"><img src="${html(offer.image_url)}" alt="${html(offer.title)}" loading="lazy"><div><span>${html(offer.source)}</span><h3><a href="${html(offerPath(offer))}">${html(tituloLimpo(offer))}</a></h3><div class="product-price-panel"><span>Preço estimado</span><strong>${html(money(offer.price))}</strong><small>${checkedAt?`Consultado em ${html(checkedAt)} · `:''}Pode mudar</small></div><a class="buy offer-cta" href="/go/${encodeURIComponent(offer.id)}" target="_blank" rel="nofollow sponsored noopener"><span>Conferir preço atual</span><b aria-hidden="true">→</b></a></div></article>`;
}

export async function onRequestGet({params,env}) {
  let post;
  try {
    post=await env.DB.prepare(`SELECT id,slug,title,excerpt,body_markdown,cover_image_url,
      category,meta_title,meta_description,published_at,updated_at FROM blog_posts
      WHERE slug=? AND status='published' AND published_at<=?`).bind(String(params.slug||''),Math.floor(Date.now()/1000)).first();
  } catch { return notFound('Matéria não encontrada'); }
  if(!post) return notFound('Matéria não encontrada');
  if(['melhor-celular-ate-1500-reais','melhor-celular-ate-2000-reais'].includes(post.slug)){
    try{await ensureMissingGuideModels(env);}catch(error){console.error('Não foi possível atualizar os modelos do guia',error);}
  }
  const result=await env.DB.prepare(`SELECT o.id,o.title,o.price,o.original_price,o.discount,o.rating,o.sales,o.image_url,o.source,o.shop,o.last_checked_at
    FROM blog_post_offers b JOIN offers o ON o.id=b.offer_id
    WHERE b.post_id=? AND o.availability!='unavailable' ORDER BY b.position LIMIT 8`).bind(post.id).all();
  const offers=result.results||[];let editorialProducts=[];
  try {const productResult=await env.DB.prepare('SELECT id,name,brand,summary,image_url,affiliate_url,price_label,price_checked_at,specs_json,position FROM blog_post_products WHERE post_id=? ORDER BY position').bind(post.id).all();editorialProducts=productResult.results||[];}catch{try{const productResult=await env.DB.prepare('SELECT id,name,brand,summary,image_url,affiliate_url,price_label,specs_json,position FROM blog_post_products WHERE post_id=? ORDER BY position').bind(post.id).all();editorialProducts=(productResult.results||[]).map(product=>({...product,price_checked_at:null}));}catch{}}
  try {const linkResult=await env.DB.prepare('SELECT product_id,id,store,label,affiliate_url,position FROM blog_product_links WHERE post_id=? ORDER BY product_id,position').bind(post.id).all();const linksByProduct=new Map();for(const link of linkResult.results||[]){const list=linksByProduct.get(link.product_id)||[];list.push(link);linksByProduct.set(link.product_id,list);}editorialProducts=editorialProducts.map(product=>({...product,links:linksByProduct.get(product.id)||[]}));}catch{}
  const canonical=`${SITE}/blog/${post.slug}`;
  const coverImage=coverForPost(post);
  const articleBody=articleBodyWithoutQuickAnswer(post.body_markdown);
  const title=shorten(post.meta_title||`${post.title} | Tá Barato`,65);
  const description=shorten(post.meta_description||post.excerpt,155);
  const structured=JSON.stringify({'@context':'https://schema.org','@graph':[
    {'@type':'Article',headline:shorten(post.title,110),description,image:coverImage?[coverImage]:undefined,
      datePublished:new Date(Number(post.published_at)*1000).toISOString(),dateModified:new Date(Number(post.updated_at)*1000).toISOString(),
      mainEntityOfPage:canonical,author:{'@type':'Organization',name:'Equipe editorial Tá Barato',url:`${SITE}/sobre`},publisher:{'@type':'Organization',name:'Tá Barato',url:SITE}},
    {'@type':'BreadcrumbList',itemListElement:[
      {'@type':'ListItem',position:1,name:'Início',item:`${SITE}/`},
      {'@type':'ListItem',position:2,name:'Blog',item:`${SITE}/blog`},
      {'@type':'ListItem',position:3,name:shorten(post.title,150),item:canonical},
    ]},
  ]}).replace(/</g,'\\u003c');
  const cover=coverImage?`<img class="article-cover" src="${html(coverImage)}" alt="${html(post.title)}">`:'';
  const blocks=Object.fromEntries(offers.map(offer=>[`{{offer:${offer.id}}}`,`<aside class="article-inline-offer" aria-label="Oferta relacionada">${relatedOffer(offer)}</aside>`]));
  blocks['{{comparison-table}}']=comparisonTable(offers);
  for(const product of editorialProducts)blocks[`{{product:${product.id}}}`]=`<aside class="article-inline-offer" aria-label="Produto relacionado">${editorialProductCard(product,post.slug,'inline-card')}</aside>`;
  blocks['{{editorial-comparison-table}}']=editorialComparisonTable(editorialProducts,post.slug);
  // Preços de agora: no lugar marcado pelo guia ou, sem a marca, no fim do texto.
  const [doTema,seguir]=await Promise.all([ofertasDoTema(env,post.slug),leiaTambem(env,post)]);
  const temaHtml=blocoDoTema(post.slug,doTema),temMarca=/^\{\{ofertas-do-tema\}\}$/m.test(articleBody);
  blocks['{{ofertas-do-tema}}']=temaHtml;
  Object.assign(blocks,blocosCreatina(post.slug===SLUG_CREATINA?doTema:[]));
  const hasInlineOffers=/\{\{offer:[^}]+\}\}/.test(articleBody);
  const offerSection=!hasInlineOffers&&offers.length?`<section class="article-products"><p class="eyebrow">PRODUTOS CITADOS</p><h2>Produtos relacionados</h2><p class="affiliate-note">Os links abaixo podem gerar comissão para o Tá Barato, sem custo adicional para você.</p><div>${offers.map(relatedOffer).join('')}</div></section>`:'';
  const hasInlineProducts=/\{\{product:[^}]+\}\}|\{\{editorial-comparison-table\}\}/.test(articleBody);
  const hasEditorialLinks=editorialProducts.some(product=>productLinks(product).length);
  const editorialIntro=hasEditorialLinks?'Compare os destaques e, quando houver link, confira preço e disponibilidade na loja. Esses links podem gerar comissão para o Tá Barato, sem custo adicional para você.':'Compare as características dos modelos para escolher o mais adequado ao seu uso. Consulte preços e disponibilidade diretamente nas lojas de sua preferência.';
  const editorialSection=!hasInlineProducts&&editorialProducts.length?`<section class="article-products"><p class="eyebrow">PRODUTOS DO GUIA</p><h2>Produtos mencionados</h2><p class="affiliate-note">${editorialIntro}</p><div>${editorialProducts.map(product=>editorialProductCard(product,post.slug)).join('')}</div></section>`:'';
  const publishedDate=new Date(Number(post.published_at)*1000),updatedDate=new Date(Number(post.updated_at)*1000);
  const updated=Number(post.updated_at)>Number(post.published_at)+3600?` · Atualizado em <time datetime="${updatedDate.toISOString()}">${updatedDate.toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo'})}</time>`:'';
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical,structured,image:coverImage,ads:true})}<script src="/adsense-units.js" defer></script></head><body>${header('blog')}<main class="article-page"><nav class="breadcrumbs" aria-label="Navegação"><a href="/">Início</a><span>›</span><a href="/blog">Blog</a><span>›</span><span>Matéria</span></nav><article><header class="article-header"><p class="eyebrow">${html(post.category||'GUIA DE COMPRA')}</p><h1>${html(post.title)}</h1><p>${html(post.excerpt)}</p><p class="article-dates">Por <a href="/sobre">Equipe editorial Tá Barato</a> · <time datetime="${publishedDate.toISOString()}">Publicado em ${publishedDate.toLocaleDateString('pt-BR',{timeZone:'America/Sao_Paulo'})}</time>${updated}</p></header>${cover}<div class="article-layout"><div class="article-main">${articleSummary(post,blocks)}${editorialSection}${articleTableOfContents(articleBody)}<div class="article-content">${renderArticleBody(articleBody,blocks)}</div>${temMarca?'':temaHtml}${offerSection}${seguir}<p class="article-disclosure">Transparência: esta matéria pode conter links de afiliado. Preços e disponibilidade podem mudar após a publicação.</p></div>${articleSidebarAd()}</div></article></main>${footer()}</body></html>`);
}
