import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {onRequestPost} from '../functions/api/monitor.js';

const DIA=86400;

// Banco SQLite de verdade com as tabelas do projeto; a limpeza roda pela rota da coleta.
function banco(avisos) {
  const db=new DatabaseSync(':memory:');
  for(const nome of ['0022_monitor_precos.sql','0023_alertas_preco.sql','0024_monitor_shopee.sql','0025_alertas_completos.sql']){
    db.exec(readFileSync(new URL(`../migrations/${nome}`,import.meta.url),'utf8'));
  }
  db.prepare("INSERT INTO alerta_precos(id,chat_id,produto_id,criado_em,expira_em) VALUES(7,'123',1,1,2)").run();
  const agora=Math.floor(Date.now()/1000);
  for(const [nome,alerta,motivo,dias] of avisos){
    db.prepare('INSERT INTO alerta_avisos(alerta_id,chat_id,produto_id,motivo,preco,enviado_em) VALUES(?,?,1,?,10,?)')
      .run(alerta,nome,motivo,agora-dias*DIA);
  }
  const DB={prepare(sql){const s=db.prepare(sql);return {args:[],bind(...a){this.args=a;return this;},
    async run(){return {meta:s.run(...this.args)};},async first(){return s.get(...this.args)||null;},
    async all(){return {results:s.all(...this.args)};}};},
    async batch(lista){for(const s of lista) await s.run();return [];}};
  return {DB,db,restam:()=>db.prepare('SELECT chat_id FROM alerta_avisos ORDER BY chat_id').all().map(l=>l.chat_id)};
}
const coletar=DB=>onRequestPost({request:new Request('https://canaltabarato.com.br/api/monitor',{method:'POST',
  headers:{Authorization:'Bearer certo','Content-Type':'application/json'},body:JSON.stringify({avisos:[]})}),
  env:{DB,PUBLISH_TOKEN:'certo'}});

test('a coleta apaga avisos com mais de 30 dias e guarda os recentes',async()=>{
  const b=banco([['antigo',7,'alvo',31],['muito-antigo',99,'alvo',200],['recente',7,'alvo',29],['hoje',7,'alvo',0]]);
  assert.equal((await coletar(b.DB)).status,201);
  assert.deepEqual(b.restam(),['hoje','recente']);
});

test('a marca de "sem leitura" fica enquanto o alerta existir, para o aviso não se repetir',async()=>{
  const b=banco([['alerta-existe',7,'sem_leitura',90],['alerta-apagado',99,'sem_leitura',90]]);
  await coletar(b.DB);
  assert.deepEqual(b.restam(),['alerta-existe']);
});

test('a limpeza usa o índice de data, sem ler a tabela inteira',async()=>{
  const b=banco([]);
  let sql='';
  const prepare=b.DB.prepare;
  b.DB.prepare=texto=>{if(texto.startsWith('DELETE FROM alerta_avisos')) sql=texto;return prepare(texto);};
  await coletar(b.DB);
  const plano=b.db.prepare(`EXPLAIN QUERY PLAN ${sql}`).all(0).map(l=>l.detail).join('\n');
  assert.match(plano,/SEARCH alerta_avisos USING INDEX idx_alerta_avisos_data/);
});
