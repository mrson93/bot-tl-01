import assert from 'node:assert/strict';
import test from 'node:test';
import {limparStatus,onRequestGet,onRequestPost,resumir,verificacao} from '../functions/api/ml-status.js';

function fakeDb(){
  const sqls=[];
  return {sqls,prepare(sql){return {args:[],bind(...a){this.args=a;sqls.push([sql,a]);return this;},
    async run(){return {};},
    async all(){return {results:[{hora:1,ok:2,erros:0,verificacao:0},{hora:2,ok:0,erros:3,verificacao:2}]};},
    async first(){return {ultimo_ok:1_900_000_000};}};}};
}
const env=()=>({DB:fakeDb(),ML_LIST_TOKEN:'token-da-extensao-ml',PUBLISH_TOKEN:'token-do-bot'});
const req=(metodo,token,body,busca='')=>new Request(`https://canaltabarato.com.br/api/ml-status${busca}`,{method:metodo,
  headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});

test('status da extensão: só aceita tipos conhecidos e corta o erro',()=>{
  assert.deepEqual(limparStatus({tipo:'lista',ok:true,erro:'x'}),{tipo:'lista',ok:true,erro:''});
  assert.equal(limparStatus({tipo:'outro',ok:true}),null);
  assert.equal(limparStatus({tipo:'lista',ok:'sim'}),null);
  assert.equal(limparStatus({tipo:'monitor',ok:false,erro:'a'.repeat(500)}).erro.length,160);
  assert.ok(verificacao('O Mercado Livre pediu verificação.'));
  assert.ok(!verificacao('O site respondeu 500'));
});

test('status da extensão: grava o último ok, o erro e a contagem da hora',async()=>{
  const ambiente=env();
  assert.equal((await onRequestPost({request:req('POST','token-do-bot',{tipo:'lista',ok:true}),env:ambiente})).status,401);
  assert.equal((await onRequestPost({request:req('POST','token-da-extensao-ml',
    {tipo:'cupons',ok:false,erro:'O Mercado Livre pediu verificação.'}),env:ambiente})).status,200);
  const insercoes=ambiente.DB.sqls.filter(([sql])=>sql.startsWith('INSERT'));
  assert.match(insercoes[0][0],/ultimo_erro/);
  assert.deepEqual(insercoes[1][1].slice(1),[0,1,1]);   // hora: 0 ok, 1 erro, 1 verificação
});

test('status da extensão: o bot lê o resumo do período',async()=>{
  const ambiente=env();
  assert.equal((await onRequestGet({request:req('GET','token-da-extensao-ml',null,'?start=3600&end=14400'),env:ambiente})).status,401);
  assert.equal((await onRequestGet({request:req('GET','token-do-bot',null,'?start=1&end=999999999'),env:ambiente})).status,400);
  const lido=await (await onRequestGet({request:req('GET','token-do-bot',null,'?start=3600&end=14400'),env:ambiente})).json();
  assert.deepEqual(lido,{horas:3,horas_com_leitura:1,horas_sem_leitura:2,erros:3,verificacao:2,ultimo_ok:1_900_000_000});
  assert.equal(resumir([],0,86400).horas_sem_leitura,24);
});

test('extensão: manda só o tipo e o erro curto, sem token salvo não manda',async()=>{
  const {reportarStatus}=await import('../../extensao/mercadolivre/rotinas.js');
  const enviados=[];
  const fakeFetch=async(url,opcoes)=>{enviados.push([url,opcoes]);return {ok:true};};
  globalThis.chrome={storage:{local:{get:async()=>({tokenSite:'tok'})}}};
  await reportarStatus('lista',{ok:false,erro:'O Mercado Livre pediu verificação.',produtos:3},fakeFetch);
  assert.equal(enviados[0][0],'https://canaltabarato.com.br/api/ml-status');
  assert.deepEqual(JSON.parse(enviados[0][1].body),{tipo:'lista',ok:false,erro:'O Mercado Livre pediu verificação.'});
  globalThis.chrome={storage:{local:{get:async()=>({})}}};
  await reportarStatus('lista',{ok:true},fakeFetch);
  assert.equal(enviados.length,1);
  await reportarStatus('lista',{ok:true},async()=>{throw new Error('sem rede');});
  delete globalThis.chrome;
});
