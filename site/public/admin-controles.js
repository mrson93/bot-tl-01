import {byId,el} from './admin-painel-base.js?v=20261227-2';
import {dica,ERROS,HORAS,mostrar,mudancas,nomeDoDia,normalizar,pedido,problema,problemasGerais,somaDasLojas} from './admin-controles-contas.js?v=20261227-1';

let dados=null,valores={},enviando=false;
const atual=ajuste=>valores[ajuste.chave]??ajuste.valor;
const esperar=ms=>new Promise(pronto=>setTimeout(pronto,ms));

function mudar(ajuste,valor,linha) {
  const novo=normalizar(ajuste,valor);
  if(novo===ajuste.valor) delete valores[ajuste.chave];else valores[ajuste.chave]=novo;
  linha.classList.toggle('mudou',ajuste.chave in valores);
  const erro=ajuste.chave in valores?problema(ajuste,novo):'';
  linha.querySelector('.erro').textContent=erro;linha.classList.toggle('com-erro',Boolean(erro));
  resumo();
}

function opcoes(ajuste,linha,todas,rotulo) {
  const grupo=el('div','fichas');grupo.setAttribute('role','group');grupo.setAttribute('aria-label',ajuste.nome);
  const ligadas=new Set(atual(ajuste).split(',').filter(Boolean).map(Number));
  for(const opcao of todas) {
    const ficha=el('label','ficha'),caixa=el('input');caixa.type='checkbox';caixa.checked=ligadas.has(opcao);
    caixa.addEventListener('change',()=>{if(caixa.checked) ligadas.add(opcao);else ligadas.delete(opcao);mudar(ajuste,[...ligadas],linha);});
    ficha.append(caixa,el('span','',rotulo(opcao)));grupo.append(ficha);
  }
  return grupo;
}

function campo(ajuste,linha,id) {
  const {tipo}=ajuste;
  if(tipo==='hours') return opcoes(ajuste,linha,HORAS,h=>`${h}h`);
  if(tipo==='weekdays') return opcoes(ajuste,linha,[0,1,2,3,4,5,6],nomeDoDia);
  if(tipo==='boolean') {
    const caixa=el('input','chave');caixa.type='checkbox';caixa.id=id;caixa.setAttribute('role','switch');caixa.checked=atual(ajuste)==='true';
    caixa.addEventListener('change',()=>mudar(ajuste,caixa.checked,linha));return caixa;
  }
  const lista=tipo==='choice'?ajuste.opcoes:tipo==='startHour'?HORAS.filter(Boolean).map(String):tipo==='endHour'?HORAS.map(String):null;
  const entrada=el(lista?'select':'input');entrada.id=id;
  if(lista) for(const valor of lista) {const opcao=el('option','',mostrar(ajuste,valor));opcao.value=valor;entrada.append(opcao);}
  else {entrada.type='number';entrada.inputMode='decimal';entrada.step=tipo==='float'?'any':'1';if(ajuste.min!==undefined) entrada.min=ajuste.min;if(ajuste.max!==undefined) entrada.max=ajuste.max;}
  entrada.value=atual(ajuste);
  entrada.addEventListener(lista?'change':'input',()=>mudar(ajuste,entrada.value,linha));
  return entrada;
}

function linhaDoAjuste(ajuste) {
  const linha=el('li','controle'),id=`c-${ajuste.chave}`,topo=el('div','topo'),largo=['hours','weekdays'].includes(ajuste.tipo),nome=el(largo?'span':'label','nome',ajuste.nome);
  if(!largo) nome.htmlFor=id;
  const erro=el('p','erro');erro.setAttribute('role','alert');
  topo.append(nome);if(largo) linha.classList.add('largo');
  linha.append(topo,erro,el('p','detalhe',`${dica(ajuste)} Padrão: ${mostrar(ajuste,ajuste.padrao)}.`));
  topo.append(campo(ajuste,linha,id));
  linha.classList.toggle('mudou',ajuste.chave in valores);
  return linha;
}

function desenhar() {
  const {estado}=dados;
  byId('c-modo').replaceChildren(...estado.modo.opcoes.map(opcao=>{
    const botao=el('button','modo');botao.type='button';botao.setAttribute('role','radio');
    botao.setAttribute('aria-checked',String((valores.BOT_MODE??estado.modo.valor)===opcao.valor));
    botao.append(el('strong','',opcao.nome),el('span','',opcao.detalhe));
    botao.addEventListener('click',()=>{if(opcao.valor===estado.modo.valor) delete valores.BOT_MODE;else valores.BOT_MODE=opcao.valor;
      for(const outro of byId('c-modo').children) outro.setAttribute('aria-checked',String(outro===botao));resumo();});
    return botao;}));
  const abertas=new Set([...document.querySelectorAll('#c-categorias details[open]')].map(d=>d.dataset.id));
  byId('c-categorias').replaceChildren(...estado.categorias.map(categoria=>{
    const caixa=el('details','painel-cartao controle-categoria'),titulo=el('summary'),lista=el('ul','controle-lista');
    caixa.dataset.id=categoria.id;caixa.open=abertas.has(categoria.id);
    titulo.append(el('strong','',categoria.nome),el('span','',categoria.descricao));
    lista.append(...estado.ajustes.filter(a=>a.categoria===categoria.id).map(linhaDoAjuste));
    caixa.append(titulo,lista);
    if(categoria.id==='lojas') {const soma=el('p','painel-nota');soma.id='c-soma';caixa.append(soma);}
    return caixa;}));
  const quando=em=>em?new Date(em*1000).toLocaleString('pt-BR',{timeZone:'America/Sao_Paulo',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'}):'–';
  const historico=(estado.historico||[]).map(h=>{
    const linha=el('li'),texto=el('div'),topo=el('p');topo.append(el('span','nome',h.nome),el('strong','',`${h.de} → ${h.para}`));
    texto.append(topo,el('p','detalhe',`${quando(h.em)}, pelo ${h.via}.`));linha.append(texto);return linha;});
  byId('c-historico').replaceChildren(...(historico.length?historico:[el('li','painel-vazio','Nenhuma alteração registrada ainda.')]));
  byId('controles-login').hidden=dados.login.recente;
  byId('painel-situacao').textContent='Toque em uma categoria para ver os ajustes. Nada muda antes de você confirmar.';
  resumo();
}

function resumo() {
  const lista=mudancas(dados.estado,valores),soma=byId('c-soma');
  if(soma) soma.textContent=`Soma dos percentuais: ${somaDasLojas(dados.estado.ajustes,valores)}% (precisa dar 100%).`;
  byId('controles-barra').hidden=!lista.length;
  byId('controles-total').textContent=lista.length===1?'1 alteração':`${lista.length} alterações`;
}

function revisar() {
  const lista=mudancas(dados.estado,valores),erros=[...lista.filter(m=>m.erro).map(m=>`${m.nome}: ${m.erro}`),...problemasGerais(dados.estado,valores)];
  if(!dados.login.recente) erros.push(ERROS.login_antigo);
  byId('dialogo-lista').replaceChildren(...lista.map(m=>{const linha=el('li');linha.append(el('span','nome',m.nome),el('span','',`De ${m.de}`),el('strong','',`Para ${m.para}`));return linha;}));
  const pausa=lista.some(m=>m.chave==='BOT_MODE'&&m.depois==='pausado');
  byId('dialogo-aviso').textContent=erros.length?erros.join(' '):pausa?'O bot para de publicar até você escolher outro ritmo.':'Vale a partir da próxima rodada do bot.';
  byId('dialogo-aviso').className=erros.length?'erro':'';
  byId('dialogo-confirmar').disabled=Boolean(erros.length);byId('dialogo-confirmar').hidden=false;byId('dialogo-voltar').textContent='Voltar';
  byId('controles-dialogo').showModal();
}

async function buscar() {
  const resposta=await fetch('/api/admin/controles');
  if(!resposta.ok) throw new Error(resposta.status===503?ERROS.controles_indisponiveis:'Não consegui carregar os ajustes. Atualize a página; se pedir, entre de novo.');
  return resposta.json();
}

async function confirmar() {
  if(enviando) return;enviando=true;
  const aviso=byId('dialogo-aviso'),botao=byId('dialogo-confirmar'),voltar=byId('dialogo-voltar');
  botao.disabled=voltar.disabled=true;aviso.className='';aviso.textContent='Enviando…';
  try {
    const envio=await fetch('/api/admin/controles',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(pedido(mudancas(dados.estado,valores)))});
    const resposta=await envio.json().catch(()=>({}));
    if(!envio.ok) throw new Error(ERROS[resposta.error]||'O pedido não foi aceito. Atualize a página e tente de novo.');
    aviso.textContent='Pedido enviado. O bot confirma em até 1 minuto…';
    const limite=Date.now()+3*60_000;let fim=null;
    while(!fim&&Date.now()<limite) {
      await esperar(4000);
      const lido=await buscar().catch(()=>null);
      if(lido?.pedido?.id===resposta.id&&['feito','erro'].includes(lido.pedido.estado)) fim=lido;
    }
    if(!fim) throw new Error('O bot ainda não confirmou. Atualize a página daqui a pouco para ver se valeu, antes de tentar de novo.');
    dados=fim;
    if(fim.pedido.estado==='erro') {desenhar();throw new Error(fim.pedido.erro||'O ajuste não foi aplicado.');}
    valores={};desenhar();aviso.textContent='Pronto! Os ajustes já valem para a próxima rodada.';botao.hidden=true;
  } catch(erro) {aviso.className='erro';aviso.textContent=erro.message;botao.hidden=true;}
  finally {enviando=false;botao.disabled=voltar.disabled=false;voltar.textContent='Fechar';}
}

byId('controles-revisar').addEventListener('click',revisar);
byId('controles-descartar').addEventListener('click',()=>{valores={};desenhar();});
byId('dialogo-voltar').addEventListener('click',()=>byId('controles-dialogo').close());
byId('dialogo-confirmar').addEventListener('click',confirmar);
byId('controles-dialogo').addEventListener('cancel',evento=>{if(enviando) evento.preventDefault();});
addEventListener('beforeunload',evento=>{if(Object.keys(valores).length) evento.preventDefault();});

buscar().then(lido=>{
  dados=lido;
  if(!dados.estado) {byId('painel-situacao').textContent='Os ajustes ainda não chegaram do Worker. Atualize daqui a 5 minutos.';return;}
  byId('painel-conteudo').hidden=false;desenhar();
}).catch(erro=>{byId('painel-situacao').textContent=erro.message;});
