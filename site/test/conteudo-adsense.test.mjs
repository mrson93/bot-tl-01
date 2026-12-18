import assert from 'node:assert/strict';
import test from 'node:test';
import {categoryIntro,CATEGORY_INTRO_SLUGS} from '../functions/_category_intros.js';
import {UTILITY_ARTICLES,ensureUtilitySeed,UTILITY_SEED_ID} from '../functions/_utility_articles.js';
import {onRequestGet as sobre} from '../functions/sobre.js';
import {renderArticleBody} from '../functions/_blog.js';

const palavras=(texto)=>String(texto).replace(/<[^>]+>/g,' ').split(/\s+/).filter(Boolean).length;

test('as 13 categorias têm texto de abertura próprio',()=>{
  for(const slug of ['eletronicos','casa','cozinha','beleza','outros','esportes','moda','infantil','mercado','ferramentas','pet','automotivo','livros'])
    assert.ok(CATEGORY_INTRO_SLUGS.includes(slug),slug);
  const casa=categoryIntro('casa');
  assert.match(casa,/O que observar antes de comprar/);
  assert.ok(palavras(casa)>=120,`casa com ${palavras(casa)} palavras`);
  assert.equal(categoryIntro('inexistente'),'');
  const textos=CATEGORY_INTRO_SLUGS.map(categoryIntro);
  assert.equal(new Set(textos).size,textos.length);
});

test('matérias de utilidade: slugs únicos, texto longo e resposta rápida',()=>{
  assert.equal(UTILITY_ARTICLES.length,4);
  assert.equal(new Set(UTILITY_ARTICLES.map(a=>a.slug)).size,4);
  for(const artigo of UTILITY_ARTICLES){
    assert.ok(palavras(artigo.body_markdown)>=550,`${artigo.slug}: ${palavras(artigo.body_markdown)}`);
    assert.match(artigo.body_markdown,/^## Resposta rápida/);
    assert.ok(artigo.meta_description.length<=160,artigo.slug);
    assert.match(renderArticleBody(artigo.body_markdown),/<h2 id=/);
  }
});

test('seed das matérias roda uma vez só',async()=>{
  const feitos=[];let aplicado=false;
  const env={DB:{prepare(sql){return {bind(...v){this.v=v;return this;},async run(){},
    async first(){return aplicado?{id:UTILITY_SEED_ID}:null;}};},
    async batch(lista){feitos.push(lista.length);aplicado=true;}}};
  assert.deepEqual(await ensureUtilitySeed(env,1_800_000_000),{created:4});
  assert.deepEqual(await ensureUtilitySeed(env,1_800_000_000),{created:0});
  assert.deepEqual(feitos,[5]);
});

test('página Sobre explica o método e tem mais de 400 palavras',async()=>{
  const corpo=await (await sobre()).text();
  const main=corpo.slice(corpo.indexOf('<main'),corpo.indexOf('</main>'));
  assert.ok(palavras(main)>=400,`${palavras(main)} palavras`);
  assert.match(main,/Como acompanhamos os preços/);
  assert.match(main,/como-funciona-historico-de-preco/);
});
