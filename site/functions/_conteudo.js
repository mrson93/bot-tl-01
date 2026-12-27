// Regras do conteúdo pedido no painel, usadas pela rota do dono
// (/api/admin/conteudo) e pela rota do bot e da extensão (/api/conteudo).
//
// Caminho de um pedido:
//   ler (a extensão abre a página: Amazon e Mercado Livre)
//   → buscar (o bot monta a prévia) → pronto (o dono olha)
//   → publicar (o dono confirmou) → publicando (o bot pegou, uma vez só) → feito
// Qualquer etapa pode terminar em erro; "descartado" é a prévia que não serviu.
export const LER_VALE_S=15*60,BUSCAR_VALE_S=20*60,PUBLICAR_VALE_S=20*60,PUBLICANDO_VALE_S=25*60;
// Preço lido há mais tempo que isto não é publicado: o dono busca de novo.
export const PREVIA_VALE_S=30*60;
export const ID_OFERTA=/^(shopee_\d+_\d+|aliexpress_\d{6,20}|amazon_[A-Z0-9]{10}|mercadolivre_MLB\d{6,15})$/;
export const daExtensao=id=>/^(amazon|mercadolivre)_/.test(id);

const VENCIDOS=[
  ['ler',LER_VALE_S,'A extensão não respondeu em 15 minutos. Confira se o Brave está aberto e se a extensão é a 2.7.0 ou mais nova.'],
  ['buscar',BUSCAR_VALE_S,'O bot não respondeu em 20 minutos. Tente de novo daqui a pouco.'],
  ['publicar',PUBLICAR_VALE_S,'O bot não pegou o pedido em 20 minutos. Nada foi publicado.'],
  ['publicando',PUBLICANDO_VALE_S,'A publicação parou no meio. Confira os canais antes de tentar de novo.'],
];

export async function vencer(db,agora) {
  const caso=VENCIDOS.map(()=>'WHEN ? THEN ?').join(' '),quais=VENCIDOS.map(()=>'(estado=? AND mudou_em<?)').join(' OR ');
  await db.prepare(`UPDATE conteudo_pedidos SET erro=CASE estado ${caso} END,estado='erro',mudou_em=? WHERE ${quais}`)
    .bind(...VENCIDOS.flatMap(([estado,,erro])=>[estado,erro]),agora,...VENCIDOS.flatMap(([estado,vale])=>[estado,agora-vale])).run();
}

export function lerJson(texto) {try{return texto?JSON.parse(texto):null;}catch{return null;}}
