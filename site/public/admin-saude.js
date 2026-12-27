import {barras,byId,curta,el,grafico,numero} from './admin-painel-base.js?v=20261227-2';
import {avaliar,geral,LIMITE_BANCO,motivos,relogio} from './admin-saude-contas.js?v=20261227-1';

const SINAL={ok:['✓','Funcionando'],atencao:['!','Atenção'],parado:['✕','Problema'],info:['·','Informação']};
const sinal=estado=>{const marca=el('i',`sinal ${estado}`,SINAL[estado][0]);marca.setAttribute('role','img');marca.setAttribute('aria-label',SINAL[estado][1]);return marca;};

function lista(alvo,itens) {
  if(!itens.length) {alvo.replaceChildren(el('li','painel-vazio','Sem dados ainda.'));return;}
  alvo.replaceChildren(...itens.map(({nome,estado,valor,detalhe})=>{
    const linha=el('li',estado),texto=el('div'),topo=el('p');
    topo.append(el('span','nome',nome),el('strong','',valor));texto.append(topo);if(detalhe) texto.append(el('p','detalhe',detalhe));
    linha.append(sinal(estado),texto);return linha;}));
}

let dados=null;

function graficos() {
  const horas=(dados.bot?.horas||[]).map(([hora,rodadas,publicadas])=>({hora,rodadas,valores:[publicadas]}));
  const hora=d=>`${Number(relogio(d.hora).slice(0,2))}h`;
  if(horas.length) grafico(byId('g-horas'),{dados:horas,series:[{nome:'publicações',cor:'cor-1'}],tipo:'colunas',formato:numero,rotulo:hora,
    titulo:d=>`Das ${hora(d)} às ${(Number(relogio(d.hora).slice(0,2))+1)%24}h`,detalhe:d=>[{nome:'publicações',valor:numero(d.valores[0])},{nome:'rodadas',valor:numero(d.rodadas)}],
    descricao:`Publicações por hora: ${horas.map(d=>`${hora(d)}, ${d.valores[0]}`).join('; ')}`});
  else byId('g-horas').replaceChildren(el('p','painel-vazio','Sem dados ainda.'));
  const dias=(dados.banco||[]).map(d=>({...d,valores:[Math.round(100*d.lidas/LIMITE_BANCO)]})),pct=v=>`${numero(v)}%`;
  if(dias.length) grafico(byId('g-banco'),{dados:dias,series:[{nome:'do limite',cor:'cor-1'}],tipo:'colunas',formato:pct,rotulo:d=>curta(d.dia),titulo:d=>curta(d.dia),
    detalhe:d=>[{nome:'do limite',valor:pct(d.valores[0])},{nome:'linhas lidas',valor:numero(d.lidas)}],descricao:`Uso do banco por dia: ${dias.map(d=>`${curta(d.dia)}, ${d.valores[0]}%`).join('; ')}`});
  else byId('g-banco').replaceChildren(el('p','painel-vazio','Ainda sem medição.'));
  const recusas=motivos(dados.bot);
  barras(byId('g-rejeicoes'),recusas,{valor:r=>r.total,formato:numero,detalhe:r=>[{nome:'recusas em 24 h',valor:numero(r.total)}]});
}

function desenhar() {
  const grupos=avaliar(dados),resumo=geral(grupos),caixa=byId('saude-geral');
  caixa.className=`saude-geral ${resumo.estado}`;
  const texto=el('div');texto.append(el('h2','',resumo.titulo));
  if(resumo.itens.length) {const itens=el('ul');itens.append(...resumo.itens.map(i=>el('li','',`${i.nome}: ${i.valor[0].toLowerCase()}${i.valor.slice(1)}`)));texto.append(itens);}
  caixa.replaceChildren(sinal(resumo.estado),texto);
  for(const [grupo,itens] of Object.entries(grupos)) lista(byId(`s-${grupo}`),itens);
  byId('painel-situacao').textContent=`Conferido às ${relogio(dados.agora)}${dados.bot?` · bot às ${relogio(dados.bot.gerado_em)}`:''}`;
  graficos();
}

async function carregar() {
  const busca=await fetch('/api/admin/saude');
  if(!busca.ok) throw new Error('Não consegui carregar os dados. Atualize a página; se pedir, entre de novo.');
  dados=await busca.json();byId('painel-conteudo').hidden=false;desenhar();
}
const avisar=erro=>{byId('painel-situacao').textContent=erro.message;};

byId('saude-atualizar').addEventListener('click',()=>{byId('painel-situacao').textContent='Atualizando…';carregar().catch(avisar);});
const conteudo=byId('painel-conteudo');let largura=0,espera;
new ResizeObserver(()=>{if(!dados||conteudo.clientWidth===largura) return;largura=conteudo.clientWidth;clearTimeout(espera);espera=setTimeout(graficos,120);}).observe(conteudo);
carregar().catch(avisar);
