(()=>{
  const form=document.getElementById('check-form'),saida=document.getElementById('check-result');
  if(!form||!saida) return;
  const botao=form.querySelector('button'),ERROS={sem_link:'Cole o link do produto, começando com https://.',preco_invalido:'Não entendi o preço. Escreva assim: 199,90.',
    rate_limited:'Muitas consultas seguidas. Espere um minuto e tente de novo.',limite_do_dia:'Chegamos ao limite de consultas de hoje. Tente amanhã ou use o bot no Telegram.'};
  const reais=v=>Number(v).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
  function el(tag,classe,texto){const e=document.createElement(tag);if(classe)e.className=classe;if(texto)e.textContent=texto;return e;}
  function link(url,texto,classe,loja){
    const a=el('a',classe,texto);a.href=url;a.target='_blank';a.rel=loja?'nofollow sponsored noopener':'noopener';return a;
  }
  function mostrar(d){
    const c=el('section',`check-card${d.cor?` check-${d.cor}`:''}`);
    const topo=el('div','check-verdict');topo.append(el('h2','',`${d.emoji} ${d.titulo}`));
    if(d.detalhe)topo.append(el('p','',d.detalhe));
    if(d.medido)topo.append(el('p','check-measured',d.medido));
    c.append(topo);
    if(d.nome){
      const produto=el('div','check-product');
      if(d.imagem){const i=el('img');i.src=d.imagem;i.alt='';i.width=72;i.height=72;i.addEventListener('error',()=>i.remove());produto.append(i);}
      const t=el('div');t.append(el('strong','',d.nome),el('span','',d.loja));produto.append(t);c.append(produto);
    }
    const n=d.numeros,lista=[];
    if(d.preco)lista.push([d.visto?'Você está vendo':'Agora',reais(d.preco)]);
    if(n)lista.push(['Normal',reais(n.normal)],['Menor',reais(n.menor)],['Maior',reais(n.maior)]);
    if(lista.length){const dl=el('dl','check-numbers');for(const [k,v] of lista){const g=el('div');g.append(el('dt','',k),el('dd','',v));dl.append(g);}c.append(dl);}
    const base=[n?`${n.dias} dias anotados`:'',d.lido].filter(Boolean).join('. ');
    if(base)c.append(el('p','check-base',`${base}.`));
    if(d.nota)c.append(el('p','check-note',d.nota));
    const l=d.links||{},acoes=el('div','check-actions');
    if(l.alerta)acoes.append(link(l.alerta,'🔔 Me avise quando baixar','alerts-cta'));
    if(l.loja)acoes.append(link(l.loja,'Ver na loja ↗','check-link',true));
    if(l.historico)acoes.append(link(l.historico,'Ver histórico','check-link'));
    if(acoes.children.length)c.append(acoes);
    if(l.loja)c.append(el('p','check-base','O link da loja é de afiliado, sem custo para você.'));
    saida.replaceChildren(c);
  }
  const avisar=texto=>saida.replaceChildren(el('p','check-error',texto));
  form.addEventListener('submit',async evento=>{
    evento.preventDefault();
    if(!form.link.value.trim())return avisar(ERROS.sem_link);
    botao.disabled=true;botao.textContent='Conferindo…';
    try{
      const r=await fetch('/api/conferir',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({link:form.link.value,preco:form.preco.value})});
      const d=await r.json().catch(()=>({}));
      if(!r.ok)avisar(ERROS[d.error]||'Não deu para conferir agora. Tente de novo em alguns minutos.');else mostrar(d);
      saida.scrollIntoView({behavior:'smooth',block:'nearest'});
    }catch{avisar('Sem conexão. Tente de novo.');}
    finally{botao.disabled=false;botao.textContent='Conferir';}
  });
})();
