import assert from 'node:assert/strict';
import test from 'node:test';
import {mesmoProduto,mesmoProdutoEmOutrasLojas,outrasLojasNoCatalogo} from '../functions/_compare_stores.js';
import {onRequestPost} from '../functions/api/comparar.js';

test('mesmo produto: pares reais de 27/12/2026',()=>{
  const iguais=[
    ['MONDIAL Ventilador de Mesa 40cm Super Power, Preto/Prata, 140W, 110V - VSP-40-B','Ventilador de Mesa 40cm Super Power Mondial Preto - VSP-40-B'],
    ['Air Fryer Oven Philco 11L 8 Funções Visor 1800W PAF11B','Air Fryer Oven Philco 11L 8 Funções Visor 1800W PAF11B 127V'],
    ['Grand Theft Auto VI - PlayStation 5','Grand Theft Auto VI - PlayStation 5'],
    ['Máscara Acidificante Amend Equilíbrio do pH 250g','Máscara Acidificante de Equilíbrio do pH 250g | Amend Essencial | Equilibra o pH capilar'],
  ];
  const diferentes=[
    ['Air Fryer Oven Philco 11L 8 Funções Visor 1800W PAF11B 127V','Air Fryer Oven Britânia 11L 8 Funções 1800W Painel Digital BAF11A'],   // marca
    ['NIVEA SUN Protetor Solar Facial Toque Seco Antissinais FPS 70 40ml','Hidrabene Protetor facial Solar FPS 70 Toque Seco Antissinais Clareia a pele 50g'],
    ['WHISKAS Ração Carne Gatos Adultos Castrados 2,7 kg','Ração Whiskas Carne Gatos Adultos 2,7 kg'],                                        // público
    ['Creatina Monohidratada - Growth Supplements - Sem sabor em pó','Creatina Growth Supplements Monohidratada em pó Sem sabor x 250g'],      // tamanho não dito
    ['Creatina Monohidratada Dark Lab 1kg Pura','Creatina Monohidratada Dark Lab 300g Pura'],
    ['Calça Jeans Feminina Wide Leg Cintura Alta','Calça Cargo Feminina Wide Leg Cintura Alta Jeans Stillger'],                                // sem marca
    ['Capa Samsung Galaxy S25 5G 256GB','Samsung Galaxy S25 5G 256GB'],
    ['Ventilador de Mesa 40cm Super Power Mondial VSP-40-B','Ventilador de Mesa 40cm Super Power Mondial VTX-40-B'],                          // modelo
    ['Protetor Solar Facial Nivea FPS 50 40ml Toque Seco','Protetor Solar Facial Nivea FPS 70 40ml Toque Seco'],
  ];
  for(const [a,b] of iguais){ assert.ok(mesmoProduto(a,b),`${a} = ${b}`); assert.ok(mesmoProduto(b,a)); }
  for(const [a,b] of diferentes){ assert.ok(!mesmoProduto(a,b),`${a} ≠ ${b}`); assert.ok(!mesmoProduto(b,a)); }
});

const VSP='Ventilador de Mesa 40cm Super Power Mondial Preto - VSP-40-B',AGORA=Math.floor(Date.now()/1000);
const banco=linhas=>({prepare:()=>({bind(){return this;},async all(){return {results:linhas};}})});
const LINHAS=[
  {id:'amazon_B0VSP40000',title:'MONDIAL Ventilador de Mesa 40cm Super Power, 140W - VSP-40-B',price:116.76,source:'Amazon',last_seen_at:AGORA-3600},
  {id:'amazon_B0VSP40001',title:'MONDIAL Ventilador de Mesa 40cm Super Power, 140W - VSP-40-B',price:130,source:'Amazon',last_seen_at:AGORA-3600},
  {id:'shopee_1_2',title:VSP,price:99,source:'Shopee',last_seen_at:AGORA-3*86400},     // leitura velha
  {id:'shopee_1_3',title:VSP,price:20,source:'Shopee',last_seen_at:AGORA},             // barato demais: peça
  {id:'mercadolivre_MLB2',title:VSP,price:150,source:'Mercado Livre',last_seen_at:AGORA}, // mesma loja
];

test('o mais barato de cada loja, só com leitura recente',async()=>{
  const outras=await mesmoProdutoEmOutrasLojas({DB:banco(LINHAS)},{title:VSP,price:219.9,source:'Mercado Livre'},AGORA);
  assert.deepEqual(outras.map(o=>[o.id,o.loja,o.preco,o.lido_em]),[['amazon_B0VSP40000','Amazon',116.76,AGORA-3600]]);
  assert.deepEqual(await mesmoProdutoEmOutrasLojas({DB:banco(LINHAS)},{title:'Ventilador de mesa 40cm',price:219.9,source:'Mercado Livre'},AGORA),[]);
});

test('rota: só com o token do bot e pedido válido',async()=>{
  const env={PUBLISH_TOKEN:'segredo',DB:banco(LINHAS)};
  const pedir=(corpo,token='segredo')=>onRequestPost({env,request:new Request('https://site.test/api/comparar',{method:'POST',body:JSON.stringify(corpo),headers:{Authorization:`Bearer ${token}`}})});
  assert.equal((await pedir({},'outro')).status,401);
  assert.equal((await pedir({title:VSP,source:'Mercado Livre'})).status,400);
  assert.equal((await pedir({title:'x'.repeat(5000),price:1,source:'Amazon'})).status,413);
  const certa=await pedir({id:'mercadolivre_MLB1',title:VSP,price:219.9,source:'Mercado Livre'});
  assert.equal(certa.status,200);
  assert.equal((await certa.json()).outras[0].id,'amazon_B0VSP40000');
});

test('quadro da página da oferta só mostra o mesmo produto',async()=>{
  const DB=banco([
    {id:'mercadolivre_MLB9',title:'Air Fryer Oven Britânia 11L 8 Funções 1800W Painel Digital BAF11A',price:329,source:'Mercado Livre',last_seen_at:AGORA},
    {id:'shopee_9_1',title:'Air Fryer Oven Philco 11L 8 Funções Visor 1800W PAF11B',price:329.9,source:'Shopee',last_seen_at:AGORA}]);
  const outras=await outrasLojasNoCatalogo({DB},{id:'amazon_B0PAF11B00',title:'Air Fryer Oven Philco 11L 8 Funções Visor 1800W PAF11B 127V',price:361.18,source:'Amazon',category:'cozinha'},AGORA);
  assert.deepEqual(outras.map(o=>[o.loja,o.lojaNome,o.preco,o.link]),[['shopee','Shopee',329.9,'https://canaltabarato.com.br/go/shopee_9_1']]);
  assert.deepEqual(await outrasLojasNoCatalogo({DB:{prepare(){throw new Error('sem cota');}}},{title:VSP,price:200,source:'Amazon'},AGORA),[]);
});
