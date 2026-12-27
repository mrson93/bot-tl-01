// Regras da página de conteúdo, sem tela. A palavra final é sempre do site e do bot.
export const ERROS={
  link_vazio:'Cole um link que comece com https://.',
  link_desconhecido:'Não reconheci esse link. Use o link de um produto da Shopee, Amazon, Mercado Livre ou AliExpress.',
  link_de_perfil:'Esse link é de um perfil ou lista, não de um produto. Abra o produto e copie o link dele.',
  link_de_anuncio:'Esse link do Mercado Livre é do anúncio de um vendedor. Abra o produto e copie o link da página dele (com /p/MLB).',
  publicacao_em_andamento:'Já há uma publicação em andamento. Espere ela terminar.',
  pedido_mudou:'Essa prévia não vale mais. Busque o produto de novo.',
  previa_velha:'O preço foi conferido há mais de 30 minutos. Busque o produto de novo.',
  thread_mudou:'O texto mudou depois que você abriu a página. Atualize e leia de novo.',
  login_antigo:'Seu login tem mais de 1 hora. Saia, entre de novo e repita.',
  origem_invalida:'O pedido não veio desta página. Atualize e tente de novo.',
  conteudo_indisponivel:'O banco não respondeu agora. Tente em alguns minutos.',
};
export const PREVIA_VALE_S=30*60;

const ETAPAS={
  ler:['A extensão está abrindo a página da loja','Leva 1 ou 2 minutos, com o Brave aberto.'],
  buscar:['O bot está conferindo o preço e montando a prévia','Leva uns 2 minutos; mais, se houver uma rodada em andamento.'],
  publicar:['Pedido enviado: o bot vai publicar','Leva uns 2 minutos. O preço é conferido mais uma vez antes.'],
  publicando:['Publicando nos canais','Leva uns 2 minutos. Pode fechar a página.'],
};
export const esperando=pedido=>Boolean(pedido&&ETAPAS[pedido.estado]);
export const etapa=pedido=>ETAPAS[pedido?.estado]||null;

// Ordem de leitura fixa; canal novo entra no fim em vez de sumir.
export function canaisDaPrevia(canais) {
  const lista=Object.entries(canais||{}).map(([nome,situacao])=>({nome,situacao:String(situacao),sai:situacao==='Vai sair'}));
  return [...lista.filter(c=>c.sai),...lista.filter(c=>!c.sai)];
}
// "✅ publicado" / "❌ falhou" / "⏭ só o Top 5" vêm do bot com o ícone na frente.
export function canaisDoResultado(resultado) {
  return Object.entries(resultado||{}).map(([nome,situacao])=>{const texto=String(situacao);
    return {nome,situacao:texto,ok:texto.startsWith('✅'),falhou:texto.startsWith('❌')};});
}

export function podePublicar(pedido,agora) {
  if(pedido?.estado!=='pronto'||!pedido.previa) return ERROS.pedido_mudou;
  if(!canaisDaPrevia(pedido.previa.canais).some(c=>c.sai)) return 'Nenhum canal pode receber este produto agora.';
  return agora-Number(pedido.previa.lido_em||0)>PREVIA_VALE_S?ERROS.previa_velha:'';
}

export function situacaoDaThread(thread,hoje) {
  if(thread.saiu?.length) return {id:'saiu',texto:`Já saiu: ${thread.saiu.join(', ')}`};
  if(thread.data<hoje) return {id:'passou',texto:'A data passou'};
  const aprovada=thread.decisao?thread.decisao==='aprovada':thread.aprovada;
  if(aprovada) return {id:'aprovada',texto:'Aprovada'};
  return thread.decisao==='cancelada'?{id:'cancelada',texto:'Cancelada'}:{id:'espera',texto:'Espera sua aprovação'};
}
