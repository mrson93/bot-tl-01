import {diaBrasilia} from './_caderno_precos.js';
import {DIAS_NORMAL,precoNormal} from './_preco_normal.js';
import {money} from './_site.js';

// Regra única do preço (28/12/2026), a mesma dos posts do canal: compara o preço
// de agora com o normal, que é o do meio (mediana) entre os dias anotados antes
// de hoje, nos últimos 90. Antes eram três contas: a página usava a média, o bot
// a posição entre os dias, e o selo do card chamava de "baixo" até o preço que
// nunca mudou.
export const MARGEM=0.05;          // 5% para baixo ou para cima sai do normal
export const FOLGA_INFLADO=0.03;   // a menos de 3% do normal, não houve queda
export const ANUNCIADO_MIN=20;     // desconto da loja que vale conferir
export const JANELA_DIAS=90;
const DIA=86400;

export const EMOJI={baixo:'🟢',medio:'🟡',alto:'🔴',aprendendo:'⏳'};

export function nivelDoPreco(preco,normal,dias) {
  const p=Number(preco),n=Number(normal);
  if(!(p>0)||!(n>0)||Number(dias)<DIAS_NORMAL) return null;
  return p<=n*(1-MARGEM)?'baixo':p>=n*(1+MARGEM)?'alto':'medio';
}
export function ehInflado(preco,normal,dias,anunciado) {
  return Boolean(nivelDoPreco(preco,normal,dias))&&Number(anunciado)>=ANUNCIADO_MIN&&Number(preco)>Number(normal)*(1-FOLGA_INFLADO);
}

const reais=v=>money(v).replace(/\s/g,' ');
function textoDoPreco(nivel,pct,normal,ehMenor,dias) {
  if(nivel==='baixo') return `Preço baixo: ${pct}% abaixo do normal (${reais(normal)})${ehMenor?`, o menor em ${dias} dias anotados`:''}`;
  if(nivel==='alto') return `Preço alto: ${-pct}% acima do normal (${reais(normal)})`;
  return `Preço normal: o de costume é ${reais(normal)}`;
}

// dias: [{dia:'2026-12-28',preco}] ou só os preços. Devolve null sem preço de agora.
export function veredito(atual,dias=[],{now=Math.floor(Date.now()/1000),anunciado=0}={}) {
  const preco=Number(atual);
  if(!(preco>0)) return null;
  const hoje=diaBrasilia(now),desde=diaBrasilia(now-JANELA_DIAS*DIA);
  const v=dias.filter(d=>!d?.dia||(d.dia<hoje&&d.dia>=desde)).map(d=>Number(typeof d==='object'?d?.preco:d)).filter(p=>p>0);
  if(v.length<DIAS_NORMAL) return {nivel:'aprendendo',emoji:EMOJI.aprendendo,dias:v.length,inflado:false,
    texto:`Histórico em formação: ${v.length} de ${DIAS_NORMAL} dias`};
  const normal=precoNormal(v),menor=Math.min(...v),maior=Math.max(...v);
  const nivel=nivelDoPreco(preco,normal,v.length),pct=Math.round((1-preco/normal)*100);
  return {nivel,emoji:EMOJI[nivel],dias:v.length,normal,menor,maior,pct,
    ehMenor:nivel==='baixo'&&preco<=menor+.005,anunciado:Math.round(Number(anunciado)||0),
    inflado:ehInflado(preco,normal,v.length,anunciado),
    texto:textoDoPreco(nivel,pct,normal,preco<=menor+.005,v.length)};
}

// Mesma linha dos posts. Vazia sem histórico ou sem desconto anunciado.
export function linhaMedido(v) {
  if(!v?.normal||!(v.anunciado>=5)) return '';
  return `🔎 Desconto anunciado: ${v.anunciado}% · medido por nós: ${Math.max(0,v.pct)}%`;
}
