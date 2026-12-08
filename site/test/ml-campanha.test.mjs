import assert from 'node:assert/strict';
import test from 'node:test';
import {DatabaseSync} from 'node:sqlite';
import {horaDeLer,lerCampanha} from '../../extensao-mercadolivre/campanha.js';
import {cleanCampaignCoupon,onRequestPost} from '../functions/api/ml-campanha.js';

// Formato da página /natal (bloco "lightning-scheduled-coupons", 05/12/2026).
const cupom=(id,titulo,categoria,minimo,limite,status,inicio,fim,extra={})=>({campaign_id:id,title:{text:titulo},
  category:categoria,amount:{min_amount:minimo,cap_amount:limite},benefit_mode:'FIXED',status:{id:status},
  start_date:inicio,expiration_date:fim,items:[{image_url:'x'}],...extra});
const pagina=bloco=>`<script>x=1</script><script>_n.ctx.r=${JSON.stringify({appProps:{pageProps:{floxPreloadedState:{
  '@meli/web/flox/FLOX_STATE':{brickStack:{'lightning-scheduled-coupons-1796149624560':{data:bloco}}}}}}})};</script>`;
const html=pagina({
  campaigns:[{campaign_id:14210311,position:8,extra_config:{rescue_date:'2026-12-05T22:00:00Z'}},{campaign_id:14870396,position:1}],
  groupings:[
    {key:'available',coupons:[]},
    {key:'next',coupons:[cupom('14210311','R$ 40 OFF','Em TODO O SITE','Compra mínima R$ 199','Limite de desconto R$ 40',
      'AVAILABLE','2026-12-06T03:00:00Z','2026-12-06T12:00:00Z',{rescue_date:'2026-12-05T22:00:00Z'})]},
    {key:'finished',coupons:[
      cupom('14870396','15% OFF','Em SOM, VÍDEO E ELETRO','Compra mínima R$ 500','Limite de desconto R$ 100','NO_BUDGET','2026-12-05T12:00:00Z','2026-12-05T15:00:00Z'),
      cupom('14870396','15% OFF','Em SOM, VÍDEO E ELETRO','Compra mínima R$ 500','Limite de desconto R$ 100','NO_BUDGET','2026-12-05T12:00:00Z','2026-12-05T15:00:00Z'),
      cupom('999','Frete grátis','Em tudo','','','AVAILABLE','2026-12-05T12:00:00Z','2026-12-05T15:00:00Z'),
    ]},
  ],
});
const s=iso=>Date.parse(iso)/1000;

test('extensão: lê os cupons da campanha com horários de resgate e de uso',()=>{
  const cupons=lerCampanha(html);
  assert.deepEqual(cupons.map(c=>c.id),['14210311','14870396']);
  const [futuro,relampago]=cupons;
  assert.equal(futuro.category,'TODO O SITE');
  assert.equal(futuro.min_value,199);
  assert.equal(futuro.cap_value,40);
  assert.equal(futuro.status,'AVAILABLE');
  assert.equal(futuro.rescue_at,s('2026-12-05T22:00:00Z'));
  assert.equal(futuro.starts_at,s('2026-12-06T03:00:00Z'));
  // Relâmpago: resgata quando começa.
  assert.equal(relampago.rescue_at,relampago.starts_at);
  assert.equal(relampago.status,'NO_BUDGET');
  assert.deepEqual(lerCampanha('<html>sem dados</html>'),[]);
});

test('extensão: lê a cada 15 min e, perto de um horário, a cada minuto',()=>{
  const evento=s('2026-12-08T16:00:00Z');
  assert.equal(horaDeLer([],0,evento),true);
  assert.equal(horaDeLer([evento],evento-3600,evento-3500),false);
  assert.equal(horaDeLer([evento],evento-3600,evento-3600+15*60),true);
  assert.equal(horaDeLer([evento],evento-6*60,evento-5*60),true, '5 min antes');
  assert.equal(horaDeLer([evento],evento-30,evento),false, 'menos de 1 min da última');
  assert.equal(horaDeLer([evento],evento+20*60,evento+21*60),true, 'acompanha se esgotou');
  assert.equal(horaDeLer([evento],evento+40*60,evento+41*60),false);
});

test('site: cupom sem OFF, sem horários ou com resgate depois do início é ajustado ou descartado',()=>{
  const bom={id:'14210311',title:'R$ 40 OFF',category:'TODO O SITE',status:'AVAILABLE',rescue_at:1_796_522_400,starts_at:1_796_540_400,expires_at:1_796_572_800};
  assert.ok(cleanCampaignCoupon(bom));
  assert.equal(cleanCampaignCoupon({...bom,title:'Frete grátis'}),null);
  assert.equal(cleanCampaignCoupon({...bom,expires_at:null}),null);
  assert.equal(cleanCampaignCoupon({...bom,status:'x y'}),null);
  assert.equal(cleanCampaignCoupon({...bom,rescue_at:bom.starts_at+60}).resgate_em,bom.starts_at);
  assert.equal(cleanCampaignCoupon({...bom,rescue_at:null}).resgate_em,bom.starts_at);
});

function d1(){
  const banco=new DatabaseSync(':memory:');
  return {banco,prepare(sql){let a=[];return {bind(...x){a=x;return this;},async run(){banco.prepare(sql).run(...a);return {};},
    async first(){return banco.prepare(sql).get(...a)??null;},async all(){return {results:banco.prepare(sql).all(...a)};}};}};
}
const req=(token,corpo)=>new Request('https://x/api/ml-campanha',{method:'POST',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify(corpo)});

test('site: guarda os cupons e marca a hora em que esgotou, sem apagar o que o radar já postou',async t=>{
  const env={DB:d1(),ML_LIST_TOKEN:'token-da-extensao-ml'};
  const agora=s('2026-12-05T12:30:00Z');
  t.mock.timers.enable({apis:['Date'],now:agora*1000});
  const c={id:'14870396',title:'15% OFF',category:'SOM, VÍDEO E ELETRO',min_text:'Compra mínima R$ 500',cap_text:'Limite de desconto R$ 100',
    min_value:500,status:'AVAILABLE',rescue_at:s('2026-12-05T12:00:00Z'),starts_at:s('2026-12-05T12:00:00Z'),expires_at:s('2026-12-05T15:00:00Z')};
  assert.equal((await onRequestPost({request:req('outro',{coupons:[c]}),env})).status,401);
  assert.equal((await onRequestPost({request:req('token-da-extensao-ml',{coupons:[c]}),env})).status,201);
  env.DB.banco.exec("UPDATE ml_campanha SET lembrete_msg=41,liberado=1");
  t.mock.timers.setTime((agora+300)*1000);
  await onRequestPost({request:req('token-da-extensao-ml',{coupons:[{...c,status:'NO_BUDGET'}]}),env});
  t.mock.timers.setTime((agora+900)*1000);
  await onRequestPost({request:req('token-da-extensao-ml',{coupons:[{...c,status:'NO_BUDGET'}]}),env});
  const linha=env.DB.banco.prepare('SELECT * FROM ml_campanha').get();
  assert.equal(linha.status,'NO_BUDGET');
  assert.equal(linha.esgotado_em,agora+300, 'primeira vez que viu esgotado');
  assert.equal(linha.lembrete_msg,41);
  assert.equal(linha.liberado,1);
  assert.equal(linha.categoria,'SOM, VÍDEO E ELETRO');
});

test('extensão: a cada 2 min nos 15 min antes de toda hora cheia, das 7h às 23h',()=>{
  const as=(iso)=>s(iso);
  // 11h50 BRT (14h50Z): última leitura há 2 min -> lê; há 1 min -> espera.
  assert.equal(horaDeLer([],as('2026-12-08T14:48:00Z'),as('2026-12-08T14:50:00Z')),true);
  assert.equal(horaDeLer([],as('2026-12-08T14:49:00Z'),as('2026-12-08T14:50:00Z')),false);
  // 11h40 BRT: fora da janela, segue os 15 min.
  assert.equal(horaDeLer([],as('2026-12-08T14:36:00Z'),as('2026-12-08T14:40:00Z')),false);
  // 03h50 BRT (madrugada): fora da janela.
  assert.equal(horaDeLer([],as('2026-12-08T06:47:00Z'),as('2026-12-08T06:50:00Z')),false);
  // 23h50 BRT: dentro (cupom da meia-noite).
  assert.equal(horaDeLer([],as('2026-12-09T02:47:00Z'),as('2026-12-09T02:50:00Z')),true);
});
