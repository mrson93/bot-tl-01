import {byId,curta,el,reais,semana} from './admin-painel-base.js?v=20261227-2';
import {canaisDaPrevia,canaisDoResultado,ERROS,esperando,etapa,podePublicar,situacaoDaThread} from './admin-conteudo-contas.js?v=20261227-1';

let dados=null,desenhado='',espera=null,confirmar=null,enviando=false;
const quando=em=>new Date(em*1000).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
const hoje=()=>new Date().toLocaleDateString('sv-SE',{timeZone:'America/Sao_Paulo'});

async function chamar(corpo) {
  const resposta=await fetch('/api/admin/conteudo',corpo?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(corpo)}:undefined);
  const lido=await resposta.json().catch(()=>({}));
  if(!resposta.ok) throw new Error(ERROS[lido.error]||(corpo?'O pedido não foi aceito. Atualize a página e tente de novo.':'Não consegui carregar. Atualize a página; se pedir, entre de novo.'));
  return lido;
}

function botao(texto,acao,classe) {const b=el('button',classe,texto);b.type='button';b.addEventListener('click',()=>acao(b));return b;}

async function copiar(texto,b) {
  const antes=b.textContent;
  try {await navigator.clipboard.writeText(texto);b.textContent='Copiado';}
  catch {b.textContent='Não consegui copiar';}
  setTimeout(()=>{b.textContent=antes;},1800);
}

function textos(lista) {
  const caixa=el('div','conteudo-textos');
  for(const {rede,texto,copia} of lista) {
    const bloco=el('details','conteudo-texto'),titulo=el('summary','',rede),corpo=el('p','conteudo-post',texto);
    bloco.append(titulo,corpo,copia===false?el('p','detalhe','Aqui o link aparece encurtado. Para postar à mão, copie o texto do Telegram ou do WhatsApp, que levam o seu código.'):botao('Copiar texto',b=>copiar(texto,b)));caixa.append(bloco);
  }
  if(caixa.firstChild) caixa.firstChild.open=true;
  return caixa;
}

function artes(lista) {
  const caixa=el('div','conteudo-artes');
  for(const {nome,url} of lista) {
    if(!/^https:\/\//.test(url)) continue;
    const link=el('a'),imagem=el('img');link.href=url;link.target='_blank';link.rel='noopener';
    imagem.src=url;imagem.alt=`Arte para ${nome}`;imagem.loading='lazy';link.append(imagem,el('span','',`${nome}: abrir`));caixa.append(link);
  }
  return caixa;
}

function listaDeCanais(canais) {
  const lista=el('ul','conteudo-canais');
  for(const c of canais) {const item=el('li',c.sai||c.ok?'sai':c.falhou?'falhou':'');item.append(el('span','',c.nome),el('strong','',c.situacao));lista.append(item);}
  return lista;
}

function previa(pedido) {
  const p=pedido.previa,topo=el('div','conteudo-produto'),preco=el('p','conteudo-preco');
  preco.append(el('strong','',reais(p.preco)));
  if(p.original) preco.append(el('s','',reais(p.original)));
  if(p.desconto>0) preco.append(el('span','',`${p.desconto}% de desconto`));
  topo.append(el('h3','',p.nome),preco,el('p','detalhe',`${p.loja} · preço conferido em ${quando(p.lido_em)}`));
  const partes=[topo];
  if(p.avisos?.length) {const avisos=el('ul','conteudo-avisos');avisos.append(...p.avisos.map(a=>el('li','',a)));partes.push(avisos);}
  if(p.artes?.length) partes.push(el('h3','','Artes'),artes(p.artes));
  if(p.textos?.length) partes.push(el('h3','','Textos'),textos(p.textos));
  return partes;
}

function desenharPedido() {
  const {pedido}=dados,alvo=byId('k-pedido');
  const chave=JSON.stringify(pedido);if(chave===desenhado) return;desenhado=chave;
  if(!pedido) {alvo.replaceChildren(el('p','detalhe','Você vê a prévia antes: nada é publicado sem a sua confirmação.'));return;}
  const descartar=texto=>botao(texto,async b=>{b.disabled=true;try{await chamar({acao:'descartar',id:pedido.id});await atualizar();}catch(erro){b.disabled=false;avisar(erro.message);}});
  const passo=etapa(pedido),acoes=el('div','conteudo-acoes');
  if(passo) {
    const caixa=el('div','conteudo-espera');caixa.append(el('strong','',`${passo[0]}…`),el('p','detalhe',`${passo[1]} A página se atualiza sozinha.`));
    if(['ler','buscar'].includes(pedido.estado)) {acoes.append(descartar('Cancelar'));caixa.append(acoes);}
    alvo.replaceChildren(caixa);return;
  }
  if(pedido.estado==='erro') {
    const caixa=el('div','conteudo-erro');acoes.append(descartar('Fechar'));caixa.append(el('strong','','Não deu certo'),el('p','',pedido.erro||'O bot não explicou o motivo.'),acoes);
    alvo.replaceChildren(caixa);return;
  }
  if(pedido.estado==='feito') {
    const caixa=el('div','conteudo-feito'),canais=canaisDoResultado(pedido.resultado);
    caixa.append(el('strong','',canais.some(c=>c.ok)?'Publicado':'Nenhum canal recebeu'),el('p','',pedido.previa?.nome||''),listaDeCanais(canais));
    alvo.replaceChildren(caixa);return;
  }
  acoes.append(descartar('Descartar'),botao('Publicar',()=>perguntarPublicar(pedido),'principal'));
  alvo.replaceChildren(...previa(pedido),el('h3','','Canais'),listaDeCanais(canaisDaPrevia(pedido.previa.canais)),acoes);
}

function desenharThreads() {
  const dia=hoje(),ordem=[...dados.threads].sort((a,b)=>(a.data<dia)-(b.data<dia)||a.data.localeCompare(b.data));
  const abertas=new Set([...document.querySelectorAll('#k-threads details[open]')].map(d=>d.dataset.id));
  byId('k-threads').replaceChildren(...(ordem.length?ordem.map(t=>{
    const s=situacaoDaThread(t,dia),caixa=el('details','conteudo-thread'),titulo=el('summary'),posts=el('ol'),acoes=el('div','conteudo-acoes');
    caixa.dataset.id=t.id;caixa.open=abertas.has(t.id);
    titulo.append(el('strong','',t.titulo),el('span','',`${semana(t.data)}, ${curta(t.data)}`),el('span',`selo ${s.id}`,s.texto));
    posts.append(...t.posts.map(p=>el('li','conteudo-post',p)));
    caixa.append(titulo,el('h3','','X e Bluesky'),posts,el('h3','','Facebook'),el('p','conteudo-post',t.facebook));
    if(!['saiu','passou'].includes(s.id)) {
      if(s.id!=='cancelada') acoes.append(botao('Cancelar esta thread',()=>perguntarThread(t,'cancelada')));
      if(s.id!=='aprovada') acoes.append(botao('Aprovar',()=>perguntarThread(t,'aprovada'),'principal'));
      caixa.append(acoes);
    }
    return caixa;}):[el('p','painel-vazio','As threads aparecem aqui depois da próxima rodada do bot.')]));
}

function desenharRecentes() {
  byId('k-recentes').replaceChildren(...(dados.recentes.length?dados.recentes.map(r=>{
    const linha=el('li'),texto=el('div'),topo=el('p'),canais=canaisDoResultado(r.resultado),foram=canais.filter(c=>c.ok).map(c=>c.nome),falhas=canais.filter(c=>c.falhou).map(c=>c.nome);
    topo.append(el('span','nome',r.nome),el('strong','',reais(r.preco)));
    texto.append(topo,el('p','detalhe',`${quando(r.em)} · ${r.loja} · ${foram.join(', ')||'nenhum canal'}${falhas.length?` · falhou: ${falhas.join(', ')}`:''}`));
    linha.append(texto);return linha;}):[el('li','painel-vazio','Nada publicado por aqui ainda.')]));
}

function desenhar() {
  byId('painel-conteudo').hidden=false;byId('conteudo-login').hidden=dados.login.recente;
  desenharPedido();desenharThreads();desenharRecentes();
}

const avisar=texto=>{byId('painel-situacao').textContent=texto;};

async function atualizar() {
  clearTimeout(espera);
  dados=await chamar();avisar('Cole o link de um produto, confira a prévia e publique em todos os canais.');desenhar();
  if(esperando(dados.pedido)) espera=setTimeout(()=>atualizar().catch(tentarDepois),6000);
}
// Falha de rede no meio da espera: tenta de novo, sem apagar o que está na tela.
function tentarDepois(erro) {avisar(erro.message);espera=setTimeout(()=>atualizar().catch(tentarDepois),15000);}

function abrir(titulo,corpo,texto,problema,acao) {
  byId('k-dialogo-titulo').textContent=titulo;byId('k-dialogo-corpo').replaceChildren(...corpo);
  const aviso=byId('k-dialogo-aviso'),sim=byId('k-confirmar'),erro=problema||(dados.login.recente?'':ERROS.login_antigo);
  aviso.textContent=erro||texto;aviso.className=erro?'erro':'';sim.disabled=Boolean(erro);sim.hidden=false;byId('k-voltar').textContent='Voltar';
  confirmar=acao;byId('k-dialogo').showModal();
}

function perguntarPublicar(pedido) {
  const p=pedido.previa,agora=Math.floor(Date.now()/1000),vao=canaisDaPrevia(p.canais).filter(c=>c.sai).map(c=>c.nome);
  abrir('Publicar este produto?',[el('p','nome',p.nome),el('p','',`${reais(p.preco)} na ${p.loja}`),el('p','',`Vai para: ${vao.join(', ')||'nenhum canal'}.`)],
    'Depois de publicado, só dá para apagar em cada rede.',podePublicar(pedido,agora),()=>chamar({acao:'publicar',id:pedido.id}));
}

function perguntarThread(t,decisao) {
  const aprovar=decisao==='aprovada';
  abrir(aprovar?'Aprovar esta thread?':'Cancelar esta thread?',[el('p','nome',t.titulo),el('p','',`${semana(t.data)}, ${curta(t.data)}`)],
    aprovar?'No dia, a partir das 20h, o bot publica no Bluesky e no Facebook e manda a do X no seu Telegram, para você postar.':'Ela não sai. Você pode aprovar de novo até o dia.','',
    ()=>chamar({acao:'thread',id:t.id,versao:t.versao,decisao}));
}

byId('k-form').addEventListener('submit',async evento=>{
  evento.preventDefault();if(enviando) return;enviando=true;
  const campo=byId('k-link'),b=evento.submitter||byId('k-form').querySelector('button');b.disabled=true;avisar('Procurando o produto…');
  try {await chamar({acao:'buscar',link:campo.value});campo.value='';await atualizar();}
  catch(erro) {avisar(erro.message);}
  finally {enviando=false;b.disabled=false;}
});
byId('k-voltar').addEventListener('click',()=>byId('k-dialogo').close());
byId('k-dialogo').addEventListener('cancel',evento=>{if(enviando) evento.preventDefault();});
byId('k-confirmar').addEventListener('click',async()=>{
  if(enviando||!confirmar) return;enviando=true;
  const aviso=byId('k-dialogo-aviso'),sim=byId('k-confirmar'),nao=byId('k-voltar');sim.disabled=nao.disabled=true;aviso.className='';aviso.textContent='Enviando…';
  try {await confirmar();byId('k-dialogo').close();await atualizar();}
  catch(erro) {aviso.className='erro';aviso.textContent=erro.message;sim.hidden=true;nao.textContent='Fechar';}
  finally {enviando=false;sim.disabled=nao.disabled=false;}
});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&esperando(dados?.pedido)) atualizar().catch(tentarDepois);});

atualizar().catch(erro=>avisar(erro.message));
