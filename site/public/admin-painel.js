import {comissao,cliques,janela,media,periodoAnterior,pontos,porHorario,porLoja,porRede,ranking,total,vendas,vendasDaLoja,visitas} from './admin-painel-contas.js?v=20261227-1';
import {barras,byId,curta,decimal,dolares,el,grafico,intervalo,numero,reais,semana,tabela} from './admin-painel-base.js?v=20261227-2';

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

  const porSemana=periodo>31,comum={rotulo:d=>curta(d.de),titulo:intervalo,semValor:porSemana?'semana incompleta':'sem dados'},quando=porSemana?'por semana':'por dia';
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
carregar().catch(erro=>{byId('painel-situacao').textContent=erro.message;});
