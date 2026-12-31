export const SITE='https://canaltabarato.com.br';
export const STYLESHEET='/styles.css?v=20261230-1';
const CLOUDFLARE_ANALYTICS=`<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{"token":"b38a565601354278a8c4050fbda67923"}'></script>`;
const GOOGLE_ANALYTICS='<script src="/google-analytics.js?v=20260930-1" defer></script>';
const GOOGLE_ADSENSE='<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-5239970037930660" crossorigin="anonymous"></script>';

export function html(value='') {
  return String(value).replace(/[&<>'\"]/g,char=>({
    '&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'
  }[char]));
}

export function xml(value='') {
  return String(value).replace(/[<>&'\"]/g,char=>({
    '<':'&lt;','>':'&gt;','&':'&amp;',"'":'&apos;','"':'&quot;'
  }[char]));
}

export function money(value) {
  return new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(Number(value)||0);
}

export function compact(value) {
  return new Intl.NumberFormat('pt-BR',{notation:'compact',maximumFractionDigits:1}).format(Number(value)||0);
}

export function shorten(value,limit) {
  const text=String(value||'').replace(/\s+/g,' ').trim();
  if(text.length<=limit) return text;
  const cut=text.slice(0,limit-1);
  return `${cut.slice(0,Math.max(cut.lastIndexOf(' '),limit-18)).trim()}…`;
}

// Título que chega cortado da loja (a Shopee para em 120 letras, a lista da
// Amazon perto de 122 e o nosso limite é 180): tira o pedaço de palavra do fim
// e a ligação que sobra ("… e indicador de"). Também conserta "InoxidáVel".
const CORTE={Shopee:[120,120],Amazon:[121,123]};
const SOBRA=/(?:\s+(?:de|da|do|das|dos|e|ou|a|o|com|para|por|em|no|na|sem)|[\s|,;:/(–—-]+)$/;
export function tituloLimpo(offer) {
  let texto=String(offer?.title||'').replace(/\s+/g,' ').trim()
    .replace(/([áéíóúâêôãõàç])([A-ZÁÉÍÓÚÂÊÔÃÕÀÇ])(?=[a-záéíóúâêôãõàç]|\b)/g,(_,a,b)=>a+b.toLowerCase());
  const [de,ate]=CORTE[offer?.source]||[0,0],n=texto.length;
  if(n>=179||n>=de&&n<=ate) texto=texto.slice(0,Math.max(texto.lastIndexOf(' '),60));
  while(SOBRA.test(texto)&&texto.length>20) texto=texto.replace(SOBRA,'');
  return texto;
}

// Nome do cartão: cabe em duas linhas sem partir palavra. O completo fica na
// página da oferta. Se a primeira parte (antes de " | ") já diz tudo, basta ela.
export function tituloCurto(offer,limite=58) {
  const texto=tituloLimpo(offer),parte=texto.split(/\s+[|–—]\s+/)[0].trim();
  if(texto.length<=limite) return texto;
  if(parte.length>=25&&parte.length<=limite) return parte;
  let curto=parte.length>=25?parte:texto;
  curto=curto.slice(0,limite);
  curto=curto.slice(0,Math.max(curto.lastIndexOf(' '),20));
  while(SOBRA.test(curto)&&curto.length>20) curto=curto.replace(SOBRA,'');
  return `${curto}…`;
}

export function slugify(value) {
  return String(value||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'')
    .toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,80)||'oferta';
}

const CATEGORIES=['eletronicos','automotivo','infantil','ferramentas','esportes','cozinha','casa','moda','beleza','livros','pet','mercado','outros'];
// Nomes que o bot usa e que viram uma categoria do site.
const CATEGORY_ALIASES={esporte:'esportes',hidratacao:'cozinha'};

// O bot já classifica pelo título com regras mais completas; o site só adivinha
// quando recebe um nome da loja (ex.: "Home & Garden" do AliExpress) ou nada.
export function normalizeCategory(value='',title='') {
  const direct=slugify(value);
  const known=CATEGORY_ALIASES[direct]||direct;
  if(CATEGORIES.includes(known)&&known!=='outros') return known;
  const key=slugify(`${value} ${title}`);
  if(/infantil|bebe|crianca|brinquedo|toys|kids|baby/.test(key)) return 'infantil';
  if(/\blivr(os?|inhos?|etos?|aria)\b/.test(key)) return 'livros'; if(/\bpet\b/.test(key)) return 'pet';
  if(/cozinha|kitchen/.test(key)) return 'cozinha'; if(/ferrament|industrial|\btools?\b|improvement/.test(key)) return 'ferramentas';
  if(/automot|carro|automobile|motorcycle/.test(key)) return 'automotivo'; if(/esport|fitness|academia|creatina|whey|suplement|sports/.test(key)) return 'esportes';
  if(/sapato|moda|roupa|vestuario|clothing|apparel|shoes|jewelry|watches/.test(key)) return 'moda'; if(/eletron|tecnolog|informat|electronic|phones|computer/.test(key)) return 'eletronicos';
  if(/beleza|saude|cosmetic|beauty|health/.test(key)) return 'beleza'; if(/casa|decor|moveis|home|garden|furniture/.test(key)) return 'casa';
  if(/alimento|bebida|mercado|food|grocery/.test(key)) return 'mercado';
  return categoriaPeloNome(title)||'outros';
}

// Segunda chance pelo nome do produto (título inteiro, sem acento), na ordem:
// a primeira regra que bater decide. Tirou ~metade dos "Outros" (05/12/2026).
const PELO_NOME=[
  ['infantil',/\b(cadeira para auto|cadeirinha|bebe conforto|carrinho de bebe|fralda|mamadeira|chupeta)\b/],
  ['esportes',/\b(beach tennis|raquete de|bicicleta|bike|esteira|halter|anilha|corda de pular|yoga|natacao|futebol|bola de)\b/],
  ['livros',/\b(livro|devocional|romance|edicao de luxo|box de livros|biblia)\b/],
  ['mercado',/\b(whisky|whiskey|bourbon|vinho|cerveja|vodka|gin|cafe|coffee|cha |chocolate|biscoito|leite|azeite|arroz|feijao|suplecoffee|supercoffee)\b/],
  ['beleza',/\b(shampoo|condicionador|leave-in|mascara capilar|mascara acidificante|oleo capilar|perfume|eau de|biotina|vitamina|colageno|cabelo|cabelos|pele|maquiagem|batom|protetor solar|hidratante|kerastase|wella|loreal|dove|aparador|barbeador|cortar cabelo|massageador|escova de dentes|desodorante)\b/],
  ['cozinha',/\b(tigela|tigelas|bowl|bowls|panela|panelas|frigideira|cafeteira|air ?fryer|fritadeira|liquidificador|batedeira|garrafa termica|termica|utensilio|utensilios|talher|talheres|copo|copos|taca|tacas|prato|pratos|pote|potes|marmita|forno|micro-ondas|microondas|fogao|cooktop)\b/],
  ['eletronicos',/\b(celular|smartphone|galaxy|iphone|notebook|starlink|roteador|fone|headset|smart ?tv|televisao|monitor|tablet|smartwatch|carregador|power ?bank|ssd|impressora|filamento|camera|console|ps5|playstation|xbox|nintendo|caixa de som|alexa|echo dot|kindle|teclado|mouse|pendrive|cartao de memoria)\b/],
  ['moda',/\b(meia|meias|cueca|cuecas|calcinha|sutia|camiseta|camisa|tenis|sapato|sandalia|chinelo|mochila|bolsa|carteira|calca|bermuda|vestido|jaqueta|moletom|relogio|oculos)\b/],
  ['ferramentas',/\b(furadeira|parafusadeira|nivel a laser|chave de|alicate|serra|esmerilhadeira|trena|lanterna|multimetro|compressor|lavadora de alta pressao)\b/],
  ['pet',/\b(cachorro|cachorros|gato|gatos|racao|areia sanitaria|coleira|petisco|caes)\b/],
  ['automotivo',/\b(automotivo|veicular|pneu|oleo de motor|som automotivo|capacete|moto|motos)\b/],
  ['casa',/\b(ventilador|espelho|luz|luzes|led|lampada|papel higienico|detergente|lava loucas|lava roupas|maquina de lavar|amaciante|enfeite|enfeites|natal|natalino|natalinos|mata mosquito|cortina|travesseiro|lencol|toalha|tapete|organizador|aspirador|ar condicionado|climatizador|colchao|edredom|cobertor)\b/],
];

export function categoriaPeloNome(titulo='') {
  const texto=` ${String(titulo).normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().replace(/[^a-z0-9-]+/g,' ')} `;
  for(const [categoria,regra] of PELO_NOME) if(regra.test(texto)) return categoria;
  return null;
}

export function label(value='') {
  const known={eletronicos:'Eletrônicos',automotivo:'Automotivo',infantil:'Infantil',ferramentas:'Ferramentas',esportes:'Esportes',cozinha:'Cozinha',casa:'Casa',moda:'Moda',beleza:'Beleza e saúde',livros:'Livros',pet:'Pet',mercado:'Mercado',outros:'Outros'};
  const key=slugify(value);
  if(known[key]) return known[key];
  return String(value).replace(/[_-]+/g,' ').replace(/(^|\s)(\p{L})/gu,
    (_,space,letter)=>space+letter.toLocaleUpperCase('pt-BR'));
}

export function offerPath(offer) {
  return `/oferta/${slugify(offer.title)}--${encodeURIComponent(offer.id)}`;
}

export function offerIdFromPath(value='') {
  const raw=String(value);
  const separator=raw.lastIndexOf('--');
  const id=separator>=0?raw.slice(separator+2):raw;
  try{return decodeURIComponent(id);}catch{return id;}
}

export function ageLabel(timestamp,now=Math.floor(Date.now()/1000)) {
  const seconds=Math.max(0,now-Number(timestamp||now));
  if(seconds<3600) return `há ${Math.max(1,Math.floor(seconds/60))} min`;
  if(seconds<86400) return `há ${Math.floor(seconds/3600)} h`;
  const days=Math.floor(seconds/86400);
  return `há ${days} ${days===1?'dia':'dias'}`;
}

// "Preço conferido": última leitura do preço que deu certo (last_seen_at; a
// tentativa que falha só mexe em last_checked_at). Até 24 h normal, até 72 h
// neutro, depois disso aviso de que pode ter mudado.
export const CONFERIDO_FRESCO=24*3600;
export const CONFERIDO_VELHO=72*3600;
// Preço antigo: sem leitura há mais de 30 dias (26/12/2026: 1.006 de 3.480
// ofertas). A oferta sai das listas, da busca e do bot, mas não é apagada: a
// página dela segue aberta para quem vem de um post, com aviso e sem desconto,
// e ela volta às listas sozinha quando o preço é lido de novo.
export const PRECO_ANTIGO=30*86400;
export function precoAntigo(offer,now=Math.floor(Date.now()/1000)) {
  const visto=Number(offer?.last_seen_at||offer?.published_at||0);
  return visto>0&&visto<now-PRECO_ANTIGO;
}
export const sqlPrecoVivo=(alias='',now='unixepoch()')=>`COALESCE(${alias}last_seen_at,${alias}published_at)>=${now}-${PRECO_ANTIGO}`;
export function priceCheck(offer,now=Math.floor(Date.now()/1000)) {
  const seen=Number(offer?.last_seen_at||offer?.published_at||0);
  if(!seen) return {level:'stale',text:'Preço ainda não conferido'};
  const age=Math.max(0,now-seen);
  const level=age<CONFERIDO_FRESCO?'fresh':age<CONFERIDO_VELHO?'ok':'stale';
  return {level,text:level==='stale'?`⚠ Conferido ${ageLabel(seen,now)} · pode ter mudado`:`✓ Preço conferido ${ageLabel(seen,now)}`};
}
export function priceCheckHtml(offer,tag='p',now) {
  const {level,text}=priceCheck(offer,now);
  return `<${tag} class="price-check check-${level}" title="Última vez que lemos o preço na loja">${html(text)}</${tag}>`;
}

export function couponActive(offer,now=Math.floor(Date.now()/1000)) {
  return Boolean(offer.coupon_code)&&(!offer.coupon_expires_at||Number(offer.coupon_expires_at)>now);
}

export function responseHtml(body,status=200,cache='public, max-age=300, stale-while-revalidate=1800',indexable=true) {
  return new Response(body,{status,headers:{
    'Content-Type':'text/html; charset=utf-8',
    'Cache-Control':status===200?cache:'no-store',
    'Content-Security-Policy':"default-src 'self'; script-src 'self' https: https://static.cloudflareinsights.com https://www.googletagmanager.com; style-src 'self'; img-src 'self' https: data:; connect-src 'self' https: https://cloudflareinsights.com https://*.google-analytics.com; frame-src https:; frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'none'",
    'Referrer-Policy':'strict-origin-when-cross-origin',
    'Strict-Transport-Security':'max-age=31536000',
    'Permissions-Policy':'camera=(), microphone=(), geolocation=()',
    'X-Content-Type-Options':'nosniff',
    'X-Robots-Tag':status!==200?'noindex, nofollow':indexable?'index, follow, max-image-preview:large':'noindex, follow'
  }});
}

export function responseHead(response) {
  return new Response(null,{status:response.status,headers:response.headers});
}

export function head({title,description,canonical,structured='',image='',ads=false,indexable=true}) {
  return `<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <title>${html(title)}</title><meta name="description" content="${html(description)}">
  <meta name="robots" content="${indexable?'index,follow,max-image-preview:large,max-snippet:-1':'noindex,follow'}">
  <meta name="google-adsense-account" content="ca-pub-5239970037930660">
  <link rel="canonical" href="${html(canonical)}"><meta name="theme-color" content="#ffcb05"><link rel="icon" href="/icone-ta-barato.png">
  <meta property="og:type" content="website"><meta property="og:locale" content="pt_BR"><meta property="og:site_name" content="Tá Barato">
  <meta property="og:title" content="${html(title)}"><meta property="og:description" content="${html(description)}"><meta property="og:url" content="${html(canonical)}">${image?`<meta property="og:image" content="${html(image)}">`:''}
  <meta name="twitter:card" content="${image?'summary_large_image':'summary'}"><meta name="twitter:title" content="${html(title)}"><meta name="twitter:description" content="${html(description)}">${image?`<meta name="twitter:image" content="${html(image)}">`:''}
  <link rel="stylesheet" href="${STYLESHEET}"><script src="/nav.js?v=20261123-1" defer></script><script src="/analytics.js?v=20261020-1" defer></script>${GOOGLE_ANALYTICS}${ads?GOOGLE_ADSENSE:''}${structured?`<script type="application/ld+json">${structured}</script>`:''}${CLOUDFLARE_ANALYTICS}`;
}

export function productStructuredData(offer,canonical) {
  const productName=shorten(offer.title,150);
  const rawId=String(offer.id||'');
  const sku=rawId.replace(/^(amazon_|mercadolivre_|shopee_|aliexpress_)/,'').slice(0,100);
  const product={
    '@type':'Product',name:productName,image:[String(offer.image_url)],
    description:shorten(`${productName} por ${money(offer.price)}. Confira preço e condições.`,500),
    url:canonical,sku,category:label(offer.category||'outros'),
  };
  if(offer.source==='Amazon'&&offer.shop&&String(offer.shop).toLowerCase()!=='amazon') {
    product.brand={'@type':'Brand',name:shorten(offer.shop,70)};
  }
  product.offers={
    // O Tá Barato compara e encaminha para o varejista; não é o vendedor.
    // AggregateOffer é a marcação indicada pelo Google para agregadores e
    // evita declarar, incorretamente, frete, devolução ou checkout próprios.
    '@type':'AggregateOffer',priceCurrency:'BRL',
    lowPrice:Number(offer.price),highPrice:Number(offer.price),offerCount:1,
  };
  return {'@context':'https://schema.org','@graph':[product,{
    '@type':'BreadcrumbList',itemListElement:[
      {'@type':'ListItem',position:1,name:'Ofertas',item:`${SITE}/`},
      {'@type':'ListItem',position:2,name:label(offer.category||'outros'),item:`${SITE}/categorias/${slugify(offer.category||'outros')}`},
      {'@type':'ListItem',position:3,name:productName,item:canonical},
    ],
  }]};
}

// Menu com os três pilares + cupons; Alertas é o botão de destaque. Guias
// (blog) e histórico ficam em Preços. A busca leva à vitrine da página inicial
// (o site não usa formulários: form-action 'none').
// Faixa de categorias logo abaixo do topo (ordem: tamanho da categoria). "Outros"
// e "Livros" ficam de fora: um não diz nada, o outro tem poucas ofertas.
export const CATEGORIAS_FAIXA=[['eletronicos','📱','Eletrônicos'],['casa','🏠','Casa'],['cozinha','🍳','Cozinha'],['beleza','💄','Beleza'],
  ['esportes','⚽','Esportes'],['moda','👕','Moda'],['infantil','🧸','Infantil'],['ferramentas','🔧','Ferramentas'],['pet','🐾','Pet'],
  ['automotivo','🚗','Automotivo'],['mercado','🛒','Mercado']];
export function faixaCategorias(ativa='') {
  return `<nav class="cat-strip" aria-label="Categorias"><div class="cat-strip-inner">${CATEGORIAS_FAIXA.map(([slug,icone,nome])=>
    `<a href="/categorias/${slug}"${slug===ativa?' aria-current="page"':''}><span aria-hidden="true">${icone}</span>${nome}</a>`).join('')}</div></nav>`;
}

// Black Friday: o item do menu só aparece na temporada (dias de Brasília).
export const BLACK_FRIDAY={inicio:'2026-11-20',dia:'2026-11-27',fim:'2026-12-01',menuAte:'2026-12-02'};
export function emTemporada(now=Math.floor(Date.now()/1000)) {
  const hoje=new Date((now-3*3600)*1000).toISOString().slice(0,10);
  return hoje>=BLACK_FRIDAY.inicio&&hoje<=BLACK_FRIDAY.menuAte;
}
export const MENU_PRINCIPAL=[['/','Ofertas','offers'],['/precos','Preços','prices'],['/cupons','Cupons','coupons'],['/alertas','🔔 Alertas','alerts']];
const ABA_DE={history:'prices',blog:'prices'};
// Faixa fina no topo de todas as páginas: convite para o canal do Telegram.
export function telegramBanner() {
  return `<a class="tg-banner" href="https://t.me/CanalTaBarato" target="_blank" rel="noopener noreferrer">📢 Receba as ofertas no Telegram · <strong>Entrar no canal</strong> · 🎟 cupons em tempo real</a>`;
}

export function header(active='offers',categoria='') {
  const aba=ABA_DE[active]||active;
  return `<header class="topbar topbar-home topbar-site"><a class="brand" href="/" aria-label="Tá Barato — início"><img class="brand-logo" src="/logo-ta-barato.png" width="100" height="40" alt="Tá Barato"></a><a class="top-search top-search-link" href="/#busca"><span aria-hidden="true">⌕</span>Buscar ofertas…</a><nav class="main-nav" aria-label="Principal">${MENU_PRINCIPAL.map(([href,nome,chave])=>`${chave==='alerts'&&emTemporada()?`<a class="nav-bf" href="/black-friday"${aba==='black'?' aria-current="page"':''}>🖤 Black Friday</a>`:''}<a href="${href}"${chave==='alerts'?' class="nav-cta"':''}${chave==='coupons'?' data-coupons':''}${aba===chave?' aria-current="page"':''}>${nome}</a>`).join('')}</nav></header>${telegramBanner()}${faixaCategorias(categoria)}`;
}

export function footer() {
  return `<footer><div class="brand footer-brand"><img class="brand-logo" src="/logo-ta-barato.png" width="100" height="40" alt="Tá Barato"></div><p>Os preços podem mudar sem aviso. Os links podem gerar comissão para o canal, sem custo adicional para você.</p><nav class="footer-links"><a href="/comecar">Comece aqui</a><a href="/servicos">Como funciona</a><a href="/blog">Guias</a><a href="/stories">Ofertas dos Stories</a><a href="/achados">Achados do Instagram</a><a href="/conferir">Conferir desconto</a><a href="/raio-x">Raio-X dos descontos</a><a href="/quedas-de-hoje">Quedas de hoje</a><a href="/quedas-de-preco">Quedas de preço</a><a href="/menores-precos">Menores preços</a><a href="/mais-acessadas">Mais acessadas</a><a href="/mais-vendidos">Mais vendidos</a><a href="/sobre">Sobre</a><a href="/politica-editorial">Política editorial</a><a href="/como-escolhemos">Como escolhemos</a><a href="/faq">Dúvidas</a><a href="/privacidade">Privacidade</a><a href="/termos">Termos</a><a href="/exclusao-de-dados">Exclusão de dados</a><a href="/contato">Contato</a></nav><small>© ${new Date().getFullYear()} Tá Barato</small></footer>`;
}

export function infoPage({slug,title,eyebrow,description,content,structured=''}) {
  const canonical=`${SITE}/${slug}`;
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title:`${title} | Tá Barato`,description,canonical,structured})}</head><body>${header()}<main class="info-page"><p class="eyebrow">${html(eyebrow)}</p><h1>${html(title)}</h1><div class="info-content">${content}</div></main>${footer()}</body></html>`,200,'public, max-age=3600, stale-while-revalidate=86400');
}

// Selo de preço (igual ao da vitrine da página inicial), quando a oferta tem histórico.
const NIVEL_PRECO={baixo:'🟢 Preço baixo',medio:'🟡 Preço normal',alto:'🔴 Preço alto',inflado:'🟠 Desconto inflado'};
// Foto do cartão: a Shopee serve a original (~1 MB, 1024 px); "_tn" é a de
// 320 px (~40 KB). As fotos do Mercado Livre já vêm pequenas.
export function miniatura(url) {
  const texto=String(url||'');
  return /^https:\/\/cf\.shopee\.com\.br\/file\/[A-Za-z0-9-]+$/.test(texto)?`${texto}_tn`:texto;
}

export function offerCard(offer) {
  // Desconto inflado: sem "−45%" nem preço riscado da loja.
  const inflado=offer.price_level==='inflado';
  const antigo=precoAntigo(offer);
  const discount=inflado||antigo?0:Number(offer.discount)||0;
  const rating=offer.rating?`⭐ ${Number(offer.rating).toFixed(1)}`:'';
  const sales=offer.sales?`${rating?' · ':''}${compact(offer.sales)} vendidos`:'';
  const store=offer.shop?`<a class="store-link" href="/lojas/${slugify(offer.shop)}">${html(offer.shop)}</a>`:html(offer.source);
  const flags=[offer.payment_label,couponActive(offer)?`Cupom ${offer.coupon_code}`:''].filter(Boolean);
  const status=offer.availability==='unverified'?'<span class="check-pending">Revisando disponibilidade</span>':'';
  const insight=offer.insight_label?`<p class="analysis-chip">${html(offer.insight_label)}</p>`:'';
  return `<article class="offer-card"><div class="offer-media">${discount?`<span class="discount">−${Math.round(discount)}%</span>`:''}${NIVEL_PRECO[offer.price_level]?`<span class="price-level level-${offer.price_level}" title="Comparado com o preço normal dos últimos 90 dias">${NIVEL_PRECO[offer.price_level]}</span>`:''}<a class="offer-detail-link" href="${offerPath(offer)}"><img src="${html(miniatura(offer.image_url))}" alt="${html(offer.title)}" loading="lazy"></a></div><div class="offer-body"><div class="card-kicker"><span class="source">${html(offer.source)}</span></div>${status}${insight}<h3><a class="title-link" href="${offerPath(offer)}" title="${html(offer.title)}">${html(tituloCurto(offer))}</a></h3>${flags.length?`<div class="offer-flags">${flags.map(flag=>`<span>${html(flag)}</span>`).join('')}</div>`:''}<div class="card-price"><span class="price">${html(money(offer.price))}</span>${offer.original_price&&!inflado&&!antigo?`<span class="was">${html(money(offer.original_price))}</span>`:''}</div>${priceCheckHtml(offer)}<p class="meta">${rating}${sales}</p><p class="card-store">${store}</p><a class="buy" href="/go/${encodeURIComponent(offer.id)}" target="_blank" rel="nofollow sponsored noopener">Ver oferta ↗</a></div></article>`;
}

export function notFound(title='Página não encontrada') {
  return responseHtml(`<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>${html(title)} | Tá Barato</title><link rel="stylesheet" href="${STYLESHEET}"></head><body>${header()}<main class="not-found"><p class="eyebrow">TÁ BARATO</p><h1>${html(title)}</h1><p>Este conteúdo pode ter saído do catálogo ou o endereço está incorreto.</p><a class="buy" href="/">Ver ofertas recentes</a></main>${footer()}</body></html>`,404);
}
