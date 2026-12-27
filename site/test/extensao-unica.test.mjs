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
