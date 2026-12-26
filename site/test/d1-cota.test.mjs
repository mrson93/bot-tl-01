import assert from 'node:assert/strict';
import test from 'node:test';
import {cachedJson} from '../functions/_cache_json.js';
import {outrasLojasNoCatalogo} from '../functions/_compare_stores.js';

function fakeCache(){
  const store=new Map();
  return {store,async match(req){return store.get(req.url)?.clone();},async put(req,res){store.set(req.url,res);}};
}

test('cota do D1: o resultado fica no cache e a consulta roda uma vez só',async()=>{
  const cache=fakeCache();let consultas=0;
  const produzir=async()=>{consultas++;return [{value:'Loja X'}];};
  assert.deepEqual(await cachedJson('collection-values:shop',3600,produzir,cache),[{value:'Loja X'}]);
  assert.deepEqual(await cachedJson('collection-values:shop',3600,produzir,cache),[{value:'Loja X'}]);
  assert.equal(consultas,1);
  assert.match([...cache.store.values()][0].headers.get('Cache-Control'),/max-age=3600/);
  // Sem cache (teste local), consulta direto.
  assert.deepEqual(await cachedJson('x',60,async()=>5,null),5);
  // Cache que falha não derruba a página.
  const quebrado={async match(){throw new Error('x');},async put(){throw new Error('y');}};
  assert.equal(await cachedJson('x',60,async()=>7,quebrado),7);
});

test('cota do D1: "outras lojas" procura só na categoria da oferta',async()=>{
  const sqls=[];
  const env={DB:{prepare(sql){const reg=[sql,[]];sqls.push(reg);return {bind(...a){reg[1]=a;return this;},async all(){return {results:[]};}};}}};
  await outrasLojasNoCatalogo(env,{id:'shopee_1_2',source:'Shopee',price:100,category:'eletronicos',title:'Fone Bluetooth JBL Tune 520BT Preto'});
  assert.match(sqls[0][0],/WHERE category=\? AND availability/);
  assert.equal(sqls[0][1][0],'eletronicos');
  await outrasLojasNoCatalogo(env,{id:'shopee_1_2',source:'Shopee',price:100,category:'outros',title:'Fone Bluetooth JBL Tune 520BT Preto'});
  assert.doesNotMatch(sqls[1][0],/category=\?/);
});

test('cota do D1: páginas de produtos diferentes da mesma categoria dividem uma leitura só',async()=>{
  const cache=fakeCache(),antes=globalThis.caches;let consultas=0;
  Object.defineProperty(globalThis,'caches',{value:{default:cache},configurable:true,writable:true});
  try{
    const env={DB:{prepare(){return {bind(){return this;},async all(){consultas++;return {results:[
      {id:'mercadolivre_MLB1',title:'Fone JBL Tune 520BT Bluetooth Preto',price:179,source:'Mercado Livre',last_seen_at:Math.floor(Date.now()/1000)},
      {id:'shopee_9_9',title:'Fone JBL Tune 520BT Bluetooth',price:150,source:'Shopee'},
      {id:'amazon_B000000002',title:'Teclado Logitech K380 Bluetooth Cinza',price:210,source:'Amazon',last_seen_at:Math.floor(Date.now()/1000)}]};}};}}};
    const fone=await outrasLojasNoCatalogo(env,{id:'shopee_1_2',source:'Shopee',price:190,category:'eletronicos',title:'Fone Bluetooth JBL Tune 520BT'});
    assert.deepEqual(fone.map(x=>[x.loja,x.preco]),[['mercadolivre',179]]);   // a própria loja fica fora
    const teclado=await outrasLojasNoCatalogo(env,{id:'shopee_3_4',source:'Shopee',price:200,category:'eletronicos',title:'Teclado Logitech K380 Bluetooth'});
    assert.deepEqual(teclado.map(x=>x.loja),['amazon']);
    assert.equal(consultas,1);
  }finally{Object.defineProperty(globalThis,'caches',{value:antes,configurable:true,writable:true});}
});

test('lista de lojas: loja nova não vira "não encontrada" enquanto a lista de 24 h não renova',async()=>{
  const {collectionPage}=await import('../functions/_collection.js');
  const cache=fakeCache(),antes=globalThis.caches;
  await cache.put(new Request('https://cache.canaltabarato.internal/'+encodeURIComponent('collection-values:shop')),
    Response.json([{value:'Loja Velha'}]));
  Object.defineProperty(globalThis,'caches',{value:{default:cache},configurable:true,writable:true});
  let listas=0;
  try{
    const env={DB:{prepare(sql){return {bind(){return this;},async run(){return {};},async first(){return null;},
      async all(){if(sql.includes('SELECT DISTINCT shop value')){listas++;return {results:[{value:'Loja Velha'},{value:'Loja Nova'}]};}return {results:[]};}};}}};
    assert.equal((await collectionPage(env,'shop','loja-nova')).status,200);
    assert.equal((await collectionPage(env,'shop','loja-que-nao-existe')).status,404);
    assert.equal((await collectionPage(env,'shop','outra-que-nao-existe')).status,404);
    assert.equal(listas,1);
  }finally{Object.defineProperty(globalThis,'caches',{value:antes,configurable:true,writable:true});}
});
