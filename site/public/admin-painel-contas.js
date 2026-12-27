// Contas do painel, sem tocar na página (testadas em site/test/painel.test.mjs).
const DIA_MS=86400000;
export const FAIXAS=[[6,9],[9,12],[12,15],[15,18],[18,21],[21,24],[0,6]];
export const LOJAS=['Amazon','Mercado Livre','Shopee','AliExpress'];

const soma=(lista,valor)=>lista.reduce((total,item)=>total+(Number(valor(item))||0),0);
const somaMapa=(destino,mapa)=>{for(const [nome,valor] of Object.entries(mapa||{})) destino[nome]=(destino[nome]||0)+(Number(valor)||0);return destino;};
export const taxa=(cliques,posts)=>posts?100*cliques/posts:null;

function voltar(data,dias) {return new Date(Date.parse(`${data}T00:00:00Z`)-dias*DIA_MS).toISOString().slice(0,10);}

// Os `quantidade` dias que terminam em `ate`; dia sem relatório vem com dia:null.
export function janela(dias,quantidade,ate) {
  const porData=new Map(dias.map(dia=>[dia.data,dia]));
  return Array.from({length:quantidade},(_,i)=>{const data=voltar(ate,quantidade-1-i);return {data,dia:porData.get(data)||null};});
}

export function periodoAnterior(dias,quantidade,ate) {
  const antes=janela(dias,quantidade,voltar(ate,quantidade));
  // Sem quase todos os dias, a comparação enganaria.
  return antes.filter(item=>item.dia).length>=quantidade*.8?antes:null;
}

export const visitas=dia=>dia?.visitas??null;
export const cliques=dia=>dia?.cliques?.total??null;
export const vendasDaLoja=(dia,loja)=>dia?.vendas?.[loja]?.validas??null;
export const comissao=(dia,loja,moeda)=>{const venda=dia?.vendas?.[loja];return venda?Number(venda.comissao?.[moeda])||0:null;};
export function vendas(dia) {
  const lojas=Object.values(dia?.vendas||{}).filter(Boolean);
  return lojas.length?soma(lojas,loja=>loja.validas):null;
}

// Total de um período; null quando nenhum dia tem o dado.
export function total(itens,valor) {
  const lidos=itens.map(item=>valor(item.dia)).filter(v=>v!==null&&v!==undefined);
  return lidos.length?soma(lidos,v=>v):null;
}

// Média por dia lido: um dia sem relatório não distorce a comparação.
export function media(itens,valor) {
  const lidos=itens.map(item=>valor(item.dia)).filter(v=>v!==null&&v!==undefined);
  return lidos.length?soma(lidos,v=>v)/lidos.length:null;
}

// Semana com mais de um dia sem o dado pareceria queda: fica em branco.
const completa=(grupo,valor)=>grupo.filter(item=>{const v=valor(item.dia);return v===null||v===undefined;}).length<=(grupo.length>1?1:0);

// Pontos do gráfico: um por dia, ou um por semana nos períodos longos.
export function pontos(itens,valores) {
  const passo=itens.length>31?7:1,grupos=[];
  for(let i=0;i<itens.length;i+=passo) {
    const grupo=itens.slice(i,i+passo);
    grupos.push({de:grupo[0].data,ate:grupo.at(-1).data,valores:valores.map(valor=>completa(grupo,valor)?total(grupo,valor):null)});
  }
  return grupos;
}

export function porLoja(itens) {
  const posts={},cliquesLoja={},linhas=[];
  for(const {dia} of itens) if(dia) {somaMapa(posts,dia.posts?.lojas);somaMapa(cliquesLoja,dia.cliques?.lojas);}
  for(const nome of new Set([...LOJAS,...Object.keys(posts),...Object.keys(cliquesLoja)])) {
    const informa=itens.some(({dia})=>dia?.vendas?.[nome]);
    linhas.push({nome,posts:posts[nome]||0,cliques:cliquesLoja[nome]||0,taxa:taxa(cliquesLoja[nome]||0,posts[nome]),
      vendas:informa?total(itens,dia=>vendasDaLoja(dia,nome)):null,
      canceladas:informa?total(itens,dia=>dia?.vendas?.[nome]?.canceladas??null):null,
      reais:informa?total(itens,dia=>comissao(dia,nome,'BRL')):null,
      dolares:informa?total(itens,dia=>comissao(dia,nome,'USD')):null});
  }
  return linhas.sort((a,b)=>b.cliques-a.cliques||b.posts-a.posts);
}

const ORIGENS={telegram:'Telegram',bluesky:'Bluesky',bsky:'Bluesky',x:'X',twitter:'X',facebook:'Facebook',instagram:'Instagram'};

export function porRede(itens) {
  const redes={},item=nome=>redes[nome]??={nome,posts:0,cliques:0,visitas:0,vendas:0,reais:0,dolares:0};
  for(const {dia} of itens) if(dia) {
    for(const [nome,valor] of Object.entries(dia.posts?.redes||{})) item(nome).posts+=Number(valor)||0;
    for(const [nome,valor] of Object.entries(dia.cliques?.redes||{})) item(nome).cliques+=Number(valor)||0;
    for(const [nome,valor] of Object.entries(dia.origens||{})) if(ORIGENS[nome.toLowerCase()]) item(ORIGENS[nome.toLowerCase()]).visitas+=Number(valor)||0;
    for(const loja of Object.values(dia.vendas||{})) for(const [nome,venda] of Object.entries(loja?.redes||{})) {
      const rede=item(nome);rede.vendas+=Number(venda.validas)||0;
      rede.reais+=Number(venda.comissao?.BRL)||0;rede.dolares+=Number(venda.comissao?.USD)||0;
    }
  }
  return Object.values(redes).map(rede=>({...rede,taxa:rede.nome==='Site'?null:taxa(rede.cliques,rede.posts)}))
    .sort((a,b)=>(a.nome==='Outros')-(b.nome==='Outros')||b.cliques-a.cliques||b.posts-a.posts);
}

export function porHorario(itens) {
  const horas={};let dias=0;
  for(const {dia} of itens) {
    const lidas=Object.entries(dia?.horas||{});if(lidas.length) dias++;
    for(const [hora,[links,quantidade]] of lidas) {const item=horas[hora]??=[0,0];item[0]+=Number(links)||0;item[1]+=Number(quantidade)||0;}
  }
  return {dias,faixas:FAIXAS.map(([de,ate])=>{
    let posts=0,quantidade=0;for(let hora=de;hora<ate;hora++) {posts+=horas[hora]?.[0]||0;quantidade+=horas[hora]?.[1]||0;}
    return {nome:`${String(de).padStart(2,'0')}–${String(ate).padStart(2,'0')}h`,posts,cliques:quantidade,taxa:taxa(quantidade,posts)};
  })};
}

export function ranking(itens,campo,limite=10) {
  const produtos=new Map();
  for(const {dia} of itens) for(const [nome,loja,quantidade] of dia?.[campo]||[]) {
    const chave=`${loja}|${nome}`,item=produtos.get(chave)||{nome,loja,quantidade:0};
    item.quantidade+=Number(quantidade)||0;produtos.set(chave,item);
  }
  return [...produtos.values()].sort((a,b)=>b.quantidade-a.quantidade||a.nome.localeCompare(b.nome)).slice(0,limite);
}

// Marcas redondas do eixo, começando em zero.
export function escala(maximo,marcas=4,inteiros=true) {
  if(!(maximo>0)) return [0,1];
  const bruto=maximo/marcas,base=10**Math.floor(Math.log10(bruto));
  let passo=[1,2,2.5,5,10].map(m=>m*base).find(p=>p>=bruto-1e-9);
  if(inteiros) passo=Math.max(1,Math.ceil(passo));
  const lista=[0];while(lista.at(-1)<maximo-1e-9) lista.push(Number((lista.at(-1)+passo).toFixed(6)));
  return lista;
}
