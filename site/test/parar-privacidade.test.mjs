import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {handleUpdate} from '../functions/_telegram_alerts.js';
import {handleGroupMessage} from '../functions/_groups.js';
import {apagarPessoa} from '../functions/_price_alerts.js';

// Banco SQLite de verdade, com as tabelas do projeto, para conferir o que sobra.
function banco(ids) {
  const db=new DatabaseSync(':memory:');
  const sql=nome=>readFileSync(new URL(`../migrations/${nome}`,import.meta.url),'utf8');
  db.exec('CREATE TABLE monitor_produtos(id INTEGER PRIMARY KEY)');
  for(const nome of ['0019_alertas_telegram.sql','0023_alertas_preco.sql','0025_alertas_completos.sql','0026_resumo_semanal.sql','0030_indicacao.sql']) db.exec(sql(nome));
  db.exec('PRAGMA foreign_keys=OFF');
  for(const id of ids){
    db.prepare("INSERT INTO alert_subscriptions(chat_id,keyword,created_at) VALUES(?,'fone',1)").run(id);
    db.prepare("INSERT INTO alert_deliveries(chat_id,offer_id,sent_at) VALUES(?,'o1',1)").run(id);
    db.prepare('INSERT INTO alerta_precos(chat_id,produto_id,criado_em,expira_em) VALUES(?,1,1,2)').run(id);
    db.prepare('INSERT INTO alerta_pessoas(chat_id) VALUES(?)').run(id);
    db.prepare("INSERT INTO alerta_avisos(alerta_id,chat_id,produto_id,motivo,preco,enviado_em) VALUES(1,?,1,'alvo',10,1)").run(id);
  }
  const DB={
    prepare(texto){const s=db.prepare(texto);return {args:[],bind(...a){this.args=a;return this;},
      async run(){return {meta:s.run(...this.args)};},async first(){return s.get(...this.args)||null;},
      async all(){return {results:s.all(...this.args)};}};},
    async batch(lista){for(const s of lista) await s.run();return [];},
  };
  const linhas=(tabela,id)=>db.prepare(`SELECT COUNT(*) n FROM ${tabela} WHERE chat_id=?`).get(id).n;
  return {DB,linhas,db};
}
const TABELAS=['alert_subscriptions','alert_deliveries','alerta_precos','alerta_pessoas','alerta_avisos'];
const contar=(b,id,tabelas=TABELAS)=>Object.fromEntries(tabelas.map(t=>[t,b.linhas(t,id)]));
const todas=(n,tabelas=TABELAS)=>Object.fromEntries(tabelas.map(t=>[t,n]));

test('/parar apaga tudo da pessoa, inclusive os avisos já enviados, e não toca nas outras',async()=>{
  const b=banco(['123','456']);
  assert.match(await handleUpdate({DB:b.DB},{message:{chat:{id:123,type:'private'},text:'/parar'}}),/histórico de avisos foram apagados/);
  assert.deepEqual(contar(b,'123'),todas(0));
  assert.deepEqual(contar(b,'456'),todas(1));
});

test('quem sai não continua anotado como quem indicou um amigo',async()=>{
  const b=banco(['123','456']);
  b.db.prepare("UPDATE alerta_pessoas SET indicado_por='123' WHERE chat_id='456'").run();
  await handleUpdate({DB:b.DB},{message:{chat:{id:123,type:'private'},text:'/parar'}});
  assert.equal(b.db.prepare("SELECT indicado_por FROM alerta_pessoas WHERE chat_id='456'").get().indicado_por,null);
});

test('quem bloqueia o bot também tem os avisos apagados',async()=>{
  const b=banco(['123','456']);
  await apagarPessoa({DB:b.DB},'123');
  assert.deepEqual(contar(b,'123'),todas(0));
  assert.deepEqual(contar(b,'456'),todas(1));
});

test('/parar no grupo apaga os avisos do grupo',async()=>{
  const GRUPO='-1001234567890',b=banco([GRUPO,'456']);
  const fetcher=async()=>Response.json({ok:true,result:{status:'administrator'}});
  await handleGroupMessage({DB:b.DB,TELEGRAM_ALERTS_BOT_TOKEN:'t'},
    {message_id:5,chat:{id:Number(GRUPO),type:'supergroup'},from:{id:42},text:'/parar'},1_800_000_000,fetcher);
  assert.equal(b.linhas('alerta_avisos',GRUPO),0);
  assert.equal(b.linhas('alerta_precos',GRUPO),0);
  assert.equal(b.linhas('alerta_avisos','456'),1);
});
