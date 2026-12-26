import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {condicaoTitulo,termosDeBusca} from '../functions/_busca_texto.js';
import {outrasLojasNoCatalogo} from '../functions/_compare_stores.js';

const TITULOS=['Coffret Lâncome Idôle Feminino Eau De Parfum 100 Ml','Idôle Lancôme - Perfume Feminino','Idole Lancome EDP 50ml',
  'FOGÃO 4 Bocas Automático','Calça de Moletom 100% Algodão','Cafeteira Espresso'];

function buscar(texto) {
  const db=new DatabaseSync(':memory:');
  db.exec('CREATE TABLE offers(title TEXT)');
  for(const t of TITULOS) db.prepare('INSERT INTO offers VALUES(?)').run(t);
  const termos=termosDeBusca(texto);
  return db.prepare(`SELECT title FROM offers WHERE ${termos.map(()=>condicaoTitulo('title')).join(' AND ')}`).all(...termos).map(r=>r.title);
}

test('busca acha com ou sem acento, dos dois lados',()=>{
  for(const texto of ['idole','idôle','IDÔLE','ídole lancôme','lancome idole']) assert.deepEqual(buscar(texto),TITULOS.slice(0,3),texto);
  for(const texto of ['fogao','fogão','FOGÃO automatico']) assert.deepEqual(buscar(texto),[TITULOS[3]],texto);
  assert.deepEqual(buscar('calca 100%'),[TITULOS[4]]);
  assert.deepEqual(buscar('100_'),[]);
  assert.deepEqual(buscar('perfumaria'),[]);
});

test('termo comprido respeita o limite de 50 bytes do D1',()=>{
  const [termo]=termosDeBusca('ç'.repeat(80));
  assert.ok(new TextEncoder().encode(termo).length<=50);
});

test('comparação entre lojas junta "Lancôme" com "Lancome"',async()=>{
  const DB={prepare:()=>({bind(){return this;},async all(){return {results:[
    {id:'mercadolivre_MLB1',title:'Perfume Lancôme Idôle Feminino',price:600,source:'Mercado Livre',last_seen_at:Math.floor(Date.now()/1000)}]};}})};
  const lojas=await outrasLojasNoCatalogo({DB},{source:'Amazon',price:670,title:'Idole Lancome Perfume Feminino',category:'beleza-teste'});
  assert.deepEqual(lojas.map(l=>[l.loja,l.preco]),[['mercadolivre',600]]);
});
