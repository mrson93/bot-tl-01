import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {offerCard,tituloCurto,tituloLimpo} from '../functions/_site.js';
import {withPriceLevel} from '../functions/api/offers.js';

const ler=p=>readFileSync(new URL(p,import.meta.url),'utf8');

test('título que chega cortado da loja perde o pedaço de palavra e a ligação do fim',()=>{
  const cheio=(fim,n)=>('Fralda '.repeat(40)).slice(0,n-fim.length-1).trimEnd().padEnd(n-fim.length-1,'x')+' '+fim;
  assert.match(tituloLimpo({source:'Shopee',title:cheio('com Porta Esporti',120)}),/com Porta$/);
  assert.match(tituloLimpo({source:'Shopee',title:cheio('absorção e indicador de',118)}),/absorção e indicador$/);
  assert.match(tituloLimpo({source:'Amazon',title:cheio('diatomita antiderrapan',122)}),/diatomita$/);
  assert.match(tituloLimpo({source:'Mercado Livre',title:cheio('para Celular, Fone sem ',180)}),/para Celular, Fone$/);
  // Fora do limite de corte, o nome fica inteiro.
  assert.match(tituloLimpo({source:'Mercado Livre',title:cheio('Camadas De Proteção',123)}),/De Proteção$/);
  assert.equal(tituloLimpo({source:'Shopee',title:'Protetor Solar Neutrogena FPS 70, 40g |'}),'Protetor Solar Neutrogena FPS 70, 40g');
  assert.equal(tituloLimpo({source:'Shopee',title:'Sérum Facial com Vitamina E'}),'Sérum Facial com Vitamina E');
});

test('maiúscula depois de acento é erro da loja; marca com maiúscula no meio fica',()=>{
  assert.equal(tituloLimpo({title:'24 Pcs LouçA De Aço InoxidáVel'}),'24 Pcs Louça De Aço Inoxidável');
  for(const nome of ['Memória HyperX FURY','OralGos Escova WiFi','CÂMERA DE SEGURANÇA INTELIGENTE']) assert.equal(tituloLimpo({title:nome}),nome);
});

test('nome do cartão cabe em duas linhas sem partir palavra, e o completo fica no title',()=>{
  const jbl={id:'amazon_B000000001',source:'Amazon',price:10,title:'JBL Tune 530BT Fone Bluetooth Over-Ear Sem Fio Preto | Até 76h de Bateria, Drivers de 33 mm'};
  assert.equal(tituloCurto(jbl),'JBL Tune 530BT Fone Bluetooth Over-Ear Sem Fio Preto');
  const longo={...jbl,title:'Climatizador Ar Frio Portátil Umidificador De Ar Industrial E Residencial 45 Litros'},curto=tituloCurto(longo);
  assert.ok(curto.length<=59&&curto.endsWith('…'));
  assert.ok(longo.title.startsWith(`${curto.slice(0,-1)} `));
  assert.equal(tituloCurto({title:'Panela de Pressão 4,5 L'}),'Panela de Pressão 4,5 L');
  assert.match(offerCard(longo),new RegExp(`title="${longo.title}">${curto}</a></h3>`));
  assert.equal(withPriceLevel({...longo,published_at:Math.floor(Date.now()/1000)}).short_title,curto);
});

test('todo botão que leva à loja abre em outra aba',()=>{
  const arquivos=['../functions/_site.js','../functions/_blog.js','../functions/_achados.js','../functions/_price_drops.js','../functions/stories.js','../functions/cupons.js','../functions/blog/[slug].js','../functions/oferta/[id].js','../public/app.js'];
  let achados=0;
  for(const a of arquivos) for(const [link] of ler(a).matchAll(/<a [^`]*?rel="[^"]*sponsored[^"]*"/g)){
    achados++;
    assert.match(link.slice(link.lastIndexOf('<a ')),/target="_blank" rel="nofollow sponsored noopener"/,a);
  }
  assert.ok(achados>=12,String(achados));
});
