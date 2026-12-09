// Landing page /entrar: conta a visita e o clique no botão (por versão) e, só
// depois de "Aceitar", carrega o Pixel da Meta (PageView e Lead no clique).
(()=>{
  const corpo=document.body,versao=corpo.dataset.versao||'a',pixel=corpo.dataset.pixel||'';
  const contar=(tipo)=>{try{fetch('/api/lp-metric',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({versao,tipo}),keepalive:true}).catch(()=>{});}catch{}};
  try{const chave=`tb:lp:${versao}`;if(!sessionStorage.getItem(chave)){sessionStorage.setItem(chave,'1');contar('visita');}}catch{contar('visita');}

  const escolha=()=>{try{return localStorage.getItem('tb:pixel')||'';}catch{return '';}};
  const guardar=(valor)=>{try{localStorage.setItem('tb:pixel',valor);}catch{}};
  let pixelAtivo=false;
  const carregarPixel=()=>{
    if(!pixel||pixelAtivo) return;
    pixelAtivo=true;
    const f=window.fbq=function(){f.callMethod?f.callMethod.apply(f,arguments):f.queue.push(arguments);};
    if(!window._fbq) window._fbq=f;
    f.push=f;f.loaded=true;f.version='2.0';f.queue=[];
    const s=document.createElement('script');s.async=true;s.src='https://connect.facebook.net/en_US/fbevents.js';
    document.head.appendChild(s);
    window.fbq('init',pixel);window.fbq('track','PageView');
  };

  const aviso=document.querySelector('[data-lp-consent]');
  if(pixel&&aviso){
    if(escolha()==='sim') carregarPixel();
    else if(!escolha()) aviso.hidden=false;
    aviso.querySelector('[data-lp-aceitar]')?.addEventListener('click',()=>{guardar('sim');aviso.hidden=true;carregarPixel();});
    aviso.querySelector('[data-lp-recusar]')?.addEventListener('click',()=>{guardar('nao');aviso.hidden=true;});
  }

  for(const botao of document.querySelectorAll('[data-lp-cta]')){
    botao.addEventListener('click',()=>{
      contar('clique');
      if(pixelAtivo&&window.fbq) window.fbq('track','Lead',{content_name:`canal-${versao}`});
    });
  }
})();
