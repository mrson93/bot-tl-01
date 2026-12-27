// Pedidos da página de Conteúdo do painel (/admin/conteudo): quando há um
// esperando o bot (prévia ou publicação), pede uma rodada só para ele.
export const ESPERA_S = 5 * 60;         // sem resposta nesse tempo, pede outra rodada
export const MAX_DISPAROS = 3;
const VALE_S = 20 * 60;                 // igual ao prazo do site (site/functions/_conteudo.js)

export async function runConteudo(env, agora, disparar) {
  const db = env.MONITOR_DB;
  if (!db) return false;
  let pedido;
  try {
    pedido = await db.prepare("SELECT id FROM conteudo_pedidos WHERE estado IN ('buscar','publicar') AND mudou_em>=? "
      + "AND disparos<? AND (disparado_em IS NULL OR disparado_em<=?) ORDER BY id LIMIT 1")
      .bind(agora - VALE_S, MAX_DISPAROS, agora - ESPERA_S).first();
  } catch {
    return false;                       // tabela ainda não criada, ou cota do banco estourada
  }
  if (!pedido) return false;
  // Anota antes de disparar: melhor esperar 5 minutos do que rodar em dobro.
  await db.prepare("UPDATE conteudo_pedidos SET disparado_em=?,disparos=disparos+1 WHERE id=?").bind(agora, pedido.id).run();
  await disparar();
  return true;
}
