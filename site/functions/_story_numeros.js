// Link curto impresso no Story: canaltabarato.com.br/237. A API do Instagram não
// aceita figurinha de link, então a pessoa digita. São 900 números em rodízio:
// com 30 Stories por dia, cada um vale por cerca de um mês.
export const NUMERO=/^[1-9]\d{2}$/;
const PRIMEIRO=100,ULTIMO=999;

const semTabela=(error)=>String(error?.message||error).toLowerCase().includes('no such table');

export async function criarNumero(db,{offerId,link,agora=Math.floor(Date.now()/1000)}){
  await db.prepare('CREATE TABLE IF NOT EXISTS story_numeros(numero INTEGER PRIMARY KEY,offer_id TEXT NOT NULL,link TEXT NOT NULL,criado_em INTEGER NOT NULL)').run();
  await db.prepare('CREATE INDEX IF NOT EXISTS story_numeros_criado ON story_numeros(criado_em)').run();
  // Um comando só: dois pedidos ao mesmo tempo não recebem o mesmo número.
  const linha=await db.prepare(`INSERT INTO story_numeros(numero,offer_id,link,criado_em)
    SELECT CASE WHEN ultimo IS NULL OR ultimo>=${ULTIMO} THEN ${PRIMEIRO} ELSE ultimo+1 END,?,?,?
    FROM (SELECT (SELECT numero FROM story_numeros ORDER BY criado_em DESC,numero DESC LIMIT 1) AS ultimo) WHERE true
    ON CONFLICT(numero) DO UPDATE SET offer_id=excluded.offer_id,link=excluded.link,criado_em=excluded.criado_em
    RETURNING numero`).bind(offerId,link,agora).first();
  return linha.numero;
}

export async function lerNumero(db,numero){
  try{
    return await db.prepare('SELECT offer_id,link FROM story_numeros WHERE numero=?').bind(Number(numero)).first();
  }catch(error){
    if(semTabela(error)) return null;
    throw error;
  }
}

/** {link: número} dos Stories recentes, para a página mostrar o mesmo número da arte. */
export async function numerosRecentes(db,desde){
  try{
    const {results}=await db.prepare('SELECT numero,link FROM story_numeros WHERE criado_em>=? ORDER BY criado_em').bind(desde).all();
    return new Map((results||[]).map(r=>[r.link,r.numero]));
  }catch(error){
    if(semTabela(error)) return new Map();
    throw error;
  }
}
