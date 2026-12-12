import {safeUrl} from './_lib.js';

// Listas dos carrosséis do Instagram (página /achados, link da bio).
export const LINK_HOSTS='canaltabarato.com.br,shopee.com.br,amazon.com.br,amzn.to,mercadolivre.com.br';
export const IMAGEM_HOSTS='susercontent.com,media-amazon.com,ssl-images-amazon.com,mlstatic.com';
export const GUARDAR=30;

const texto=(v,limite)=>String(v??'').replace(/[<>]/g,'').replace(/\s+/g,' ').trim().slice(0,limite);
const numero=(v)=>{const n=Number(v);return Number.isFinite(n)&&n>0?Math.round(n*100)/100:null;};

export function limparItem(item,i){
  const link=safeUrl(item?.link,LINK_HOSTS);
  const titulo=texto(item?.titulo,140);
  const preco=numero(item?.preco);
  if(!link||!titulo||!preco) return null;
  const queda=Number(item?.queda);
  return {n:i+1,titulo,preco,antes:numero(item?.antes),
    queda:Number.isInteger(queda)&&queda>0&&queda<95?queda:null,media_30d:item?.media_30d===true,
    loja:texto(item?.loja,30),imagem:safeUrl(item?.imagem,IMAGEM_HOSTS)||'',link};
}

export function limparLista(corpo){
  const id=String(corpo?.id||'');
  if(!/^\d{10}-[a-z0-9]{2,20}$/.test(id)) return null;
  const tema=texto(corpo?.tema,80);
  const itens=(Array.isArray(corpo?.itens)?corpo.itens.slice(0,10):[]).map(limparItem);
  if(!tema||!itens.length||itens.some(i=>!i)) return null;
  const criado=Number(corpo?.criado_em);
  return {id,tema,criado_em:Number.isInteger(criado)&&criado>0?criado:Math.floor(Date.now()/1000),itens};
}

export async function garantirTabela(db){
  await db.prepare('CREATE TABLE IF NOT EXISTS achados(id TEXT PRIMARY KEY,tema TEXT NOT NULL,criado_em INTEGER NOT NULL,itens TEXT NOT NULL)').run();
}
