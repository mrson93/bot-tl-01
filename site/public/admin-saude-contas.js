// Contas da página de saúde: só regras, sem tela, para dar para testar.
// Estados: 'ok', 'atencao', 'parado' e 'info' (não é bom nem ruim).
const MIN=60,HORA=3600;
export const LIMITE_BANCO=5_000_000;

export function duracao(segundos) {
  const s=Math.max(0,Math.round(segundos));
  if(s<90) return 'agora há pouco';
  if(s<90*MIN) return `há ${Math.round(s/MIN)} min`;
  if(s<48*HORA) return `há ${Math.round(s/HORA)} h`;
  return `há ${Math.round(s/(24*HORA))} dias`;
}
const partes=epoch=>Object.fromEntries(new Intl.DateTimeFormat('en-GB',{timeZone:'America/Sao_Paulo',hour:'2-digit',minute:'2-digit',day:'2-digit',month:'2-digit',hourCycle:'h23'}).formatToParts(new Date(epoch*1000)).map(p=>[p.type,p.value]));
export function relogio(epoch) {const p=partes(epoch);return `${p.hour}h${p.minute}`;}
const plural=(n,um,varios)=>`${n.toLocaleString('pt-BR')} ${n===1?um:varios}`;
const item=(nome,estado,valor,detalhe='')=>({nome,estado,valor,detalhe});

// Minutos desde que o bot abriu hoje; null quando está fora do horário.
export function abertoHa(agora,[inicio,fim]=[6,0]) {
  const p=partes(agora),hora=Number(p.hour),minuto=Number(p.minute);
  const dentro=inicio<=fim?hora>=inicio&&hora<=fim:hora>=inicio||hora<=fim;
  return dentro?((hora-inicio+24)%24)*60+minuto:null;
}

export function doBot(bot,agora) {
  if(!bot) return [item('Rodadas','info','Sem dados','O primeiro retrato chega no fim da próxima rodada do bot.')];
  const idade=agora-bot.gerado_em,aberto=abertoHa(agora,bot.horario),lista=[];
  // Logo depois de abrir, a última rodada ainda é a de ontem à noite.
  const espera=aberto===null?null:Math.min(idade,aberto*MIN);
  lista.push(item('Última rodada',espera===null?'info':espera>90*MIN?'parado':espera>45*MIN?'atencao':'ok',duracao(idade),
    espera===null?`Fora do horário de postar (das ${bot.horario[0]}h às ${bot.horario[1]}h59).`:espera>45*MIN?'O normal é uma a cada 8 a 22 minutos. Veja se o modo do bot no Telegram está em Pausado.':`Terminou às ${relogio(bot.gerado_em)}.`));
  const horas=bot.horas||[],rodadas=horas.reduce((a,h)=>a+h[1],0),publicadas=horas.reduce((a,h)=>a+h[2],0);
  lista.push(item('Nas últimas 24 horas',rodadas&&!publicadas?'atencao':'info',plural(publicadas,'publicação','publicações'),`Em ${plural(rodadas,'rodada','rodadas')}.`));
  if(bot.turno) {
    const nomes={manha:'manhã',tarde:'tarde',noite:'noite'},{feitas,cota,nome}=bot.turno;
    lista.push(item(`Ofertas da ${nomes[nome]||nome}`,'info',`${feitas} de ${cota}`,feitas>=cota?'Cota do turno completa: o bot só volta a postar ofertas no próximo.':'Limite de ofertas do turno.'));
  }
  return lista;
}

const FALHAS={bloqueio:'a loja recusou',conexao:'sem conexão',pagina_mudou:'página ou resposta diferente',erro:'erro da loja'};
export function dasLojas(bot,agora) {
  return (bot?.lojas||[]).map(loja=>{
    const falhas=Object.values(loja.falhas||{}).reduce((a,b)=>a+b,0),total=loja.leituras+falhas;
    const motivos=Object.entries(loja.falhas||{}).sort((a,b)=>b[1]-a[1]).map(([m,n])=>`${FALHAS[m]||m} (${n})`).join(', ');
    const semOfertas=loja.com_ofertas_em?agora-loja.com_ofertas_em:null,leituras=total?`${loja.leituras} de ${plural(total,'leitura certa','leituras certas')} em 24 h`:'Nenhuma leitura em 24 h';
    if(loja.fora_desde&&agora-loja.fora_desde>2*HORA) return item(loja.nome,'parado',`Fora do ar ${duracao(agora-loja.fora_desde)}`,`${leituras}. O bot tenta de novo a cada 30 minutos.`);
    if(semOfertas!==null&&semOfertas>12*HORA) return item(loja.nome,'atencao',`Sem ofertas boas ${duracao(semOfertas)}`,`${leituras}${motivos?`: ${motivos}`:''}.`);
    if(loja.fora_desde||(total>=4&&falhas>loja.leituras)) return item(loja.nome,'atencao','Falhando',`${leituras}: ${motivos||'fora do ar agora'}.`);
    return item(loja.nome,total?'ok':'info',total?'Funcionando':'Sem leitura',`${leituras}${motivos?`; falhas: ${motivos}`:''}.`);
  });
}

const CANAIS={'Instagram Stories':'Stories','Instagram Story':'Story com link','Instagram Top 5':'Top 5 no Instagram'};
export function dosCanais(bot,agora) {
  const limite=bot?.limite_falhas||3;
  return (bot?.canais||[]).map(canal=>{
    const nome=CANAIS[canal.nome]||canal.nome,total=canal.enviados+canal.falhas;
    const ultimo=canal.ultimo_em?`Último ${duracao(agora-canal.ultimo_em)}.`:'',erro=canal.erro?` Último erro: ${canal.erro}`:'';
    if(canal.seguidas>=limite) return item(nome,'parado',`${canal.seguidas} falhas seguidas`,`${ultimo}${erro}`.trim());
    if(!total) return item(nome,'info','Nada em 24 h','Sem publicação nas últimas 24 horas.');
    const ruim=canal.falhas>=3&&canal.falhas/total>.2;
    return item(nome,ruim?'atencao':'ok',plural(canal.enviados,'envio','envios'),`${ultimo}${canal.falhas?` ${plural(canal.falhas,'falha','falhas')} em 24 h.`:''}${ruim?erro:''}`.trim());
  });
}

// Limites por leitura: [atenção, parado]. A lista com mais de 3 h o bot ignora,
// e os cupons, com mais de 24 h.
const LEITURAS={
  lista:['Ofertas do Mercado Livre',45*MIN,3*HORA],cupons:['Cupons do Mercado Livre',6*HORA,24*HORA],
  monitor:['Preços do Mercado Livre',3*HORA,12*HORA],'amazon-lista':['Lista da Amazon',45*MIN,3*HORA],
  'amazon-busca':['Ofertas do dia da Amazon',45*MIN,3*HORA],
};
// Dois computadores com a extensão: quem lê agora e quem está de reserva. O
// leitor renova a vez a cada 2 min e perde depois de 10 (api/extensao-vez.js).
export function dosComputadores(computadores,agora) {
  return (computadores||[]).filter(c=>c.desde||agora-c.visto_em<24*HORA).map(c=>{
    const idade=agora-c.visto_em,ligado=idade<10*MIN;
    if(c.desde) return item(c.nome,ligado?'ok':'info',ligado?'Lendo as lojas':'Parou de ler',ligado?`Assumiu ${duracao(agora-c.desde)}.`:`Visto ${duracao(idade)}. Nenhum computador está lendo agora.`);
    return item(c.nome,'info',ligado?'De reserva':'Desligado',ligado?'Assume se o outro parar por 10 minutos.':`Visto ${duracao(idade)}.`);
  });
}

export function daExtensao(leituras,agora,computadores=[]) {
  const lista=Object.entries(LEITURAS).flatMap(([tipo,[nome,atencao,parado]])=>{
    const linha=(leituras||[]).find(l=>l.tipo===tipo);if(!linha) return [];
    const ok=Number(linha.ultimo_ok)||0,erroEm=Number(linha.ultimo_erro_em)||0,idade=agora-ok,errando=erroEm>ok;
    const estado=!ok||idade>parado?'parado':idade>atencao?'atencao':'ok';
    const detalhe=estado==='ok'?`Leu às ${relogio(ok)}.`:errando?`Último erro às ${relogio(erroEm)}: ${linha.ultimo_erro||'sem detalhe'}`:'Sem notícia: o computador pode ter dormido ou o navegador está fechado.';
    return [item(nome,estado,ok?`${estado==='ok'?'Leu':'Sem ler'} ${duracao(idade)}`:'Nunca leu',detalhe)];
  });
  return lista.length?[...dosComputadores(computadores,agora),...lista]:[item('Leituras','info','Sem dados','A extensão ainda não mandou nenhuma leitura.')];
}

export function doBanco(dados,agora) {
  const lista=[],hoje=new Date(agora*1000).toISOString().slice(0,10),uso=(dados.banco||[]).find(d=>d.dia===hoje);
  if(uso) {const pct=Math.round(100*uso.lidas/LIMITE_BANCO);
    lista.push(item('Leituras do banco hoje',pct>=90?'parado':pct>=70?'atencao':'ok',`${pct}% do limite`,`${(uso.lidas/1e6).toLocaleString('pt-BR',{maximumFractionDigits:1})} de 5 milhões, medido às ${relogio(uso.medido_em)}. Zera às 21h.${pct>=70?' Se estourar, o radar de cupons, os Stories e os alertas de preço param até lá.':''}`));}
  else lista.push(item('Leituras do banco hoje','info','Sem medição','Falta a chave de análise da Cloudflare no Worker do Telegram (CF_ANALYTICS_TOKEN).'));
  if(dados.monitor_em) {const idade=agora-dados.monitor_em;
    lista.push(item('Alertas de preço',idade>12*HORA?'parado':idade>5*HORA?'atencao':'ok',`Leitura ${duracao(idade)}`,idade>5*HORA?'O normal é a cada 2 horas. Enquanto isso, ninguém recebe aviso de preço.':'Lê os produtos monitorados a cada 2 horas.'));}
  if(dados.monitor_fila!==null&&dados.monitor_fila!==undefined) lista.push(item('Fila dos alertas','info',plural(dados.monitor_fila,'produto','produtos'),'Quedas de preço esperando a vez de sair no canal.'));
  const fila=dados.bot?.fila_bluesky;
  if(fila!==null&&fila!==undefined) lista.push(item('Fila do Bluesky','info',plural(fila,'oferta','ofertas'),'Guardadas para os horários fortes.'));
  for(const l of dados.bot?.listas||[]) lista.push(item(`Estoque da lista ${l.loja}`,l.ineditas<=5?'atencao':'info',plural(l.ineditas,'produto inédito','produtos inéditos'),`De ${l.total} na lista.${l.ineditas<=5?' Vale adicionar itens novos.':''}`));
  return lista;
}

export function daAgenda(bot,agora) {
  if(!bot) return [];
  const p=partes(agora),minuto=Number(p.hour)*60+Number(p.minute),mesmoDia=partes(bot.gerado_em).day===p.day;
  return (bot.agenda||[]).map(({hora,nome,feito})=>{
    const [h,m]=hora.split(':').map(Number),passou=minuto-(h*60+m),quando=`${h}h${m?String(m).padStart(2,'0'):''}`;
    if(feito&&mesmoDia) return item(nome,'ok','Feito',`Marcado para as ${quando}.`);
    if(passou<0) return item(nome,'info',`Às ${quando}`,'Ainda não chegou a hora.');
    if(passou<75) return item(nome,'info','Na próxima rodada',`Marcado para as ${quando}.`);
    return item(nome,'atencao','Não saiu',`Estava marcado para as ${quando}.`);
  });
}

const MOTIVOS={repetida:'Já postada',repescagem_sem_cliques:'Já postada e sem cliques',preco:'Preço fora da faixa',replica:'Parece réplica',vendas:'Poucas vendas',
  desconto_preferido:'Desconto abaixo do preferido',desconto:'Desconto baixo',semelhante:'Parecida com outra recente',mesmo_tipo:'Mesmo tipo de produto',avaliacao:'Nota baixa',
  limite_loja:'Vendedor já no limite do dia',desconto_inflado:'Desconto inflado',abaixo_normal:'Preço normal, sem queda',espere:'Está no "Espere um pouco"'};
export const motivos=bot=>(bot?.rejeicoes||[]).map(([motivo,total])=>({nome:MOTIVOS[motivo]||motivo.replaceAll('_',' '),total}));

// Frase do topo: o pior estado de todos e o que precisa de atenção.
export function geral(grupos) {
  const todos=Object.values(grupos).flat(),parados=todos.filter(i=>i.estado==='parado'),atencao=todos.filter(i=>i.estado==='atencao');
  const titulo=[parados.length&&plural(parados.length,'problema','problemas'),atencao.length&&plural(atencao.length,'ponto de atenção','pontos de atenção')].filter(Boolean).join(' e ');
  if(titulo) return {estado:parados.length?'parado':'atencao',titulo,itens:[...parados,...atencao]};
  return {estado:'ok',titulo:'Tudo funcionando',itens:[]};
}

export function avaliar(dados,agora=dados.agora) {
  return {bot:doBot(dados.bot,agora),agenda:daAgenda(dados.bot,agora),lojas:dasLojas(dados.bot,agora),canais:dosCanais(dados.bot,agora),
    extensao:daExtensao(dados.extensao,agora,dados.computadores),banco:doBanco(dados,agora)};
}
