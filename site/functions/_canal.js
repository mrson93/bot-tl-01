// Canal de origem do clique (?c=) nos atalhos /loja e /cupom. Troca só a
// marca do canal dentro do link de afiliado: a tag da Amazon e a etiqueta
// (matt_word) do Mercado Livre. O código de afiliado nunca sai do link: sem
// tag (Amazon) ou sem matt_tool (Mercado Livre), o link fica como estava.
export const CANAIS={
  telegram:{amazon:'canaltb-telegram-20',ml:'tbtelegram'},
  bsky:{amazon:'canaltb-bluesky-20',ml:'tbbluesky'},
  x:{amazon:'canaltb-x-20',ml:'tbx'},
  facebook:{amazon:'canaltb-facebook-20',ml:'tbfacebook'},
  instagram:{amazon:'canaltb-insta-20',ml:null},
  site:{amazon:'canaltb-site-20',ml:'tbsite'},
  alerta:{amazon:'canaltb-alerta-20',ml:'tbalerta'},
};

export function canal(valor){
  const c=String(valor||'').toLowerCase();
  return Object.hasOwn(CANAIS,c)?c:null;
}

export function comCanal(destination,c){
  const info=CANAIS[canal(c)];
  if(!info) return destination;
  let url;
  try{url=new URL(destination);}catch{return destination;}
  if(/(^|\.)amazon\.com\.br$/.test(url.hostname)&&info.amazon&&url.searchParams.get('tag')){
    url.searchParams.set('tag',info.amazon);
    return url.href;
  }
  if(/(^|\.)mercadolivre\.com\.br$/.test(url.hostname)&&info.ml&&url.searchParams.get('matt_tool')){
    url.searchParams.set('matt_word',info.ml);
    return url.href;
  }
  // Atalho do próprio site (/loja/...): repassa o canal.
  if(/(^|\.)canaltabarato\.com\.br$/.test(url.hostname)&&url.pathname.startsWith('/loja/')){
    url.searchParams.set('c',canal(c));
    return url.href;
  }
  return destination;
}
