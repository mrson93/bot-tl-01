// Peças comuns das páginas do painel: formatos, dica, gráficos, barras e tabelas.
import {escala} from './admin-painel-contas.js?v=20261227-1';

const SVG='http://www.w3.org/2000/svg';
export const byId=id=>document.getElementById(id);
export const numero=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR');
export const decimal=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1});
export const reais=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
export const dolares=valor=>valor===null||valor===undefined?'–':Number(valor).toLocaleString('pt-BR',{style:'currency',currency:'USD'});
export const curta=data=>`${data.slice(8,10)}/${data.slice(5,7)}`;
export const semana=data=>['dom','seg','ter','qua','qui','sex','sáb'][new Date(`${data}T00:00:00Z`).getUTCDay()];
export const intervalo=ponto=>ponto.de===ponto.ate?`${semana(ponto.de)}, ${curta(ponto.de)}`:`${curta(ponto.de)} a ${curta(ponto.ate)}`;

// Nomes de produtos vêm das lojas: entram sempre como texto, nunca como HTML.
export function el(nome,classe,texto) {const item=document.createElement(nome);if(classe) item.className=classe;if(texto!==undefined) item.textContent=texto;return item;}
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
export const esconderDica=()=>{dica.hidden=true;};

function legenda(series) {
  const lista=el('ul','painel-legenda');
  for(const serie of series) {const item=el('li','',serie.nome);item.prepend(el('i',`amostra ${serie.cor}`));lista.append(item);}
  return lista;
}

// Linha (uma série) ou colunas (uma ou mais séries empilhadas), com um eixo só.
export function grafico(alvo,{dados,series,tipo,formato,eixo=formato,inteiros=true,rotulo,titulo,detalhe,descricao,semValor='sem dados'}) {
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
    mostrarDica(titulo(d),detalhe?detalhe(d):series.map((serie,s)=>({nome:serie.nome,cor:series.length>1?serie.cor:'',valor:d.valores[s]===null?semValor:formato(d.valores[s])})),caixa.left+x(i),caixa.top+(somas[i]===null?base:y(somas[i])));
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

export function barras(alvo,linhas,{valor,formato,detalhe}) {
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

export function tabela(alvo,colunas,linhas) {
  if(!linhas.length) {alvo.replaceChildren(el('p','painel-vazio','Ainda sem dados neste período.'));return;}
  const quadro=el('table'),cabeca=el('tr'),corpo=el('tbody');
  for(const [nome] of colunas) {const celula=el('th','',nome);celula.scope='col';cabeca.append(celula);}
  for(const linha of linhas) {
    const fileira=el('tr');
    colunas.forEach(([,valor],i)=>{const celula=el(i?'td':'th','',valor(linha));if(!i) celula.scope='row';fileira.append(celula);});corpo.append(fileira);
  }
  const topo=el('thead');topo.append(cabeca);quadro.append(topo,corpo);alvo.replaceChildren(quadro);
}

addEventListener('scroll',esconderDica,{passive:true});
