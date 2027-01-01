import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {onRequestGet as cupom} from '../functions/cupom/[id].js';
import {onRequestGet as stats} from '../functions/api/stats.js';

const ler=c=>readFileSync(new URL(c,import.meta.url),'utf8');
const MIGRACAO='../migrations/0047_cupom_cliques.sql';

function banco(comTabela=true){
  const b=new DatabaseSync(':memory:');b.exec(ler('../schema.sql'));
  if(comTabela){b.exec(ler(MIGRACAO));b.exec(ler(MIGRACAO));}   // rodar duas vezes não quebra
  const colunas=b.prepare('PRAGMA table_info(coupons)').all();
  const dados={id:'radar_1',source:'Shopee',destination:'https://s.shopee.com.br/abc'};
  for(const c of colunas) if(c.notnull&&c.dflt_value===null&&!(c.name in dados)) dados[c.name]=/INT|REAL/.test(c.type)?0:'x';
  b.prepare(`INSERT INTO coupons(${Object.keys(dados)}) VALUES(${Object.keys(dados).map(()=>'?')})`).run(...Object.values(dados));
  const DB={prepare(sql){let args=[];const st=()=>b.prepare(sql);return {
      bind(...a){args=a;return this;},async all(){return {results:st().all(...args)};},async first(){return st().get(...args)??null;},
      async run(){const r=st().run(...args);return {meta:{changes:Number(r.changes)}};}};},
    async batch(l){const r=[];for(const s of l) r.push(await s.all());return r;}};
  const env={DB,ALLOWED_DESTINATION_HOSTS:'s.shopee.com.br',ABUSE_HASH_SECRET:'x'.repeat(40),PUBLISH_TOKEN:'t'};
  const clicar=async(c,ip,ua='Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1')=>{
    const espera=[];
    const r=await cupom({params:{id:'radar_1'},env,waitUntil:p=>espera.push(p),request:new Request(
      `https://canaltabarato.com.br/cupom/radar_1${c?`?c=${c}`:''}`,{headers:{'User-Agent':ua,'CF-Connecting-IP':ip,'CF-IPCountry':'BR'}})});
    await Promise.all(espera);
    return r;
  };
  const agora=Math.floor(Date.now()/1000);
  // Como o relatório: dias inteiros de Brasília.
  const inicio=Math.floor((agora-10800)/86400)*86400+10800;
  const ver=async(de=inicio,ate=inicio+86400)=>(await stats({env,request:new Request(
    `https://canaltabarato.com.br/api/stats?start=${de}&end=${ate}`,{headers:{Authorization:'Bearer t'}})})).json();
  return {b,clicar,ver,inicio};
}

test('clique no cupom guarda a rede de onde veio e continua no total do site',async()=>{
  const s=banco();
  for(const [c,ip] of [['x','1.1.1.1'],['x','1.1.1.2'],['bsky','1.1.1.3'],['','1.1.1.4'],['invalido','1.1.1.5']])
    assert.equal((await s.clicar(c,ip)).status,302);
  await s.clicar('x','1.1.1.1');                          // mesma pessoa em seguida: não conta de novo
  await s.clicar('x','1.1.1.9','Twitterbot/1.0');         // robô não conta
  const r=await s.ver();
  assert.deepEqual(r.coupon_clicks_by_channel,{bsky:1,site:2,x:2});
  assert.equal(r.total,5);
  assert.equal(r.by_source.Shopee,5);
  assert.deepEqual((await s.ver(s.inicio-86400,s.inicio)).coupon_clicks_by_channel,{});
  assert.deepEqual(s.b.prepare('SELECT DISTINCT cupom_id FROM cupom_cliques_diarios').all().map(l=>l.cupom_id),['radar_1']);
});

test('sem a tabela nova, o clique conta e o relatório abre',async()=>{
  const s=banco(false),aviso=console.warn;console.warn=()=>{};
  try{
    assert.equal((await s.clicar('x','1.1.1.1')).headers.get('Location'),'https://s.shopee.com.br/abc');
    const r=await s.ver();
    assert.equal(r.total,1);
    assert.deepEqual(r.coupon_clicks_by_channel,{});
  }finally{console.warn=aviso;}
});
