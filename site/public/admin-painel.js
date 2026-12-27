import {comissao,cliques,escala,janela,media,periodoAnterior,pontos,porHorario,porLoja,porRede,ranking,total,vendas,vendasDaLoja,visitas} from './admin-painel-contas.js?v=20261227-1';

const byId=id=>document.getElementById(id),SVG='http://www.w3.org/2000/svg';
const numero=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR');
const decimal=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1});
const reais=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
const dolares=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR',{style:'currency',currency:'USD'});
const curta=data=>`${data.slice(8,10)}/${data.slice(5,7)}`;
const semana=data=>['dom','seg','ter','qua','qui','sex','sáb'][new Date(`${data}T00:00:00Z`).getUTCDay()];
const intervalo=ponto=>ponto.de===ponto.ate?`${semana(ponto.de)}, ${curta(ponto.de)}`:`${curta(ponto.de)} a ${curta(ponto.ate)}`;

// Nomes de produtos vêm das lojas: entram sempre como texto, nunca como HTML.
function el(nome,classe,texto) {const item=document.createElement(nome);if(classe) item.className=classe;if(texto!==undefined) item.textContent=texto;return item;}
function svg(nome,atributos) {const item=document.createElementNS(SVG,nome);for(const [chave,valor] of Object.entries(atributos||{})) item.setAttribute(chave,valor);return item;}

const dica=el('div','painel-dica');dica.hidden=true;document.body.append(dica);
function mostrarDica(titulo,linhas,x,y) {
  dica.replaceChildren(el('p','painel-dica-titulo',titulo),...linhas.map(({nome,valor,cor})=>{
    const linha=el('p');if(cor) linha.append(el('i',`traco ${cor}`));linha.append(el('strong','',valor),el('span','',nome));return linha;}));
  dica.hidden=false;
  const largura=dica.offsetWidth,altura=dica.offsetHeight;
  dica.style.left=`${Math.max(8,Math.min(x+14,document.documentElement.clientWidth-largura-8))}px`;
  dica.style.top=`${y-altura-14<8?y+18:y-altura-14}px`;
}
const esconderDica=()=>{dica.hidden=true;};

function legenda(series) {
  const lista=el('ul','painel-legenda');
  for(const serie of series) {const item=el('li','',serie.nome);item.prepend(el('i',`amostra ${serie.cor}`));lista.append(item);}
  return lista;
}

// Linha (uma série) ou colunas (uma ou mais séries empilhadas), com um eixo só.
function grafico(alvo,{dados,series,tipo,formato,eixo=formato,inteiros=true,rotulo,titulo,detalhe,descricao}) {
  const largura=Math.max(260,alvo.clientWidth),altura=210,topo=22,base=altura-26;
  const somas=dados.map(d=>d.valores.every(v=>v===null)?null:d.valores.reduce((a,b)=>a+(b||0),0));
  alvo.replaceChildren();
  if(somas.every(v=>v===null)) {alvo.append(el('p','painel-vazio','Ainda sem dados neste período.'));return;}
  const marcas=escala(Math.max(...somas.map(v=>v||0)),4,inteiros),maximo=marcas.at(-1);
  const esquerda=Math.max(...marcas.map(m=>eixo(m).length))*6.6+12,direita=largura-10;
  const faixa=(direita-esquerda)/dados.length,x=i=>esquerda+faixa*(i+.5),y=v=>base-(base-topo)*v/maximo;
  const desenho=svg('svg',{width:largura,height:altura,viewBox:`0 0 ${largura} ${altura}`,role:'img',tabindex:0,'aria-label':descricao});
  for(const marca of marcas) {
    desenho.append(svg('line',{x1:esquerda,x2:direita,y1:y(marca),y2:y(marca),class:marca?'grade':'eixo'}));
    const texto=svg('text',{x:esquerda-7,y:y(marca)+4,class:'marca','text-anchor':'end'});texto.textContent=eixo(marca);desenho.append(texto);
  }
  const salto=Math.max(1,Math.ceil((Math.max(...dados.map(d=>rotulo(d).length))*6.4+14)/faixa));
  dados.forEach((d,i)=>{if((dados.length-1-i)%salto) return;const texto=svg('text',{x:x(i),y:altura-7,class:'marca','text-anchor':'middle'});texto.textContent=rotulo(d);desenho.append(texto);});
  const foco=svg('line',{y1:topo-8,y2:base,class:'mira',visibility:'hidden'});
  const rotular=(i,valor)=>{const texto=svg('text',{x:Math.min(Math.max(x(i),esquerda+14),direita-2),y:y(valor)-9,class:'valor','text-anchor':x(i)>direita-26?'end':'middle'});texto.textContent=formato(valor);desenho.append(texto);};
  const bolinha=svg('circle',{r:5,class:`ponto ${series[0].cor}`,visibility:'hidden'});
  const colunas=[];
  if(tipo==='linha') {
    desenho.append(foco);
    let trecho=[];const trechos=[];
    somas.forEach((v,i)=>{if(v===null) {if(trecho.length) trechos.push(trecho);trecho=[];} else trecho.push([x(i),y(v)]);});if(trecho.length) trechos.push(trecho);
    for(const t of trechos) {
      const caminho=t.map(([a,b],i)=>`${i?'L':'M'}${a.toFixed(1)} ${b.toFixed(1)}`).join('');
      if(t.length>1) desenho.append(svg('path',{d:`${caminho}L${t.at(-1)[0].toFixed(1)} ${base}L${t[0][0].toFixed(1)} ${base}Z`,class:`area ${series[0].cor}`}),svg('path',{d:caminho,class:`linha ${series[0].cor}`}));
      else desenho.append(svg('circle',{cx:t[0][0],cy:t[0][1],r:4,class:`ponto ${series[0].cor}`}));
    }
    const fim=somas.findLastIndex(v=>v!==null);
    desenho.append(svg('circle',{cx:x(fim),cy:y(somas[fim]),r:4,class:`ponto ${series[0].cor}`}),bolinha);rotular(fim,somas[fim]);
  } else {
    const grossura=Math.max(2,Math.min(24,faixa-2));
    dados.forEach((d,i)=>{
      const grupo=svg('g',{class:'coluna'});let pe=0;const usadas=d.valores.map((v,s)=>[v||0,s]).filter(([v])=>v>0);
      usadas.forEach(([v,s],ordem)=>{
        const cima=y(pe+v),baixo=y(pe)-(ordem?2:0),a=x(i)-grossura/2,b=a+grossura,alturaBarra=Math.max(1,baixo-cima),raio=ordem===usadas.length-1?Math.min(4,grossura/2,alturaBarra):0;
        grupo.append(svg('path',{d:`M${a} ${baixo}V${baixo-alturaBarra+raio}Q${a} ${baixo-alturaBarra} ${a+raio} ${baixo-alturaBarra}H${b-raio}Q${b} ${baixo-alturaBarra} ${b} ${baixo-alturaBarra+raio}V${baixo}Z`,class:`barra ${series[s].cor}`}));pe+=v;
      });
      colunas.push(grupo);desenho.append(grupo);
    });
    const maior=somas.indexOf(Math.max(...somas.map(v=>v??-1)));if(somas[maior]>0) rotular(maior,somas[maior]);
  }
  let atual=dados.length;
  const apontar=i=>{
    atual=i;const caixa=desenho.getBoundingClientRect(),d=dados[i];
    if(tipo==='linha') {foco.setAttribute('x1',x(i));foco.setAttribute('x2',x(i));foco.setAttribute('visibility','visible');
      bolinha.setAttribute('visibility',somas[i]===null?'hidden':'visible');if(somas[i]!==null) {bolinha.setAttribute('cx',x(i));bolinha.setAttribute('cy',y(somas[i]));}}
    colunas.forEach((coluna,c)=>coluna.classList.toggle('apagada',c!==i));
    mostrarDica(titulo(d),detalhe?detalhe(d):series.map((serie,s)=>({nome:serie.nome,cor:series.length>1?serie.cor:'',valor:d.valores[s]===null?(periodo>31?'semana incompleta':'sem dados'):formato(d.valores[s])})),caixa.left+x(i),caixa.top+(somas[i]===null?base:y(somas[i])));
  };
  const sair=()=>{foco.setAttribute('visibility','hidden');bolinha.setAttribute('visibility','hidden');colunas.forEach(c=>c.classList.remove('apagada'));esconderDica();};
  desenho.addEventListener('pointermove',evento=>{const caixa=desenho.getBoundingClientRect();apontar(Math.max(0,Math.min(dados.length-1,Math.floor((evento.clientX-caixa.left-esquerda)/faixa))));});
  desenho.addEventListener('pointerleave',sair);desenho.addEventListener('blur',sair);
  desenho.addEventListener('keydown',evento=>{
    if(evento.key==='Escape') return sair();if(!['ArrowLeft','ArrowRight'].includes(evento.key)) return;
    evento.preventDefault();apontar(Math.max(0,Math.min(dados.length-1,atual+(evento.key==='ArrowLeft'?-1:1))));});
  if(series.length>1) alvo.append(legenda(series));
  alvo.append(desenho);
}

function barras(alvo,linhas,{valor,formato,detalhe}) {
  alvo.replaceChildren();
  const maximo=Math.max(0,...linhas.map(valor));
  if(!maximo) {alvo.append(el('p','painel-vazio','Ainda sem dados neste período.'));return;}
  const lista=el('ul','painel-barras');
  for(const linha of linhas) {
    const item=el('li'),trilho=el('span','trilho'),barra=el('i','cor-1');item.tabIndex=0;
    barra.style.width=`${100*valor(linha)/maximo}%`;trilho.append(barra);
    item.append(el('span','nome',linha.nome),trilho,el('strong','',formato(valor(linha))));
    const mostrar=(x,y)=>mostrarDica(linha.nome,detalhe(linha),x,y);
    item.addEventListener('pointermove',evento=>mostrar(evento.clientX,evento.clientY));item.addEventListener('pointerleave',esconderDica);
    item.addEventListener('focus',()=>{const caixa=item.getBoundingClientRect();mostrar(caixa.left+90,caixa.top);});item.addEventListener('blur',esconderDica);
    lista.append(item);
  }
  alvo.append(lista);
}

function tabela(alvo,colunas,linhas) {
  if(!linhas.length) {alvo.replaceChildren(el('p','painel-vazio','Ainda sem dados neste período.'));return;}
  const quadro=el('table'),cabeca=el('tr'),corpo=el('tbody');
  for(const [nome] of colunas) {const celula=el('th','',nome);celula.scope='col';cabeca.append(celula);}
  for(const linha of linhas) {
    const fileira=el('tr');
    colunas.forEach(([,valor],i)=>{const celula=el(i?'td':'th','',valor(linha));if(!i) celula.scope='row';fileira.append(celula);});corpo.append(fileira);
  }
  const topo=el('thead');topo.append(cabeca);quadro.append(topo,corpo);alvo.replaceChildren(quadro);
}

// Compara as médias por dia dos dois períodos.
function variacao(agora,antes,dias) {
  if(agora===null||antes===null) return el('span','variacao','sem período anterior para comparar');
  const texto=`que nos ${dias} dias anteriores`;
  if(!antes) return el('span','variacao',agora?'antes era zero':'igual ao período anterior');
  const mudou=Math.round(100*(agora-antes)/antes);
  if(!mudou) return el('span','variacao',`igual aos ${dias} dias anteriores`);
  const item=el('span','variacao',` ${texto}`);item.prepend(el('b',mudou>0?'subiu':'desceu',`${mudou>0?'▲':'▼'} ${Math.abs(mudou).toLocaleString('pt-BR')}% ${mudou>0?'mais':'menos'}`));return item;
}

let resposta=null,periodo=30;

function desenhar() {
  const {dias}=resposta,ate=dias.at(-1).data,atual=janela(dias,periodo,ate),antes=periodoAnterior(dias,periodo,ate);
  const comDolar=dias.some(dia=>comissao(dia,'AliExpress','USD'));
  const numeros=[['Visitas no site',visitas,numero],['Cliques para as lojas',cliques,numero],['Vendas',vendas,numero],
    ['Comissão da Shopee',dia=>comissao(dia,'Shopee','BRL'),reais],
    ...(comDolar?[['Comissão do AliExpress',dia=>comissao(dia,'AliExpress','USD'),dolares]]:[]),
    ['Ofertas postadas',dia=>dia?.posts?.total??null,numero]];
  byId('painel-numeros').replaceChildren(...numeros.map(([nome,valor,formato])=>{
    const cartao=el('div'),agora=total(atual,valor);
    cartao.append(el('span','nome',nome),el('strong','',formato(agora)),variacao(media(atual,valor),antes?media(antes,valor):null,periodo));return cartao;}));

  const porSemana=periodo>31,comum={rotulo:d=>curta(d.de),titulo:intervalo},quando=porSemana?'por semana':'por dia';
  const serie=(id,nome,valor,extra)=>grafico(byId(id),{...comum,dados:pontos(atual,[valor]),series:[{nome,cor:'cor-1'}],formato:numero,descricao:`${nome} ${quando}. Os números estão em Números dia a dia.`,...extra});
  serie('g-visitas','visitas',visitas,{tipo:'linha'});
  serie('g-cliques','cliques',cliques,{tipo:'linha'});
  grafico(byId('g-vendas'),{...comum,dados:pontos(atual,[dia=>vendasDaLoja(dia,'Shopee'),dia=>vendasDaLoja(dia,'AliExpress')]),series:[{nome:'Shopee',cor:'cor-2'},{nome:'AliExpress',cor:'cor-1'}],tipo:'colunas',formato:numero,descricao:`Vendas ${quando}, por loja. Os números estão em Números dia a dia.`});
  serie('g-comissao','comissão',dia=>comissao(dia,'Shopee','BRL'),{tipo:'colunas',formato:reais,eixo:v=>`R$ ${numero(v)}`,inteiros:false});

  const lojas=porLoja(atual),redes=porRede(atual),horario=porHorario(atual);
  const contas=l=>[{valor:numero(l.cliques),nome:'cliques'},{valor:numero(l.posts),nome:'posts'},{valor:decimal(l.taxa),nome:'cliques a cada 100 posts'}];
  barras(byId('g-lojas'),lojas.filter(l=>l.cliques||l.posts),{valor:l=>l.cliques,formato:numero,detalhe:contas});
  barras(byId('g-redes'),redes.filter(r=>r.cliques),{valor:r=>r.cliques,formato:numero,detalhe:contas});
  barras(byId('g-taxa'),redes.filter(r=>r.taxa!==null&&r.posts>=2*periodo&&r.nome!=='Outros').sort((a,b)=>b.taxa-a.taxa),{valor:r=>r.taxa,formato:decimal,detalhe:contas});
  const alvoHoras=byId('g-horas');
  if(horario.dias) grafico(alvoHoras,{dados:horario.faixas.map(f=>({...f,valores:[f.taxa]})),series:[{nome:'cliques a cada 100 posts',cor:'cor-1'}],tipo:'colunas',formato:decimal,eixo:numero,inteiros:false,rotulo:f=>f.nome,titulo:f=>`Posts das ${f.nome}`,detalhe:contas,
    descricao:horario.faixas.map(f=>`${f.nome}: ${decimal(f.taxa)}`).join('; ')});
  else alvoHoras.replaceChildren(el('p','painel-vazio','Ainda sem dados neste período.'));
  byId('painel-horas-nota').textContent=horario.dias?`Só links curtos, com os cliques até a tarde do dia seguinte. ${horario.dias} de ${periodo} dias com esse dado.`:'';

  tabela(byId('t-lojas'),[['Loja',l=>l.nome],['Posts',l=>numero(l.posts)],['Cliques',l=>numero(l.cliques)],['Cliques a cada 100 posts',l=>decimal(l.taxa)],['Vendas',l=>numero(l.vendas)],['Canceladas',l=>numero(l.canceladas)],['Comissão',l=>l.vendas===null?'–':l.dolares?dolares(l.dolares):reais(l.reais)]],lojas);
  tabela(byId('t-redes'),[['Rede',r=>r.nome],['Posts',r=>numero(r.posts)],['Cliques',r=>numero(r.cliques)],['Cliques a cada 100 posts',r=>decimal(r.taxa)],['Visitas ao site',r=>numero(r.visitas)],['Vendas',r=>numero(r.vendas)],['Comissão Shopee',r=>reais(r.reais)],...(comDolar?[['Comissão AliExpress',r=>dolares(r.dolares)]]:[])],redes);
  const produtos=titulo=>[['Produto',p=>p.nome],['Loja',p=>p.loja],[titulo,p=>numero(p.quantidade)]];
  tabela(byId('t-clicados'),produtos('Cliques'),ranking(atual,'mais_clicados'));
  tabela(byId('t-vendidos'),produtos('Unidades'),ranking(atual,'mais_vendidos'));
  tabela(byId('t-dias'),[['Dia',i=>`${curta(i.data)} ${semana(i.data)}`],['Visitas',i=>numero(visitas(i.dia))],['Cliques',i=>numero(cliques(i.dia))],['Posts',i=>numero(i.dia?.posts?.total)],['Falhas',i=>numero(i.dia?.posts?.falhas)],['Vendas Shopee',i=>numero(vendasDaLoja(i.dia,'Shopee'))],['Vendas AliExpress',i=>numero(vendasDaLoja(i.dia,'AliExpress'))],['Comissão Shopee',i=>reais(comissao(i.dia,'Shopee','BRL'))],...(comDolar?[['Comissão AliExpress',i=>dolares(comissao(i.dia,'AliExpress','USD'))]]:[])],[...atual].reverse());
}

function cabecalho() {
  const {dias,atualizado_em:hora,relatorio}=resposta,ultimo=dias.at(-1);
  const quando=hora?new Date(hora*1000).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'';
  byId('painel-situacao').textContent=`Dados até ${semana(ultimo.data)}, ${curta(ultimo.data)}${quando?` · recebidos em ${quando}`:''}`;
  const caixa=byId('painel-alertas'),alertas=ultimo.alertas||[];caixa.hidden=!alertas.length;
  if(alertas.length) {const lista=el('ul');lista.append(...alertas.map(alerta=>el('li','',alerta)));caixa.replaceChildren(el('h2','','⚠ Precisa de atenção'),lista);}
  byId('painel-texto').textContent=relatorio?.texto||'O primeiro relatório completo ainda não chegou.';
  if(relatorio?.data) byId('painel-texto-titulo').textContent=`Relatório completo de ${curta(relatorio.data)}`;
}

async function carregar() {
  const busca=await fetch('/api/admin/relatorio');
  if(!busca.ok) throw new Error('Não consegui carregar os dados. Atualize a página; se pedir, entre de novo.');
  resposta=await busca.json();
  if(!resposta.dias?.length) {byId('painel-situacao').textContent='O primeiro resumo chega com o próximo relatório diário.';return;}
  byId('painel-conteudo').hidden=false;cabecalho();desenhar();
  const conteudo=byId('painel-conteudo');let largura=conteudo.clientWidth,espera;
  new ResizeObserver(()=>{if(conteudo.clientWidth===largura) return;largura=conteudo.clientWidth;clearTimeout(espera);espera=setTimeout(desenhar,120);}).observe(conteudo);
}

for(const botao of document.querySelectorAll('[data-dias]')) botao.addEventListener('click',()=>{
  periodo=Number(botao.dataset.dias);
  for(const outro of document.querySelectorAll('[data-dias]')) outro.setAttribute('aria-pressed',String(outro===botao));
  if(resposta?.dias?.length) desenhar();
});
addEventListener('scroll',esconderDica,{passive:true});
carregar().catch(erro=>{byId('painel-situacao').textContent=erro.message;});
