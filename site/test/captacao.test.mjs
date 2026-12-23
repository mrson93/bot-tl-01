import assert from 'node:assert/strict';
import test from 'node:test';
import {juntarItens,JANELA_SEGUNDOS} from '../functions/api/ml-list.js';
import {juntarOfertas} from '../functions/api/amazon-deals.js';
import {lerPagina} from '../../extensao/mercadolivre/leitura.js';
import {paginasDeOfertas} from '../../extensao/mercadolivre/rotinas.js';
import {paginaDaVez,PAGINAS_OFERTAS,nomeDaPagina,ehBusca,escolherOfertas,VENDAS_MIN_BUSCA} from '../../extensao/amazon/escolha.js';
import {nomePagina} from '../functions/api/amazon-deals.js';
import {CATEGORIAS_PADRAO} from '../../extensao/mercadolivre/rotinas.js';
import {readFileSync} from 'node:fs';

test('ML: junta as categorias das últimas 3 h; o produto relido fica com o preço novo', () => {
  const now=1_800_000_000;
  const antigos=[{id:'MLB1',price:100,seen_at:now-3600},{id:'MLB2',price:50,seen_at:now-JANELA_SEGUNDOS-1},{id:'MLB3',price:70,seen_at:now-60}];
  const juntos=juntarItens([{id:'MLB1',price:90},{id:'MLB4',price:30}],antigos,now);
  assert.deepEqual(juntos.map(i=>i.id),['MLB1','MLB4','MLB3']);   // MLB2 passou de 3 h
  assert.equal(juntos[0].price,90);
  assert.equal(juntos[0].seen_at,now);
});

test('Amazon: junta as ofertas das páginas das últimas 12 h', () => {
  const now=1_800_000_000;
  const juntas=juntarOfertas([{asin:'B000000001',price:10}],[{asin:'B000000001',price:12,seen_at:now-100},{asin:'B000000002',seen_at:now-100},{asin:'B000000003',seen_at:now-13*3600}],now);
  assert.deepEqual(juntas.map(d=>d.asin),['B000000001','B000000002']);
  assert.equal(juntas[0].price,10);
});

test('extensões: rodízio das páginas de ofertas', () => {
  assert.deepEqual(paginasDeOfertas(0),['https://www.mercadolivre.com.br/ofertas','https://www.mercadolivre.com.br/ofertas?page=2']);
  assert.equal(paginasDeOfertas(7)[1],'https://www.mercadolivre.com.br/ofertas?page=5');
  assert.equal(paginaDaVez(0),'https://www.amazon.com.br/deals');
  assert.equal(paginaDaVez(PAGINAS_OFERTAS.length+1),PAGINAS_OFERTAS[1]);
});

test('extensão ML: lê a página Ofertas (items[].card com polycardContext)', () => {
  const card=(id,preco,antes)=>({card:{metadata:{id,product_id:null,url:`www.mercadolivre.com.br/produto/p/${id}`},
    pictures:{pictures:[{id:'762326-MLA120740308938_112026'}]},
    components:[{type:'title',title:{text:`Produto ${id} com nome longo`}},
      {type:'price',price:{current_price:{value:preco},price_labels:[{values:[{key:'previous_price',price:{value:antes}}]}]}}]},position:1,type:'item'});
  const dados={appProps:{pageProps:{data:{items:[card('MLB1234567',100,200),card('MLB7654321',50,80)],
    polycardContext:{url_prefix:'https://',picture_template:'https://http2.mlstatic.com/D_{square}_NP{2x}_{id}-{size}{sanitized_title}.webp',picture_size_default:'R',picture_square_default:'Q'}}}}};
  const html=`<html><script>_n.ctx.r=${JSON.stringify(dados)};</script></html>`;
  const produtos=lerPagina(html,'ofertas');
  assert.deepEqual(produtos.map(p=>[p.id,p.price,p.original_price]),[['MLB1234567',100,200],['MLB7654321',50,80]]);
  assert.ok(produtos[0].image.startsWith('https://http2.mlstatic.com/'));
  assert.equal(produtos[0].url,'https://www.mercadolivre.com.br/produto/p/MLB1234567');
});

import {manterCopia} from '../functions/api/amazon-list.js';

test('lista da Amazon: leitura cortada (503) não troca uma cópia recente bem maior', () => {
  const now=1_800_000_000;
  assert.equal(manterCopia({paginas:13,em:now-1800},3,now),true);    // 3 de 13: mantém
  assert.equal(manterCopia({paginas:13,em:now-1800},8,now),false);   // 8 de 13: troca
  assert.equal(manterCopia({paginas:13,em:now-3*3600},3,now),false); // cópia velha: troca
  assert.equal(manterCopia(null,3,now),false);
  assert.equal(manterCopia({paginas:2,em:now-60},1,now),false);     // lista pequena: troca
});

test('mix de categorias: a extensão do ML usa as mesmas categorias do bot',()=>{
  const config=readFileSync(new URL('../../config.py',import.meta.url),'utf8');
  const padrao=config.match(/or "(MLB[^"]+)"/)[1].split(',');
  assert.deepEqual(CATEGORIAS_PADRAO,padrao);
});

test('Amazon: rodízio com a vitrine e as buscas; nome curto aceito pelo site',()=>{
  assert.equal(nomeDaPagina('https://www.amazon.com.br/deals'),'geral');
  assert.equal(nomeDaPagina('https://www.amazon.com.br/s?k=garrafa%20termica'),'busca-garrafa-termica');
  const nomes=PAGINAS_OFERTAS.map(nomeDaPagina);
  assert.equal(nomes.length,12);
  assert.equal(new Set(nomes).size,12);
  assert.equal(nomes[0],'geral');
  for(const nome of ['busca-perfume','busca-air-fryer','busca-racao','busca-protetor-solar']) assert.ok(nomes.includes(nome));
  for(const u of PAGINAS_OFERTAS) assert.equal(nomePagina(nomeDaPagina(u)),nomeDaPagina(u));
  assert.deepEqual(PAGINAS_OFERTAS.map(ehBusca),nomes.map(n=>n!=='geral'));
});

test('Amazon: busca exige 50+ compras no mês e tira "Anúncio patrocinado" do nome',()=>{
  const item=(asin,vendas)=>({asin,title:'Anúncio patrocinado – Perfume Teste 100ml',price_text:'R$ 60,00',original_text:'R$ 100,00',image:'https://m.media-amazon.com/images/I/x.jpg',vendas});
  const boas=escolherOfertas([item('B000000001',50),item('B000000002',0)],{descontoMin:20,vendasMin:VENDAS_MIN_BUSCA,max:40});
  assert.deepEqual(boas.map(o=>[o.asin,o.title]),[['B000000001','Perfume Teste 100ml']]);
});

test('Amazon: a reserva dura 12 h e a página relida troca as ofertas dela', () => {
  const now=1_800_000_000;
  const antigas=[
    {asin:'B000000001',pagina:'busca-whey',seen_at:now-600},      // sumiu da página relida
    {asin:'B000000002',pagina:'busca-perfume',seen_at:now-11*3600},
    {asin:'B000000003',seen_at:now-11*3600},
  ];
  const juntas=juntarOfertas([{asin:'B000000009',pagina:'busca-whey'}],antigas,now);
  assert.deepEqual(juntas.map(d=>d.asin),['B000000009','B000000002','B000000003']);
  // Leitura que não trouxe nada não apaga a reserva da página.
  assert.equal(juntarOfertas([],antigas,now).length,3);
});
