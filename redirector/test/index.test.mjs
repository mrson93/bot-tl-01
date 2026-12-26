import assert from 'node:assert/strict';
import test from 'node:test';
import worker from '../src/index.js';

function env(overrides={}) {
  return {ADMIN_TOKEN:'a'.repeat(32),PUBLIC_BASE_URL:'https://go.canaltabarato.com.br',
    ABUSE_HASH_SECRET:'b'.repeat(32),ALLOWED_DESTINATION_HOSTS:'shopee.com.br',DB:{prepare(){return {bind(){return this;},
      async run(){return {meta:{changes:1}};},async first(){return null;},async all(){return {results:[]};}};}},...overrides};
}

test('recusa administração quando o segredo não está configurado',async()=>{
  const request=new Request('https://go.canaltabarato.com.br/api/stats',{headers:{Authorization:'Bearer undefined'}});
  assert.equal((await worker.fetch(request,env({ADMIN_TOKEN:''}))).status,401);
});

test('valida dimensões e cria link próprio sem dados pessoais',async()=>{
  const request=new Request('https://go.canaltabarato.com.br/api/links',{method:'POST',
    headers:{Authorization:`Bearer ${'a'.repeat(32)}`,'Content-Type':'application/json'},
    body:JSON.stringify({destination:'https://shopee.com.br/oferta',offer_id:'produto-1',channel:'Facebook',source:'Shopee'})});
  const response=await worker.fetch(request,env());
  const body=await response.json();
  assert.equal(response.status,201);
  assert.match(body.short_url,/^https:\/\/go\.canaltabarato\.com\.br\/[a-z2-9]{8}$/);
});

test('aceita destino oficial do Mercado Livre',async()=>{
  const request=new Request('https://go.canaltabarato.com.br/api/links',{method:'POST',
    headers:{Authorization:`Bearer ${'a'.repeat(32)}`,'Content-Type':'application/json'},
    body:JSON.stringify({destination:'https://www.mercadolivre.com.br/produto',offer_id:'MLB1',
      channel:'Instagram Stories',source:'Mercado Livre'})});
  const response=await worker.fetch(request,env({ALLOWED_DESTINATION_HOSTS:'mercadolivre.com.br,meli.la'}));
  assert.equal(response.status,201);
});

test('mantém links antigos válidos durante a transição',async()=>{
  let selected;
  const DB={prepare(sql){return {bind(slug){if(sql.includes('SELECT destination')) selected=slug;return this;},
    async first(){return {destination:'https://shopee.com.br/oferta'};},
    async run(){return {meta:{changes:1}};}};}};
  const response=await worker.fetch(
    new Request('https://go.canaltabarato.com.br/abcdef0123456789'),env({DB}));
  assert.equal(response.status,302);
  assert.equal(selected,'abcdef0123456789');
});

test('deduplica cliques repetidos sem impedir o redirecionamento',async()=>{
  const events=new Set();let clicks=0;
  const DB={prepare(sql){return {args:[],bind(...args){this.args=args;return this;},
    async first(){return {destination:'https://shopee.com.br/oferta'};},
    async run(){
      if(sql.includes('INSERT OR IGNORE INTO abuse_events')){
        const fresh=!events.has(this.args[0]);events.add(this.args[0]);return {meta:{changes:fresh?1:0}};
      }
      if(sql.includes('INSERT INTO clicks')) clicks+=1;
      return {meta:{changes:1}};
    }};}};
  const request=()=>new Request('https://go.canaltabarato.com.br/abcdefgh',{headers:{
    'CF-Connecting-IP':'203.0.113.10','User-Agent':'test',
  }});
  assert.equal((await worker.fetch(request(),env({DB}))).status,302);
  assert.equal((await worker.fetch(request(),env({DB}))).status,302);
  assert.equal(clicks,1);
});

test('limita o corpo real da criação de link',async()=>{
  const request=new Request('https://go.canaltabarato.com.br/api/links',{method:'POST',
    headers:{Authorization:`Bearer ${'a'.repeat(32)}`,'Content-Type':'application/json'},
    body:JSON.stringify({destination:'https://shopee.com.br/x',offer_id:'1',channel:'x',
      source:'x',padding:'x'.repeat(17_000)})});
  assert.equal((await worker.fetch(request,env())).status,413);
});

test('rejeita destino não autorizado e intervalo inválido',async()=>{
  const link=new Request('https://go.canaltabarato.com.br/api/links',{method:'POST',
    headers:{Authorization:`Bearer ${'a'.repeat(32)}`,'Content-Type':'application/json'},
    body:JSON.stringify({destination:'https://fraude.example/x',offer_id:'1',channel:'x',source:'x'})});
  assert.equal((await worker.fetch(link,env())).status,400);
  const stats=new Request('https://go.canaltabarato.com.br/api/stats?start=20&end=10',
    {headers:{Authorization:`Bearer ${'a'.repeat(32)}`}});
  assert.equal((await worker.fetch(stats,env())).status,400);
});

test('relatório cruza loja e canal sem guardar dados pessoais',async()=>{
  const DB={prepare(sql){return {bind(){return this;},async all(){
    if(sql.includes('GROUP BY l.channel,l.source')) return {results:[
      {channel:'Telegram',source:'Amazon',quantity:2},
      {channel:'X',source:'Mercado Livre',quantity:1},
    ]};
    return {results:[{offer_id:'amazon_A123',quantity:2}]};
  }};}};
  const request=new Request('https://go.canaltabarato.com.br/api/stats?start=1&end=2',
    {headers:{Authorization:`Bearer ${'a'.repeat(32)}`}});
  const body=await (await worker.fetch(request,env({DB}))).json();
  assert.deepEqual(body.by_channel_source,{
    Amazon:{Telegram:2},'Mercado Livre':{X:1},
  });
  assert.equal(JSON.stringify(body).includes('ip'),false);
});

test('não conta a prévia que as redes buscam como clique',async()=>{
  let clicks=0;
  const DB={prepare(sql){return {bind(){return this;},
    async first(){return {destination:'https://shopee.com.br/oferta'};},
    async run(){if(sql.includes('INSERT INTO clicks')) clicks+=1;return {meta:{changes:1}};}};}};
  for(const agent of ['facebookexternalhit/1.1','Twitterbot/1.0','TelegramBot (like TwitterBot)',
    'Mozilla/5.0 (compatible; Bluesky Cardyb/1.1)','WhatsApp/2.23.20.0','']){
    const request=new Request('https://go.canaltabarato.com.br/abcdefgh',{headers:{
      'CF-Connecting-IP':'203.0.113.10','User-Agent':agent}});
    assert.equal((await worker.fetch(request,env({DB}))).status,302);
  }
  assert.equal(clicks,0);
  const pessoa=new Request('https://go.canaltabarato.com.br/abcdefgh',{headers:{
    'CF-Connecting-IP':'203.0.113.11',
    'User-Agent':'Mozilla/5.0 (Linux; Android 13; CUBOT X30) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36'}});
  await worker.fetch(pessoa,env({DB}));
  assert.equal(clicks,1);
});

test('conta só cliques do Brasil e ignora robôs de datacenter',async()=>{
  let clicks=0;
  const DB={prepare(sql){return {bind(){return this;},
    async first(){return {destination:'https://shopee.com.br/oferta'};},
    async run(){if(sql.includes('INSERT INTO clicks')) clicks+=1;return {meta:{changes:1}};}};}};
  const navegador='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36';
  const acessar=(ip,pais,agent=navegador,method='GET')=>worker.fetch(
    new Request('https://go.canaltabarato.com.br/abcdefgh',{method,headers:{
      'CF-Connecting-IP':ip,'CF-IPCountry':pais,'User-Agent':agent}}),env({DB}));
  // Navegador "comum" vindo de datacenter nos EUA ou na Alemanha: não conta.
  await acessar('203.0.113.20','US');
  await acessar('203.0.113.21','DE');
  // Robôs vistos nos acessos reais, mesmo com IP brasileiro.
  for(const agent of ['Mozilla/5.0 (Windows NT 10.0; Win64; x64; trendictionbot0.5.0; trendiction search)',
    'Mozilla/5.0 (compatible; SkyWatch/1.0; +https://github.com/skywatch-bsky)',
    'Mozilla/5.0 (compatible; piiksi/1.0; +https://piiksi.app)','Lightpanda/1.0','Go-http-client/1.1']){
    await acessar('203.0.113.22','BR',agent);
  }
  await acessar('203.0.113.23','BR',navegador,'HEAD');
  assert.equal(clicks,0);
  await acessar('203.0.113.24','BR');
  assert.equal(clicks,1);
});


test('guarda o motivo dos descartes por dia, sem IP nem navegador completo',async()=>{
  const drops=[];let clicks=0;
  const DB={prepare(sql){return {args:[],bind(...args){this.args=args;return this;},
    async first(){return {destination:'https://shopee.com.br/oferta'};},
    async run(){
      if(sql.includes('click_drops')) drops.push(this.args);
      if(sql.includes('INSERT INTO clicks')) clicks+=1;
      return {meta:{changes:1}};
    }};}};
  const acessar=(agent,pais='BR')=>worker.fetch(new Request('https://go.canaltabarato.com.br/abcdefgh',
    {headers:{'CF-Connecting-IP':'203.0.113.30','CF-IPCountry':pais,'User-Agent':agent}}),env({DB}));
  const navegador='Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/130 Mobile Safari/537.36';
  assert.equal((await acessar('TelegramBot (like TwitterBot)')).status,302);
  await acessar(navegador,'US');
  await acessar(navegador);
  assert.equal(clicks,1);
  assert.deepEqual(drops.map(args=>args[1]),['robo:telegrambot','pais:US']);
  assert.match(drops[0][0],/^\d{4}-\d{2}-\d{2}$/);
  assert.equal(JSON.stringify(drops).includes('203.0.113'),false);
});

test('falha ao medir o descarte não derruba o redirecionamento',async()=>{
  const DB={prepare(sql){return {bind(){return this;},
    async first(){return {destination:'https://shopee.com.br/oferta'};},
    async run(){if(sql.includes('click_drops')) throw new Error('D1 fora');return {meta:{changes:1}};}};}};
  const response=await worker.fetch(new Request('https://go.canaltabarato.com.br/abcdefgh',
    {headers:{'User-Agent':'curl/8'}}),env({DB}));
  assert.equal(response.status,302);
});

test('relatório devolve os descartes do período por motivo',async()=>{
  let range=null;
  const DB={prepare(sql){return {bind(...args){if(sql.includes('click_drops')) range=args;return this;},async all(){
    if(sql.includes('click_drops')) return {results:[{reason:'pais:US',quantity:4},{reason:'repetido',quantity:2}]};
    return {results:[]};
  }};}};
  // 08/12/2026 00:00 a 09/12/2026 00:00 no horário de Brasília.
  const start=Date.UTC(2026,11,8,3)/1000,end=Date.UTC(2026,11,9,3)/1000;
  const body=await (await worker.fetch(new Request(
    `https://go.canaltabarato.com.br/api/stats?start=${start}&end=${end}`,
    {headers:{Authorization:`Bearer ${'a'.repeat(32)}`}}),env({DB}))).json();
  assert.deepEqual(body.dropped,{'pais:US':4,repetido:2});
  assert.deepEqual(range,['2026-12-08','2026-12-08']);
});

test('relatório mostra posts e cliques pela hora do post em Brasília',async()=>{
  const {DatabaseSync}=await import('node:sqlite');
  const banco=new DatabaseSync(':memory:');
  banco.exec(`CREATE TABLE links(slug TEXT PRIMARY KEY,destination TEXT,offer_id TEXT,channel TEXT,source TEXT,created_at INTEGER);
    CREATE TABLE clicks(slug TEXT,clicked_at INTEGER);`);
  const h19=Date.UTC(2026,11,8,22,10)/1000, h9=Date.UTC(2026,11,8,12,5)/1000; // 19h10 e 9h05 em Brasília
  banco.prepare('INSERT INTO links VALUES(?,?,?,?,?,?)').run('a','https://x','o1','Telegram','Shopee',h19);
  banco.prepare('INSERT INTO links VALUES(?,?,?,?,?,?)').run('b','https://x','o2','Telegram','Shopee',h19+60);
  banco.prepare('INSERT INTO links VALUES(?,?,?,?,?,?)').run('c','https://x','o3','X','Amazon',h9);
  for(const slug of ['a','a','b']) banco.prepare('INSERT INTO clicks VALUES(?,?)').run(slug,h19+3600);
  const DB={prepare(sql){let args=[];return {bind(...a){args=a;return this;},
    async all(){return {results:banco.prepare(sql).all(...args)};}};}};
  const request=new Request(`https://go.canaltabarato.com.br/api/stats?start=${h9-100}&end=${h19+7200}`,
    {headers:{Authorization:`Bearer ${'a'.repeat(32)}`}});
  const body=await (await worker.fetch(request,env({DB}))).json();
  assert.deepEqual(body.by_post_hour,{9:{links:1,clicks:0},19:{links:2,clicks:3}});
  // Quem não usa a conta por hora pede hours=0 e o banco nem é lido para isso.
  const semHoras=await (await worker.fetch(new Request(`${request.url}&hours=0`,{headers:request.headers}),env({DB}))).json();
  assert.deepEqual(semHoras.by_post_hour,{});assert.equal(semHoras.total,body.total);
});

for(const tabela of ['INTO abuse_events','INTO clicks']){
  test(`falha ao gravar (${tabela}) não derruba o link do visitante`,async()=>{
    const pendentes=[];
    const DB={prepare(sql){return {bind(){return this;},
      async first(){return {destination:'https://shopee.com.br/oferta'};},
      async run(){if(sql.includes(tabela)) throw new Error('D1_ERROR: exceeded write limit');return {meta:{changes:1}};}};}};
    const request=()=>new Request('https://go.canaltabarato.com.br/abcdefgh',{headers:{'CF-Connecting-IP':'203.0.113.10','User-Agent':'test'}});
    for(const ctx of [undefined,{waitUntil:p=>pendentes.push(p)}]){
      const response=await worker.fetch(request(),env({DB}),ctx);
      assert.equal(response.status,302);
      assert.equal(response.headers.get('Location'),'https://shopee.com.br/oferta');
    }
    await Promise.all(pendentes);
  });
}
