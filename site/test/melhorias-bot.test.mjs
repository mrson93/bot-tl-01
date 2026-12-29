import assert from 'node:assert/strict';
import test from 'node:test';
import {onRequestPost} from '../functions/api/monitor.js';
import {botaoEncaminhar,cartao,deliverPriceAlerts,formatPriceNotice,linkDaLoja,promocaoMaquiada} from '../functions/_price_alerts.js';
import {ajustar,semHtml} from '../functions/_webapp_api.js';

function fakeDb(regras={}) {
  const executados=[];
  const responder=(sql,args,tipo)=>{
    for(const [trecho,resposta] of Object.entries(regras)){
      if(sql.includes(trecho)) return typeof resposta==='function'?resposta(args,tipo):resposta;
    }
    return tipo==='all'?[]:null;
  };
  return {
    executados,
    prepare(sql){
      return {
        sql,args:[],
        bind(...args){this.args=args;return this;},
        async first(){executados.push([sql,this.args]);return responder(sql,this.args,'first');},
        async all(){executados.push([sql,this.args]);return {results:responder(sql,this.args,'all')||[]};},
        async run(){executados.push([sql,this.args]);return {meta:{changes:1}};},
      };
    },
    async batch(stmts){for(const s of stmts) executados.push([s.sql,s.args]);return stmts.map(()=>({results:[]}));},
  };
}
const AGORA=Math.floor(Date.UTC(2026,10,27,15)/1000);  // Black Friday
const dia=n=>new Date((AGORA-10800-n*86400)*1000).toISOString().slice(0,10);
// n dias atrás -> preço
const serie=f=>Array.from({length:90},(_,i)=>({dia:dia(90-i),preco:f(90-i)}));

test('desconto maquiado: subiu nas últimas semanas e "caiu" para o preço de antes',()=>{
  const maquiado=serie(n=>n<=14?260:200);
  assert.deepEqual(promocaoMaquiada(199,maquiado,AGORA),{antes:200,pico:260});
  // Queda de verdade: bem abaixo do preço típico.
  assert.equal(promocaoMaquiada(160,maquiado,AGORA),null);
  // Sem alta recente: nada.
  assert.equal(promocaoMaquiada(199,serie(()=>200),AGORA),null);
  // Pouco histórico: não arrisca.
  assert.equal(promocaoMaquiada(199,maquiado.slice(-20),AGORA),null);
  // A leitura de hoje não conta como "alta recente".
  assert.equal(promocaoMaquiada(199,[...serie(()=>200),{dia:dia(0),preco:300}],AGORA),null);
  const texto=formatPriceNotice({motivo:'queda',preco:199,nome:'TV'},{queda_percent:20,preco_base:260},{maquiada:{antes:200,pico:260}});
  assert.match(texto,/Desconto maquiado\?<\/b> Subiu para R\$\s?260,00/);
});

const ALERTA=id=>({id,chat_id:'55',produto_id:id,loja:'mercadolivre',nome:`Produto ${id}`,avisar_menor:1,ativo:1,expira_em:AGORA+9e6,comparado_em:AGORA});
const aviso=id=>({alerta_id:id,produto_id:id,preco:100+id,link:'https://go.canaltabarato.com.br/abcd1234',motivo:'menor_preco'});

test('três avisos para a mesma pessoa viram uma mensagem; dois saem separados com botão de encaminhar',async()=>{
  const chamadas=[];
  const fetcher=async(url,init)=>{chamadas.push({metodo:String(url).split('/').pop(),corpo:JSON.parse(init.body)});return new Response('{}');};
  const db=fakeDb({'SELECT a.*,p.nome,p.imagem':args=>ALERTA(args[0])});
  const env={DB:db,TELEGRAM_ALERTS_BOT_TOKEN:'t'};
  assert.equal(await deliverPriceAlerts(env,[aviso(1),aviso(2),aviso(3)],AGORA,fetcher),3);
  assert.equal(chamadas.length,1);
  assert.match(chamadas[0].corpo.text,/3 produtos da sua lista/);
  assert.match(chamadas[0].corpo.text,/1\. <b>Produto 1<\/b>[\s\S]*3\. <b>Produto 3<\/b>/);
  assert.deepEqual(chamadas[0].corpo.reply_markup.inline_keyboard[2].map(b=>b.text),['🛒 3. Comprar','⚙️ 3. Ajustar']);
  assert.equal(db.executados.filter(([sql])=>sql.startsWith('INSERT INTO alerta_avisos')).length,3);

  chamadas.length=0;
  assert.equal(await deliverPriceAlerts(env,[aviso(1),aviso(2)],AGORA,fetcher),2);
  assert.equal(chamadas.length,2);
  const encaminhar=chamadas[0].corpo.reply_markup.inline_keyboard.flat().find(b=>b.text==='📤 Mandar para alguém');
  const url=new URL(encaminhar.url);
  assert.equal(url.origin+url.pathname,'https://t.me/share/url');
  assert.equal(url.searchParams.get('url'),'https://go.canaltabarato.com.br/abcd1234');
  assert.match(url.searchParams.get('text'),/Produto 1 por R\$\s?101,00 \(achei pelo @TaBaratoAlertaDePrecoBot\)/);
});

test('quem bloqueou o bot no meio do pacote tem os dados apagados uma vez só',async()=>{
  const fetcher=async()=>new Response('{}',{status:403});
  const db=fakeDb({'SELECT a.*,p.nome,p.imagem':args=>ALERTA(args[0])});
  assert.equal(await deliverPriceAlerts({DB:db,TELEGRAM_ALERTS_BOT_TOKEN:'t'},[1,2,3,4,5,6,7,8,9].map(aviso),AGORA,fetcher),0);
  assert.equal(db.executados.filter(([sql])=>sql.startsWith('DELETE FROM alerta_precos WHERE chat_id')).length,1);
});

test('"Ver na loja" usa o link rastreado do cartão quando existe',async()=>{
  assert.equal(linkDaLoja({link_cartao:'https://go.canaltabarato.com.br/abcd1234',link_afiliado:'https://meli.la/x'}),'https://go.canaltabarato.com.br/abcd1234');
  assert.equal(linkDaLoja({link_cartao:'https://golpe.example/x',link_afiliado:'https://meli.la/x'}),'https://meli.la/x');
  const db=fakeDb({'SELECT a.*,p.loja':{...ALERTA(7),link_cartao:'https://go.canaltabarato.com.br/abcd1234',link_afiliado:'https://meli.la/x'}});
  const c=await cartao({DB:db},'55',7,AGORA);
  assert.equal(c.markup.inline_keyboard[0][0].url,'https://go.canaltabarato.com.br/abcd1234');
  assert.ok(botaoEncaminhar({},'x',1,'https://meli.la/x').url.startsWith('https://t.me/share/url?'));
});

test('coleta grava o link do cartão (só do redirecionador) e os cliques do dia',async()=>{
  const db=fakeDb();
  const corpo={produtos:[{id:3,link_cartao:'https://go.canaltabarato.com.br/abcd1234'},{id:4,link_cartao:'https://golpe.example/x'}],
    cliques:{dia:'2026-11-27',alerta:12,alerta_cartao:4,outro:99}};
  const r=await onRequestPost({request:new Request('https://x/api/monitor',{method:'POST',
    headers:{Authorization:'Bearer certo','Content-Type':'application/json'},body:JSON.stringify(corpo)}),env:{DB:db,PUBLISH_TOKEN:'certo'}});
  assert.equal(r.status,201);
  assert.deepEqual(db.executados.filter(([sql])=>sql.startsWith('UPDATE monitor_produtos SET link_cartao')).map(([,a])=>a),
    [['https://go.canaltabarato.com.br/abcd1234',3]]);
  assert.deepEqual(db.executados.filter(([sql])=>sql.startsWith('INSERT INTO alerta_cliques_diarios')).map(([,a])=>a),
    [['2026-11-27','alerta',12],['2026-11-27','alerta_cartao',4]]);
  // Dia em formato estranho: ignora.
  const db2=fakeDb();
  await onRequestPost({request:new Request('https://x/api/monitor',{method:'POST',
    headers:{Authorization:'Bearer certo','Content-Type':'application/json'},body:JSON.stringify({cliques:{dia:"x'; DROP",alerta:1}})}),env:{DB:db2,PUBLISH_TOKEN:'certo'}});
  assert.ok(!db2.executados.some(([sql])=>sql.includes('alerta_cliques_diarios')));
});

test('mini app cria alerta colando o link, pelo mesmo caminho do chat',async()=>{
  assert.equal((await ajustar({DB:fakeDb()},'55',{acao:'adicionar',link:'oi'},AGORA)).erro,'link_invalido');
  const db=fakeDb({'COUNT(*) AS total FROM alerta_precos WHERE chat_id':{total:0},'COUNT(DISTINCT produto_id)':{total:0},
    'INSERT INTO monitor_produtos':{id:3,nome:'Fone'},'INSERT INTO alerta_precos':{id:70},
    'SELECT a.*,p.loja':{...ALERTA(70),produto_id:3}});
  const r=await ajustar({DB:db},'55',{acao:'adicionar',link:'https://www.mercadolivre.com.br/fone/p/MLB123'},AGORA,async()=>{throw new Error('sem rede');});
  assert.equal(r.ok,true);
  assert.equal(db.executados.find(([sql])=>sql.includes('INSERT INTO alerta_precos'))[1][0],'55');
  const cheio=fakeDb({'COUNT(*) AS total FROM alerta_precos WHERE chat_id':{total:10}});
  const recusado=await ajustar({DB:cheio},'55',{acao:'adicionar',link:'https://www.mercadolivre.com.br/fone/p/MLB123'},AGORA,async()=>{throw new Error('sem rede');});
  assert.equal(recusado.erro,'nao_criado');
  assert.match(recusado.mensagem,/Você já tem 10 produtos/);
  assert.equal(semHtml('<b>a</b> &amp; &lt;b&gt;'),'a & <b>');
});

test('página /comecar: quatro caminhos, redes e aviso de comissão',async()=>{
  const {onRequestGet}=await import('../functions/comecar.js');
  const r=onRequestGet({env:{}});
  assert.equal(r.status,200);
  const pagina=await r.text();
  for(const t of ['Receber ofertas','Avisar quando baixar','Ver se o preço é bom','Cupons de hoje']) assert.match(pagina,new RegExp(t));
  assert.match(pagina,/https:\/\/t\.me\/TaBaratoAlertaDePrecoBot\?start=comecar/);
  assert.match(pagina,/Podemos ganhar comissão, sem custo para você/);
  assert.doesNotMatch(pagina,/style=/);   // CSP: style-src 'self'
});

test('página /alertas: três passos, botão para o bot e menu com Alertas ativo',async()=>{
  const {onRequestGet}=await import('../functions/alertas.js');
  const pagina=await onRequestGet({env:{}}).text();
  assert.match(pagina,/Escolha o produto\.<br>A gente avisa quando baixar\./);
  assert.equal((pagina.match(/class="alerts-num"/g)||[]).length,3);
  assert.match(pagina,/https:\/\/t\.me\/TaBaratoAlertaDePrecoBot\?start=site_alertas/);
  assert.match(pagina,/href="\/alertas" class="nav-cta" aria-current="page">🔔 Alertas/);
  assert.doesNotMatch(pagina,/style=/);
  const {header}=await import('../functions/_site.js');
  assert.deepEqual([...header('offers').matchAll(/<a href="([^"]+)"[^>]*>([^<]+)<\/a>/g)].map(m=>m[2]),['Ofertas','Preços','Cupons','🔔 Alertas']);
});

test('selo de preço da vitrine e dados do topo da página inicial',async()=>{
  const {priceLevel,withPriceLevel}=await import('../functions/api/offers.js');
  assert.equal(priceLevel(90,100,10),'baixo');
  assert.equal(priceLevel(100,100,10),'medio');
  assert.equal(priceLevel(110,100,10),'alto');
  assert.equal(priceLevel(90,100,6),null);   // menos de 7 dias: sem selo
  assert.equal(priceLevel(90,100,7),'baixo');
  assert.deepEqual(withPriceLevel({id:'x',price:90,history_days:10,history_min:90,history_avg:100,history_normal:100,history_normal_days:9}),{id:'x',price:90,price_level:'baixo'});
  const {dadosInicio}=await import('../functions/api/inicio.js');
  const agora=Math.floor(Date.UTC(2026,10,22,15)/1000);
  const linha=(id,preco,antes,quando,extra={})=>({id,title:`Produto ${id}`,price:preco,previous_price:antes,price_changed_at:quando,source:'Shopee',observations:9,min_price:preco,discount:10,...extra});
  const DB={prepare(sql){return {bind(){return this;},
    async all(){return {results:sql.includes('previous_price>price')?[linha('a',80,100,agora-3600),linha('b',90,100,agora-86400),linha('c',95,100,agora-3600),linha('d',99,100,agora-3600)]
      :[linha('e',50,null,0,{discount:40,original_price:90}),linha('f',60,null,0,{discount:20})]};},
    async first(){return {total:4};}};}};
  const d=await dadosInicio({DB},agora);
  assert.deepEqual(d.caiuAgora.map(o=>[o.titulo,o.queda]),[['Produto a',20],['Produto b',10],['Produto c',5]]);
  assert.match(d.caiuAgora[0].caminho,/^\/oferta\//);
  assert.equal(d.ofertaDoDia.titulo,'Produto e');
  assert.equal(d.quedas.hoje,3);
  assert.equal(d.quedas.semana.length,7);
  assert.equal(d.quedas.semana[5],1);
  assert.equal(d.cupons,4);
});

test('oferta ganha "Avise-me quando baixar" com o produto certo; Amazon não',async()=>{
  const {payloadAlerta}=await import('../functions/oferta/[id].js');
  assert.equal(payloadAlerta('mercadolivre_MLB53768796'),'ml_MLB53768796');
  assert.equal(payloadAlerta('shopee_333156228_58215216165'),'sp_333156228_58215216165');
  assert.equal(payloadAlerta('aliexpress_1005006123456789'),'ae_1005006123456789');
  assert.equal(payloadAlerta('amazon_B0C1234567'),null);
  assert.equal(payloadAlerta('shopee_x'),null);
});

test('cupom com link comum da Shopee vira link de afiliado no clique e fica guardado',async()=>{
  const {onRequestGet}=await import('../functions/cupom/[id].js');
  const updates=[];
  const DB={prepare(sql){return {bind(...a){this.a=a;return this;},async first(){return {destination:'https://shopee.com.br/m/black-friday'};},async run(){updates.push([sql,this.a]);}};}};
  const pendentes=[];
  const fetcher=async()=>Response.json({data:{generateShortLink:{shortLink:'https://s.shopee.com.br/AbC123'}}});
  const env={DB,SHOPEE_APP_ID:'1',SHOPEE_SECRET:'s',ALLOWED_DESTINATION_HOSTS:'shopee.com.br,s.shopee.com.br'};
  const r=await onRequestGet({params:{id:'painel_abc123'},env,fetcher,waitUntil:p=>pendentes.push(p),request:new Request('https://canaltabarato.com.br/cupom/painel_abc123')});
  await Promise.allSettled(pendentes);
  assert.equal(r.status,302);
  assert.equal(r.headers.get('Location'),'https://s.shopee.com.br/AbC123');
  assert.ok(updates.some(([sql,a])=>sql.startsWith('UPDATE coupons SET destination')&&a[0]==='https://s.shopee.com.br/AbC123'));
});

test('menu marca o atalho de Cupons para esconder quando não houver cupom',async()=>{
  const {header,head}=await import('../functions/_site.js');
  assert.match(header('offers'),/href="\/cupons" data-coupons>Cupons/);
  assert.match(head({title:'x',description:'y',canonical:'https://x'}),/\/nav\.js/);
});

test('histórico diário da Shopee: lê o lote do dia, grava o preço e marca quem sumiu',async()=>{
  const {atualizarShopeeDoDia,inicioDoDia}=await import('../functions/_daily_prices.js');
  const agora=Math.floor(Date.UTC(2026,10,22,15)/1000);
  assert.equal(inicioDoDia(agora),Math.floor(Date.UTC(2026,10,22,3)/1000));   // meia-noite de Brasília
  const executados=[];
  const DB={prepare(sql){return {sql,bind(...a){this.args=a;return this;},
    async all(){executados.push([sql,this.args]);return {results:[{id:'shopee_1_10'},{id:'shopee_1_11'}]};}};},
    async batch(st){for(const s of st) executados.push([s.sql,s.args]);}};
  const fetcher=async(url,init)=>{const q=JSON.parse(init.body).query;
    return Response.json({data:{productOfferV2:{nodes:q.includes('itemId:10')?[{shopId:1,itemId:10,priceMin:'49.9',ratingStar:'4.8',sales:120}]:[]}}});};
  const r=await atualizarShopeeDoDia({DB,SHOPEE_APP_ID:'1',SHOPEE_SECRET:'s'},agora,12,fetcher);
  assert.deepEqual(r,{lidos:2,encontrados:1,restantes:0});
  const fila=executados.find(([sql])=>sql.includes('COALESCE(o.last_checked_at,0)<?'));
  assert.deepEqual(fila[1].slice(1,3),['Shopee',inicioDoDia(agora)]);
  assert.ok(executados.some(([sql,a])=>sql.startsWith('INSERT INTO offer_prices')&&a[1]===49.9&&a[3]==='shopee_1_10'));
  assert.ok(executados.some(([sql,a])=>sql.includes('refresh_failures+1')&&a[1]==='shopee_1_11'));
  // API fora: não marca ninguém.
  executados.length=0;
  const r2=await atualizarShopeeDoDia({DB,SHOPEE_APP_ID:'1',SHOPEE_SECRET:'s'},agora,12,async()=>{throw new Error('fora');});
  assert.equal(r2.lidos,0);
  assert.ok(!executados.some(([sql])=>sql.startsWith('UPDATE')));
});

test('rota dos preços diários exige o segredo próprio; fila diária pelo refresh-candidates',async()=>{
  const {onRequestPost}=await import('../functions/api/precos-diarios.js');
  const req=t=>new Request('https://x/api/precos-diarios',{method:'POST',headers:t?{Authorization:`Bearer ${t}`}:{}});
  assert.equal((await onRequestPost({request:req('x'),env:{}})).status,401);
  assert.equal((await onRequestPost({request:req('errado'),env:{PRECOS_DIARIOS_TOKEN:'certo'}})).status,401);
  const r=await onRequestPost({request:req('certo'),env:{PRECOS_DIARIOS_TOKEN:'certo'}});
  assert.equal((await r.json()).erro,'shopee_sem_chave');
  const {onRequestGet}=await import('../functions/api/refresh-candidates.js');
  let args;
  const DB={prepare(){return {bind(...a){args=a;return this;},async all(){return {results:[{id:'mercadolivre_MLB1'}]};}};}};
  const g=await onRequestGet({request:new Request('https://x/api/refresh-candidates?daily=1&source=Mercado%20Livre&limit=20',{headers:{Authorization:'Bearer p'}}),env:{DB,PUBLISH_TOKEN:'p'}});
  assert.deepEqual((await g.json()).candidates,[{id:'mercadolivre_MLB1'}]);
  assert.equal(args[1],'Mercado Livre');
  assert.equal(args[3],20);
});

test('Black Friday: fases da contagem, menu só na temporada e página com selo, quedas e filtro',async()=>{
  const bf=await import('../functions/black-friday.js');
  const em=(d,h=15)=>Math.floor(Date.UTC(2026,10,d,h)/1000);
  assert.deepEqual(bf.situacao(em(23)),{fase:'antes',texto:'Faltam 4 dias'});
  assert.equal(bf.situacao(em(26)).texto,'Falta 1 dia');
  assert.equal(bf.situacao(em(27)).texto,'É hoje!');
  assert.equal(bf.situacao(em(29)).fase,'agora');
  assert.equal(bf.situacao(Math.floor(Date.UTC(2026,11,2,15)/1000)).fase,'depois');
  assert.ok(bf.emTemporada(em(22))&&!bf.emTemporada(em(19))&&!bf.emTemporada(Math.floor(Date.UTC(2026,11,3,15)/1000)));
  const oferta=(id,source,extra={})=>({id,title:`Produto ${id}`,price:100,discount:30,source,image_url:'https://x/i.jpg',published_at:em(22),availability:'active',...extra});
  const consultas=[];
  const DB={prepare(sql){return {sql,bind(...a){this.a=a;return this;},async all(){consultas.push([sql,this.a]);
    if(sql.includes("campaign='black_friday'")) return {results:[oferta('amazon_B000000001','Amazon')]};
    if(sql.includes('FROM coupons')) return {results:[]};
    if(sql.includes('previous_price>price')) return {results:[oferta('shopee_1_2','Shopee',{previous_price:150,price_changed_at:em(22)}),oferta('mercadolivre_MLB1','Mercado Livre',{previous_price:120,price_changed_at:em(22)})]};
    return {results:[]};}};}};
  const html=await (await bf.paginaBlackFriday({DB},'shopee',em(23))).text();
  assert.match(html,/Só desconto de verdade/);
  assert.match(html,/Faltam 4 dias/);
  assert.match(html,/href="\/black-friday\?loja=shopee" aria-current="page">Shopee/);
  assert.match(html,/Produto shopee_1_2/);
  assert.doesNotMatch(html,/Produto mercadolivre_MLB1/);   // filtrado pela loja
  assert.ok(consultas.find(([sql])=>sql.includes("campaign='black_friday'"))[1].includes('Shopee'));
  assert.match(html,/start=black_friday/);
  assert.doesNotMatch(html,/style=/);
  assert.doesNotMatch(html,/Cupons ativos/);   // sem cupom, sem bloco
});

test('publicação e atualização guardam o selo Black Friday da loja',async()=>{
  const {onRequestPost}=await import('../functions/api/refresh.js');
  const statements=[];
  const DB={prepare(sql){return {sql,bind(...a){this.a=a;return this;}};},async batch(st){statements.push(...st);}};
  const body={updates:[{id:'amazon_B000000001',found:true,title:'Echo',price:299,image_url:'https://m.media-amazon.com/x.jpg',campaign:'black_friday'}]};
  await onRequestPost({request:new Request('https://x/api/refresh',{method:'POST',headers:{Authorization:'Bearer p','Content-Type':'application/json'},body:JSON.stringify(body)}),env:{DB,PUBLISH_TOKEN:'p'},waitUntil(){}});
  assert.ok(statements.some(s=>s.sql.startsWith('UPDATE offers SET campaign=?')&&s.a[0]==='black_friday'&&s.a[2]==='amazon_B000000001'));
  const {CAMPANHAS}=await import('../functions/api/publish.js');
  assert.ok(CAMPANHAS.has('black_friday')&&!CAMPANHAS.has('qualquer'));
});

test('faixa de categorias: em todas as páginas, sem "Outros", e a página da categoria fica marcada com selo de preço',async()=>{
  const {faixaCategorias,header,CATEGORIAS_FAIXA,offerCard}=await import('../functions/_site.js');
  assert.equal(CATEGORIAS_FAIXA[0][0],'eletronicos');
  assert.ok(!CATEGORIAS_FAIXA.some(([slug])=>slug==='outros'||slug==='livros'));
  assert.match(header('offers'),/<nav class="cat-strip"/);
  assert.match(faixaCategorias('casa'),/href="\/categorias\/casa" aria-current="page"/);
  const {readFile}=await import('node:fs/promises');
  const index=await readFile(new URL('../public/index.html',import.meta.url),'utf8');
  assert.ok(index.replace(' data-metric="categoria"','').includes(faixaCategorias()));            // a inicial (arquivo fixo) usa a mesma faixa
  assert.ok(!index.includes('id="category-links"'));       // pílulas repetidas saíram dos filtros
  const card=offerCard({id:'shopee_1_2',title:'Panela',price:90,discount:10,source:'Shopee',image_url:'https://x/i.jpg',published_at:Math.floor(Date.now()/1000)-3600,price_level:'baixo'});
  assert.match(card,/class="price-level level-baixo"/);
  const {collectionPage}=await import('../functions/_collection.js');
  let binds;
  const DB={prepare(sql){return {bind(...a){if(sql.includes('FROM offers o'))binds=a;return this;},
    async all(){return sql.includes('DISTINCT')?{results:[{value:'casa'}]}:{results:[{id:'shopee_1_2',title:'Panela',price:90,discount:10,source:'Shopee',image_url:'https://x/i.jpg',published_at:Math.floor(Date.now()/1000)-3600,history_normal:100,history_normal_days:7,history_days:7,history_min:90,history_avg:100}]};}};}};
  const pagina=await (await collectionPage({DB},'category','casa')).text();
  assert.match(pagina,/href="\/categorias\/casa" aria-current="page"/);
  assert.match(pagina,/🟢 Preço baixo/);
  assert.equal(binds.at(-1),'casa');
});

test('ficha de preço: resumo junto do preço, régua e abas só com histórico longo',async()=>{
  const ficha=await import('../functions/_price_sheet.js');
  const {veredito}=await import('../functions/_veredito.js');
  const r=veredito(92,[100,110,90,100,100,100,100]);
  assert.match(ficha.linhaResumo(r),/Preço normal: <b>R\$\s?100,00<\/b> · <strong class="sheet-good">🔥 8% abaixo/);
  assert.match(ficha.linhaResumo(veredito(92,[100,100])),/Histórico em formação: 2 dias anotados/);
  assert.match(ficha.linhaResumo(veredito(110,Array(7).fill(100))),/10% acima/);
  assert.match(ficha.linhaResumo(null),/Histórico em formação: 0 dias/);
  const regua=ficha.regua(r,92);
  assert.match(regua,/<circle cx="72\.8" cy="31"/);   // 92 entre 90 e 110: 10% da barra
  assert.match(regua,/Normal<b>R\$\s?100,00/);
  assert.doesNotMatch(regua,/style=/);
  assert.equal(ficha.regua(veredito(100,Array(7).fill(100)),100),'');   // sem variação, sem régua
  const agora=1_800_000_000;
  const dia=n=>({price:100+n%7,observed_at:agora-n*86400});
  const curto=ficha.graficoComAbas(Array.from({length:10},(_,i)=>dia(10-i)),agora);
  assert.doesNotMatch(curto,/chart-tabs/);
  const longo=ficha.graficoComAbas(Array.from({length:120},(_,i)=>dia(120-i)),agora);
  assert.deepEqual([...longo.matchAll(/role="tab" data-periodo="(\w+)"/g)].map(m=>m[1]),['30','90','tudo']);
  assert.equal((longo.match(/data-periodo="\w+" tabindex="0" hidden/g)||[]).length,2);
});

test('gráfico de preço abre nos últimos dias, com o desenho na ordem normal',async()=>{
  const {readFile}=await import('node:fs/promises');
  const css=await readFile(new URL('../public/styles.css',import.meta.url),'utf8');
  assert.match(css,/\.price-chart-scroll\{direction:rtl;overflow-x:auto/);
  assert.match(css,/\.price-line-chart\{direction:ltr;/);
});

test('Preços: uma página com abas Caiu hoje, Menor preço e Guias',async()=>{
  const {paginaPrecos}=await import('../functions/precos.js');
  const linha=(id,extra={})=>({id,title:`Produto ${id}`,price:50,discount:20,source:'Shopee',image_url:'https://x/i.jpg',published_at:1,availability:'active',...extra});
  const DB={prepare(sql){return {bind(){return this;},async all(){
    if(sql.includes('blog_posts')) return {results:[{slug:'guia-air-fryer',title:'Qual air fryer comprar',excerpt:'x',category:'cozinha',published_at:1}]};
    if(sql.includes('previous_price>price')) return {results:[linha('shopee_1_2',{previous_price:80,price_changed_at:1})]};
    return {results:[linha('shopee_3_4',{observations:5,min_price:50})]};}};}};
  const caiu=await (await paginaPrecos({DB},'')).text();
  assert.match(caiu,/href="\/precos" aria-selected="true" aria-current="page">📉 Caiu hoje/);
  assert.match(caiu,/Produto shopee_1_2/);
  assert.match(caiu,/href="\/precos" aria-current="page">Preços/);   // menu marca Preços
  const menor=await (await paginaPrecos({DB},'menor')).text();
  assert.match(menor,/Produto shopee_3_4/);
  assert.match(menor,/rel="canonical" href="https:\/\/canaltabarato\.com\.br\/precos\?aba=menor"/);
  assert.match(await (await paginaPrecos({DB},'guias')).text(),/Qual air fryer comprar/);
  assert.match(await (await paginaPrecos({DB},'<script>')).text(),/aria-selected="true" aria-current="page">📉 Caiu hoje/);
});

test('mesmo produto em outras lojas: só nome e modelo iguais, o mais barato de cada loja',async()=>{
  const {outrasLojasNoCatalogo}=await import('../functions/_compare_stores.js');
  const DB={prepare(){return {bind(){return this;},async all(){return {results:[
    {id:'mercadolivre_MLB1',title:'Fone JBL Tune 520BT Bluetooth Preto',price:179,source:'Mercado Livre'},
    {id:'mercadolivre_MLB2',title:'Fone JBL Tune 520BT Bluetooth Azul',price:199,source:'Mercado Livre'},
    {id:'amazon_B000000001',title:'Fone JBL Tune 720BT Bluetooth',price:189,source:'Amazon'},   // outro modelo
    {id:'shopee_1_2',title:'Fone JBL Tune 520BT Bluetooth',price:30,source:'Shopee'},           // preço fora da faixa
  ].map(o=>({...o,last_seen_at:Math.floor(Date.now()/1000)}))};}};}};
  const r=await outrasLojasNoCatalogo({DB},{id:'amazon_B0C0000000',title:'Fone de Ouvido JBL Tune 520BT Bluetooth',price:199,source:'Amazon'});
  assert.deepEqual(r.map(x=>[x.lojaNome,x.preco]),[['Mercado Livre',179]]);
  assert.match(r[0].link,/\/go\/mercadolivre_MLB1$/);
});

test('métrica dos blocos da inicial: só blocos conhecidos, uma contagem por pessoa por minuto',async()=>{
  const {onRequestPost,BLOCOS}=await import('../functions/api/home-metric.js');
  assert.ok(BLOCOS.has('caiu-agora')&&BLOCOS.has('busca'));
  const runs=[];
  const DB={prepare(sql){return {sql,bind(...a){this.a=a;return this;},async run(){runs.push([sql,this.a]);return {meta:{changes:1}};},async first(){return null;}};}};
  const env={DB,ABUSE_HASH_SECRET:'s'.repeat(40)};
  const req=bloco=>new Request('https://canaltabarato.com.br/api/home-metric',{method:'POST',headers:{'Content-Type':'application/json','CF-Connecting-IP':'203.0.113.9','User-Agent':'Mozilla/5.0'},body:JSON.stringify({bloco})});
  assert.equal((await onRequestPost({request:req('qualquer'),env})).status,400);
  const r=await onRequestPost({request:req('caiu-agora'),env});
  assert.equal(r.status,202);
  const insert=runs.find(([sql])=>sql.startsWith('INSERT INTO home_clicks_daily'));
  assert.ok(insert, 'gravou a contagem');
  assert.equal(insert[1][1],'caiu-agora');
  assert.match(insert[1][0],/^\d{4}-\d{2}-\d{2}$/);
});
