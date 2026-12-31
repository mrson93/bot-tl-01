import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,existsSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {ALARMES,ROTINAS,garantirAgendamento} from '../../extensao/fundo.js';
import {CAMPANHA_ATE,comAbaDoMl,baixarNaAba} from '../../extensao/mercadolivre/rotinas.js';
import {baixar} from '../../extensao/amazon/rotinas.js';
import {extensaoAutorizada} from '../functions/_lib.js';
import {onRequestPost as statusPost,onRequestGet as statusGet} from '../functions/api/ml-status.js';

const pasta=new URL('../../extensao/',import.meta.url);
const ler=nome=>readFileSync(new URL(nome,pasta),'utf8');

function chromeFalso(){
  const alarmes=new Map(),abas=[],removidas=[],local={};
  let proximo=1;
  globalThis.chrome={
    alarms:{async get(nome){return alarmes.get(nome);},create(nome,info){alarmes.set(nome,info);},async clear(nome){alarmes.delete(nome);}},
    tabs:{async query(){return [];},async get(id){const a=abas.find(x=>x.id===id&&!removidas.includes(id));if(!a)throw new Error('No tab');return a;},async create(info){const aba={id:proximo++,...info};abas.push(aba);setTimeout(()=>ouvintes.forEach(f=>f(aba.id,{status:'complete'})),0);return aba;},
      async remove(id){removidas.push(id);},onUpdated:{addListener(f){ouvintes.add(f);},removeListener(f){ouvintes.delete(f);}}},
    windows:{async get(id){return {id,state:'normal',focused:true};}},   // sem create: a guia abre na sua janela
    storage:{local:{async get(){return {...local};},async set(v){Object.assign(local,v);}},sync:{async get(){return {};}}},
  };
  const ouvintes=new Set();
  return {alarmes,abas,removidas};
}

test('extensão única: o manifesto aponta para arquivos que existem e cobre as duas lojas',()=>{
  const manifesto=JSON.parse(ler('manifest.json'));
  assert.equal(manifesto.manifest_version,3);
  for(const host of ['https://www.mercadolivre.com.br/*','https://www.amazon.com.br/*','https://canaltabarato.com.br/*'])assert.ok(manifesto.host_permissions.includes(host),host);
  const arquivos=[manifesto.background.service_worker,manifesto.action.default_popup,manifesto.options_page,
    ...manifesto.content_scripts.flatMap(c=>[...c.js,...(c.css||[])]),...Object.values(manifesto.icons)];
  for(const arquivo of arquivos)assert.ok(existsSync(new URL(arquivo,pasta)),arquivo);
});

test('extensão única: todo alarme tem rotina, e os botões da janela chamam rotinas que existem',()=>{
  assert.deepEqual(Object.keys(ALARMES).sort(),['buscar-ofertas','conferir-precos','enviar-campanha','enviar-cupons','enviar-lista','enviar-mais-vendidos','enviar-monitor','produto-do-painel','reler-antigas']);
  for(const nome of Object.keys(ALARMES))assert.equal(typeof ROTINAS[nome],'function',nome);
  const janela=ler('janela.js');
  const tipos=[...janela.matchAll(/^\s*\["([a-z-]+)",/gm)].map(m=>m[1]);
  assert.equal(tipos.length,10);
  for(const tipo of tipos)assert.ok(ROTINAS[tipo],tipo);
  assert.match(janela,/sendMessage\(\{ tipo: "conferir-token" \}\)/);
});

test('extensão única: cada rotina guarda o resultado numa chave própria (sem colisão entre lojas)',()=>{
  const chaves=[...ler('mercadolivre/rotinas.js').matchAll(/registrar\("(\w+)"/g),...ler('amazon/rotinas.js').matchAll(/registrar\("(\w+)"/g)].map(m=>m[1]);
  assert.equal(chaves.length,7);
  assert.equal(new Set(chaves).size,chaves.length);
  const travas=[...ler('mercadolivre/rotinas.js').matchAll(/comTrava\("(\w+)"/g),...ler('amazon/rotinas.js').matchAll(/comTrava\("(\w+)"/g)].map(m=>m[1]);
  // Só a busca da Amazon e o botão da reserva dividem a trava (leem as mesmas páginas).
  assert.deepEqual(travas.filter((t,i)=>travas.indexOf(t)!==i),['buscaAmazonDesde']);
});

test('extensão única: agenda o que falta, não mexe no que existe e para a campanha no fim',async()=>{
  const {alarmes}=chromeFalso();
  alarmes.set('enviar-lista',{original:true});
  await garantirAgendamento(CAMPANHA_ATE-1);
  assert.equal(alarmes.size,9);
  assert.deepEqual(alarmes.get('enviar-lista'),{original:true});
  assert.deepEqual(alarmes.get('enviar-mais-vendidos'),{delayInMinutes:1,periodInMinutes:25});
  alarmes.clear();
  await garantirAgendamento(CAMPANHA_ATE);
  assert.equal(alarmes.has('enviar-campanha'),false);
  assert.equal(alarmes.size,8);
});

test('extensão única: alarme com intervalo antigo é recriado (busca da Amazon de 60 para 20 min)',async()=>{
  const {alarmes}=chromeFalso();
  alarmes.set('buscar-ofertas',{periodInMinutes:60});
  alarmes.set('enviar-lista',{periodInMinutes:30,original:true});
  await garantirAgendamento(CAMPANHA_ATE-1);
  assert.deepEqual(alarmes.get('buscar-ofertas'),{delayInMinutes:3,periodInMinutes:20});
  assert.deepEqual(alarmes.get('enviar-lista'),{periodInMinutes:30,original:true});
});

test('extensão única: rotinas do Mercado Livre ao mesmo tempo dividem uma aba de segundo plano',async()=>{
  const {abas,removidas}=chromeFalso();
  const espera=ms=>new Promise(r=>setTimeout(r,ms));
  const usadas=await Promise.all([comAbaDoMl(async aba=>{await espera(20);return aba.id;}),comAbaDoMl(async aba=>{await espera(5);return aba.id;})]);
  assert.deepEqual(usadas,[1,1]);
  assert.equal(abas.length,1);
  assert.deepEqual(removidas,[1]);
  await comAbaDoMl(async()=>{});
  assert.equal(abas.length,2);
});

test('token único: qualquer um dos dois segredos vale nos endereços da extensão',async()=>{
  const env={ML_LIST_TOKEN:'token-ml-0123456789',AMAZON_LIST_TOKEN:'token-amz-0123456789'};
  const pedido=t=>new Request('https://s/',{headers:{Authorization:`Bearer ${t}`}});
  assert.equal(await extensaoAutorizada(pedido('token-ml-0123456789'),env),true);
  assert.equal(await extensaoAutorizada(pedido('token-amz-0123456789'),env),true);
  assert.equal(await extensaoAutorizada(pedido('outro-token-qualquer'),env),false);
  assert.equal(await extensaoAutorizada(pedido('token-ml-0123456789'),{AMAZON_LIST_TOKEN:'token-amz-0123456789'}),false);
});

test('status da Amazon: guardado por tipo, fora da conta de horas do Mercado Livre',async()=>{
  const banco=new DatabaseSync(':memory:');
  const DB={prepare(sql){let a=[];return {bind(...x){a=x;return this;},async run(){banco.prepare(sql).run(...a);return {};},
    async first(){return banco.prepare(sql).get(...a)??null;},async all(){return {results:banco.prepare(sql).all(...a)};}};}};
  const env={DB,AMAZON_LIST_TOKEN:'token-amz-0123456789',PUBLISH_TOKEN:'bot'};
  const post=corpo=>new Request('https://s/api/ml-status',{method:'POST',headers:{Authorization:'Bearer token-amz-0123456789','Content-Type':'application/json'},body:JSON.stringify(corpo)});
  assert.equal((await statusPost({request:post({tipo:'amazon-lista',ok:true}),env})).status,200);
  assert.equal((await statusPost({request:post({tipo:'amazon-busca',ok:false,erro:'A Amazon respondeu 503'}),env})).status,200);
  assert.equal(banco.prepare('SELECT COUNT(*) n FROM ml_status').get().n,2);
  assert.equal(banco.prepare('SELECT COUNT(*) n FROM ml_status_hora').get().n,0);
  const agora=Math.floor(Date.now()/1000);
  const r=await statusGet({request:new Request(`https://s/api/ml-status?start=${agora-3600}&end=${agora+60}`,{headers:{Authorization:'Bearer bot'}}),env});
  assert.equal((await r.json()).ultimo_ok,null);
});

test('conferir o token fala só com o site: aceito, recusado ou sem token',async()=>{
  const {conferirToken}=await import('../../extensao/comum.js');
  const local={};
  globalThis.chrome={storage:{local:{async get(){return {...local};}}}};
  assert.deepEqual(await conferirToken(async()=>assert.fail('sem token não chama o site')),{ok:false,erro:'Falta salvar o token do site.'});
  local.tokenSite='token-0123456789abcdef';
  let pedido;
  assert.deepEqual(await conferirToken(async(url,init)=>{pedido={url,init};return new Response('{}',{status:200});}),{ok:true});
  assert.equal(pedido.url,'https://canaltabarato.com.br/api/ml-monitor');
  assert.equal(pedido.init.headers.Authorization,'Bearer token-0123456789abcdef');
  assert.equal((await conferirToken(async()=>new Response('',{status:401}))).erro,'O site recusou o token.');
});

test('2.0.2: página da Amazon que não responde vira erro em vez de travar a rotina',async()=>{
  const pendurado=(url,{signal})=>new Promise((_,falha)=>signal.addEventListener('abort',()=>falha(new Error('AbortError'))));
  await assert.rejects(baixar('https://www.amazon.com.br/x',pendurado,20),/A Amazon não respondeu em 0 s/);
  const ok=async()=>({ok:true,text:async()=>'<html>'});
  assert.equal(await baixar('https://www.amazon.com.br/x',ok,20),'<html>');
  await assert.rejects(baixar('https://www.amazon.com.br/x',async()=>({ok:false,status:503}),20),/A Amazon respondeu 503/);
});

test('2.0.2: falha de rede no Mercado Livre tenta de novo na mesma aba e mostra o motivo',async()=>{
  chromeFalso();
  const respostas=[[{result:{erro:'Failed to fetch'}}],[{result:{html:'ok',url:'https://www.mercadolivre.com.br/',status:200}}]];
  let chamadas=0;
  globalThis.chrome.scripting={async executeScript(){chamadas+=1;return respostas.shift()||[{result:{erro:'Failed to fetch'}}];}};
  const pagina=await baixarNaAba({id:7},'https://www.mercadolivre.com.br/');
  assert.equal(pagina.html,'ok');
  assert.equal(chamadas,2);
  await assert.rejects(baixarNaAba({id:7},'https://www.mercadolivre.com.br/'),/Falha de rede ao ler o Mercado Livre \(Failed to fetch\)/);
});

test('2.3.2: guia esquecida é fechada; as suas e a que você está usando ficam',async()=>{
  const {abrirGuia,fecharGuia,GUIA_ESQUECIDA_MS}=await import('../../extensao/comum.js');
  // Outra cópia do módulo = extensão reiniciada (a lista "em uso" some).
  const {fecharEsquecidas}=await import('../../extensao/comum.js?reiniciada');
  const {abas,removidas}=chromeFalso();
  const ML='https://www.mercadolivre.com.br/',AMZ='https://www.amazon.com.br/deals';
  const depois=()=>Date.now()+GUIA_ESQUECIDA_MS+1000;
  await Promise.all([abrirGuia(ML),abrirGuia(AMZ),abrirGuia(AMZ),abrirGuia(AMZ)]);
  abas.push({id:50,url:AMZ,active:false});            // aberta por você: nunca anotada
  await fecharGuia(1);
  assert.equal(await fecharEsquecidas(),0);           // ainda pode estar lendo
  abas[2].active=true;                                // você passou a usar
  abas[3].url='https://outro-site.com/';              // número reaproveitado por outra guia
  assert.equal(await fecharEsquecidas(depois()),1);
  assert.deepEqual(removidas,[1,2]);
  assert.equal(await fecharEsquecidas(depois()),0);
});

test('2.3.2: aba do Mercado Livre que sobrou é reaproveitada e depois fechada; a sua não',async()=>{
  const {abrirGuia}=await import('../../extensao/comum.js');
  const {abas,removidas}=chromeFalso();
  const ML='https://www.mercadolivre.com.br/';
  const sobrou=await abrirGuia(ML);
  globalThis.chrome.tabs.query=async()=>[{...sobrou,status:'complete'}];
  assert.equal(await comAbaDoMl(async aba=>aba.id),sobrou.id);
  assert.deepEqual(removidas,[sobrou.id]);
  globalThis.chrome.tabs.query=async()=>[{id:77,url:ML,active:false,status:'complete'}];
  assert.equal(await comAbaDoMl(async aba=>aba.id),77);
  assert.deepEqual(removidas,[sobrou.id]);
  assert.equal(abas.length,1);
});

test('2.3.3: Mac dorme no meio da leitura e a guia em uso não é fechada ao acordar',async()=>{
  const {fecharEsquecidas,GUIA_ESQUECIDA_MS}=await import('../../extensao/comum.js');
  const {fecharEsquecidas:aposReiniciar}=await import('../../extensao/comum.js?reiniciada2');
  const {abas,removidas}=chromeFalso();
  const tresHoras=Date.now()+3*3600*1000;
  await comAbaDoMl(async()=>{
    assert.equal(await fecharEsquecidas(tresHoras),0);
    assert.deepEqual(removidas,[]);
  });
  assert.deepEqual(removidas,[abas[0].id]);           // fechada só no fim da leitura
  const {abrirGuia}=await import('../../extensao/comum.js');
  const sobrou=await abrirGuia('https://www.mercadolivre.com.br/');
  globalThis.chrome.tabs.query=async()=>[{...sobrou,status:'complete'}];
  await comAbaDoMl(async()=>{assert.equal(await fecharEsquecidas(tresHoras),0);});   // reaproveitada também
  await abrirGuia('https://www.amazon.com.br/deals');
  assert.equal(await fecharEsquecidas(Date.now()+GUIA_ESQUECIDA_MS+1),0);
  assert.equal(await aposReiniciar(Date.now()+GUIA_ESQUECIDA_MS+1000),1);
});

test('2.4.0: encher reserva lê todas as páginas, tolera falha e para se a Amazon não abre',async()=>{
  const {encherReserva,RESERVA_LIMITE_MS}=await import('../../extensao/amazon/rotinas.js');
  const {PAGINAS_OFERTAS}=await import('../../extensao/amazon/escolha.js');
  chromeFalso();
  globalThis.chrome.storage.sync.set=async()=>{};
  const fetchReal=globalThis.fetch;
  globalThis.fetch=async()=>new Response('{}',{status:200});
  try{
    let n=0;
    const comFalha=async()=>(++n===3?{ok:false,erro:'x'}:{ok:true,enviadas:10});
    const r=await encherReserva(comFalha,0);
    assert.equal(n,PAGINAS_OFERTAS.length);
    assert.deepEqual([r.ok,r.paginas,r.total,r.enviadas],[true,11,12,110]);
    n=0;
    const fora=await encherReserva(async()=>{n+=1;return {ok:false,erro:'A página de ofertas não carregou.'};},0);
    assert.equal(n,3);
    assert.deepEqual([fora.ok,fora.erro],[false,'A página de ofertas não carregou.']);
    // Para antes do limite de 5 min do Chrome; o próximo clique continua.
    let relogio=0;
    const lenta=await encherReserva(async()=>{relogio+=RESERVA_LIMITE_MS/4;return {ok:true,enviadas:1};},0,()=>relogio);
    assert.equal(lenta.paginas,4);
    const {ROTINAS:JANELA}=await import('../../extensao/amazon/rotinas.js');
    assert.equal(typeof JANELA['encher-reserva'],'function');
  }finally{globalThis.fetch=fetchReal;}
});

// Navegador com janelas: a 1 é a sua, com uma guia; as do bot são criadas depois.
function chromeComJanelas({nasce='minimized'}={}){
  const janelas=new Map([[1,{id:1,state:'normal',focused:true}]]),abas=[{id:1,windowId:1,url:'https://exemplo.com/',active:true}],local={};
  let aba=2,janela=2;
  const achar=id=>abas.find(x=>x.id===id);
  const c={
    runtime:{getURL:nome=>`chrome-extension://bot/${nome}`},
    windows:{
      async create({url,state,focused}){assert.equal(state,'minimized');assert.equal(focused,false);const j={id:janela++,state:nasce,focused:false};janelas.set(j.id,j);abas.push({id:aba++,windowId:j.id,url,active:true});return {...j};},
      async get(id,{populate}={}){if(!janelas.has(id))throw new Error('No window');return {...janelas.get(id),...(populate?{tabs:abas.filter(x=>x.windowId===id).map(({id})=>({id}))}:{})};},
      async remove(id){for(const x of abas.filter(y=>y.windowId===id))abas.splice(abas.indexOf(x),1);janelas.delete(id);},
      async update(id,info){if(!janelas.has(id))throw new Error('No window');Object.assign(janelas.get(id),info);},
    },
    tabs:{
      async query({url,windowId}){return abas.filter(x=>(!url||x.url===url)&&(!windowId||x.windowId===windowId)).map(x=>({...x}));},
      async get(id){if(!achar(id))throw new Error('No tab');return {...achar(id)};},
      async create({url,active,windowId=1}){if(!janelas.has(windowId))throw new Error('No window');const nova={id:aba++,windowId,url,active};abas.push(nova);return {...nova};},
      async remove(id){const x=achar(id);abas.splice(abas.indexOf(x),1);const resto=abas.filter(y=>y.windowId===x.windowId);if(!resto.length)janelas.delete(x.windowId);else if(x.active)resto[0].active=true;},
    },
    storage:{local:{async get(){return {...local};},async set(v){Object.assign(local,v);}}},
  };
  globalThis.chrome=c;
  const fixas=()=>abas.filter(x=>x.url.endsWith('/trabalho.html'));
  return {c,janelas,abas,fixas,fecharJanela(id){for(const x of abas.filter(y=>y.windowId===id))abas.splice(abas.indexOf(x),1);janelas.delete(id);}};
}
const ML_INICIO='https://www.mercadolivre.com.br/',AMZ_OFERTAS='https://www.amazon.com.br/deals';

test('2.10.0: as guias abrem numa janela só do bot, minimizada, e nunca na sua',async()=>{
  const {abrirGuia,fecharGuia,PAGINA_JANELA}=await import('../../extensao/comum.js?janela1');
  assert.ok(existsSync(new URL(PAGINA_JANELA,pasta)));
  assert.ok(existsSync(new URL('trabalho.js',pasta)));
  const n=chromeComJanelas();
  const guias=await Promise.all([abrirGuia(ML_INICIO),abrirGuia(AMZ_OFERTAS),abrirGuia(AMZ_OFERTAS)]);   // juntas: uma janela só
  assert.deepEqual(guias.map(g=>[g.windowId,g.active]),[[2,false],[2,false],[2,false]]);
  assert.equal(n.janelas.size,2);
  assert.equal(n.janelas.get(2).state,'minimized');
  for(const g of guias)await fecharGuia(g.id);
  assert.equal(n.fixas().length,1);                    // a página fixa segura a janela aberta
  assert.equal((await abrirGuia(ML_INICIO)).windowId,2);
  assert.equal(n.janelas.size,2);
  assert.equal(n.abas.filter(x=>x.windowId===1).length,1);
});

test('2.10.0: janela que nasce ou volta aberta é minimizada, menos se você estiver nela',async()=>{
  const {abrirGuia}=await import('../../extensao/comum.js?janela2');
  const n=chromeComJanelas({nasce:'normal'});
  await abrirGuia(ML_INICIO);
  assert.equal(n.janelas.get(2).state,'minimized');
  Object.assign(n.janelas.get(2),{state:'normal',focused:true});
  await abrirGuia(ML_INICIO);
  assert.equal(n.janelas.get(2).state,'normal');
  n.janelas.get(2).focused=false;
  await abrirGuia(ML_INICIO);
  assert.equal(n.janelas.get(2).state,'minimized');
});

test('2.10.0: janela fechada volta na leitura seguinte; com guia sua dentro, vira sua',async()=>{
  const {abrirGuia,fecharGuia}=await import('../../extensao/comum.js?janela3');
  const n=chromeComJanelas();
  await fecharGuia((await abrirGuia(ML_INICIO)).id);
  n.fecharJanela(2);
  await fecharGuia((await abrirGuia(ML_INICIO)).id);
  assert.deepEqual([...n.janelas.keys()],[1,3]);
  n.abas.push({id:90,windowId:3,url:'https://exemplo.com/link',active:false});
  n.janelas.get(3).state='normal';
  assert.equal((await abrirGuia(ML_INICIO)).windowId,4);
  assert.deepEqual(n.abas.filter(x=>x.windowId===3).map(x=>x.id),[90]);   // a sua guia fica
  assert.equal(n.janelas.get(3).state,'normal');
  assert.equal(n.fixas().length,1);
});

test('2.10.0: sem conseguir a janela do bot, a guia abre em segundo plano na sua',async()=>{
  const {abrirGuia}=await import('../../extensao/comum.js?janela4');
  const n=chromeComJanelas();
  n.c.windows.create=async()=>{throw new Error('sem janela');};
  const guia=await abrirGuia(ML_INICIO);
  assert.deepEqual([guia.windowId,guia.active],[1,false]);
  assert.equal(n.janelas.size,1);
});

test('2.10.0: guia que sobrou como a ativa da janela minimizada também é fechada',async()=>{
  const {abrirGuia,GUIA_ESQUECIDA_MS}=await import('../../extensao/comum.js?janela5');
  const {fecharEsquecidas}=await import('../../extensao/comum.js?janela5reiniciada');
  const n=chromeComJanelas();
  const guia=await abrirGuia(ML_INICIO);
  await n.c.tabs.remove(n.fixas()[0].id);              // extensão recarregada: a página fixa some
  assert.equal((await n.c.tabs.get(guia.id)).active,true);
  assert.equal(await fecharEsquecidas(Date.now()+GUIA_ESQUECIDA_MS+1000),1);
  assert.deepEqual([...n.janelas.keys()],[1]);
});

test('2.11.0: acabou a leitura, a janela do bot fecha inteira; com leitura em andamento, não',async t=>{
  t.mock.timers.enable({apis:['setTimeout']});
  const passar=async ms=>{t.mock.timers.tick(ms);for(let i=0;i<30;i++)await Promise.resolve();};
  const {abrirGuia,fecharGuia,fecharJanelaParada,ESPERA_FECHAR_MS}=await import('../../extensao/comum.js?janela6');
  assert.ok(ESPERA_FECHAR_MS<30000);                   // o navegador suspende a extensão parada aos 30 s
  const n=chromeComJanelas();
  const [a,b]=await Promise.all([abrirGuia(ML_INICIO),abrirGuia(AMZ_OFERTAS)]);
  await fecharGuia(a.id);await passar(ESPERA_FECHAR_MS+1);
  assert.equal(await fecharJanelaParada(),false);
  assert.equal(n.janelas.size,2);                      // a outra guia ainda está sendo lida
  await fecharGuia(b.id);await passar(ESPERA_FECHAR_MS-1000);
  const c=await abrirGuia(ML_INICIO);                  // leitura em seguida usa a mesma janela
  assert.equal(c.windowId,2);await passar(ESPERA_FECHAR_MS+1);
  assert.equal(n.janelas.size,2);
  await fecharGuia(c.id);await passar(ESPERA_FECHAR_MS+1);
  assert.deepEqual([...n.janelas.keys()],[1]);         // só a sua
  assert.deepEqual(n.abas.map(x=>x.id),[1]);
});

test('2.11.0: a janela em que você está e a guia sua não são fechadas',async()=>{
  const {abrirGuia,fecharGuia,fecharJanelaParada}=await import('../../extensao/comum.js?janela7');
  const n=chromeComJanelas();
  await fecharGuia((await abrirGuia(ML_INICIO)).id);
  Object.assign(n.janelas.get(2),{state:'normal',focused:true});
  assert.equal(await fecharJanelaParada(),false);
  n.janelas.get(2).focused=false;
  n.abas.push({id:90,windowId:2,url:'https://exemplo.com/link',active:false});
  assert.equal(await fecharJanelaParada(),true);       // sai só a página fixa
  assert.deepEqual(n.abas.map(x=>x.id),[1,90]);
  assert.equal(await fecharJanelaParada(),false);
  // Guia de uma leitura interrompida: espera os 10 min de fecharEsquecidas.
  const outra=await import('../../extensao/comum.js?janela7reiniciada');
  const guia=await abrirGuia(AMZ_OFERTAS);
  assert.equal(await outra.fecharJanelaParada(),false);
  assert.equal(await outra.fecharEsquecidas(Date.now()+outra.GUIA_ESQUECIDA_MS+1000),1);
  assert.equal(await outra.fecharJanelaParada(),true);
  assert.deepEqual([...n.janelas.keys()],[1,2]);
  assert.ok(guia.windowId===3);
});

test('2.11.0: recarregar a extensão não deixa guia em branco minimizada',async()=>{
  const {abrirGuia,fecharGuia,fecharSobraDaRecarga}=await import('../../extensao/comum.js?janela8');
  const n=chromeComJanelas(),recarregar=()=>{n.fixas()[0].url='chrome://newtab/';};   // é o que o navegador faz
  assert.equal(await fecharSobraDaRecarga(),false);
  await fecharGuia((await abrirGuia(ML_INICIO)).id);
  assert.equal(await fecharSobraDaRecarga(),false);    // a página fixa ainda está lá
  recarregar();
  assert.equal(await fecharSobraDaRecarga(),true);
  assert.deepEqual([...n.janelas.keys()],[1]);
  assert.equal(await fecharSobraDaRecarga(),false);
  for(const mudar of [()=>{n.janelas.get(3).state='normal';},()=>{n.abas.push({id:91,windowId:4,url:'https://exemplo.com/',active:false});}]){
    await fecharGuia((await abrirGuia(ML_INICIO)).id);recarregar();mudar();
    assert.equal(await fecharSobraDaRecarga(),false);  // você abriu a janela ou pôs guia nela: é sua
  }
  assert.deepEqual([...n.janelas.keys()],[1,3,4]);
});

test('2.10.0: Brave reabre a janela do bot e a página fixa a minimiza; com guia sua, não',async()=>{
  const abrirPagina=async(estado,guias)=>{
    const feitas=[],botoes={};
    globalThis.document={getElementById:id=>({addEventListener:(_,f)=>{botoes[id]=f;}})};
    globalThis.chrome={windows:{async getCurrent(){return {id:7,state:estado,tabs:Array(guias).fill({})};},async update(id,info){feitas.push([id,info.state]);},async create(info){feitas.push(['nova',info.focused]);}}};
    new Function(ler('trabalho.js'))();
    await new Promise(r=>setTimeout(r,5));
    return {feitas,botoes};
  };
  assert.deepEqual((await abrirPagina('normal',1)).feitas,[[7,'minimized']]);
  assert.deepEqual((await abrirPagina('normal',2)).feitas,[]);
  const {feitas,botoes}=await abrirPagina('minimized',1);
  assert.deepEqual(feitas,[]);
  await botoes.nova();
  assert.deepEqual(feitas,[[7,'minimized'],['nova',true]]);
  delete globalThis.document;
});
