// Regras da página de controles, sem tela. A palavra final é sempre do Worker;
// aqui é só para avisar antes de enviar.
const DIAS=['seg','ter','qua','qui','sex','sáb','dom'];
export const nomeDoDia=dia=>DIAS[dia];
export const HORAS=[...Array.from({length:18},(_,i)=>i+6),0];
const lista=valor=>String(valor).split(',').filter(Boolean).map(Number);

export function normalizar(ajuste,valor) {
  if(Array.isArray(valor)) return [...new Set(valor.map(Number))].sort((a,b)=>a-b).join(',');
  if(typeof valor==='boolean') return String(valor);
  const texto=String(valor).trim().replace(',','.');
  return texto!==''&&Number.isFinite(Number(texto))&&!['hours','weekdays'].includes(ajuste.tipo)?String(Number(texto)):texto;
}

export function mostrar(ajuste,valor) {
  if(ajuste.tipo==='boolean') return valor==='true'?'Ativo':'Desativado';
  if(ajuste.tipo==='weekdays') return lista(valor).map(d=>DIAS[d]??d).join(', ');
  if(ajuste.tipo==='hours') return lista(valor).map(h=>`${h}h`).join(', ');
  if(['startHour','endHour'].includes(ajuste.tipo)||ajuste.chave==='RELATORIO_HORA') return `${valor}h`;
  if(ajuste.tipo==='distribution') return `${valor}%`;
  return String(valor).replace('.',',');
}

// As dicas do Telegram ensinam a digitar listas; aqui são botões.
export function dica(ajuste) {
  if(!['hours','weekdays'].includes(ajuste.tipo)) return ajuste.dica;
  const frases=ajuste.dica.split(/(?<=\.) /).filter(frase=>!/vírgula|Use números/.test(frase));
  return [ajuste.tipo==='hours'?'Toque nas horas (até 12).':'Toque nos dias.',...frases].join(' ');
}

// Devolve a frase do problema, ou '' quando pode enviar.
export function problema(ajuste,valor) {
  if(ajuste.tipo==='boolean'||ajuste.tipo==='choice') return '';
  if(ajuste.tipo==='weekdays') return valor?'':'Escolha pelo menos um dia.';
  if(ajuste.tipo==='hours') return !valor?'Escolha pelo menos uma hora.':lista(valor).length>12?'Escolha no máximo 12 horas.':'';
  const n=Number(valor);
  if(valor===''||!Number.isFinite(n)) return 'Digite um número.';
  if(['integer','distribution'].includes(ajuste.tipo)&&!Number.isInteger(n)) return 'Use um número inteiro.';
  if(ajuste.min!==undefined&&n<ajuste.min) return `O mínimo é ${mostrar(ajuste,String(ajuste.min))}.`;
  if(ajuste.max!==undefined&&n>ajuste.max) return `O máximo é ${mostrar(ajuste,String(ajuste.max))}.`;
  return '';
}

export const somaDasLojas=(ajustes,valores)=>ajustes.filter(a=>a.tipo==='distribution').reduce((soma,a)=>soma+(Number(valores[a.chave]??a.valor)||0),0);

// valores: {CHAVE: novo valor}. Só o que mudou de verdade, com De e Para.
export function mudancas(estado,valores) {
  const saida=[],{modo}=estado,novo=valores.BOT_MODE;
  if(novo&&novo!==modo.valor) {const nome=v=>modo.opcoes.find(o=>o.valor===v)?.nome||v;saida.push({chave:'BOT_MODE',nome:'Ritmo do bot',antes:modo.valor,depois:novo,de:nome(modo.valor),para:nome(novo),erro:''});}
  for(const a of estado.ajustes) {
    if(!(a.chave in valores)||valores[a.chave]===a.valor) continue;
    saida.push({chave:a.chave,nome:a.nome,antes:a.valor,depois:valores[a.chave],de:mostrar(a,a.valor),para:mostrar(a,valores[a.chave]),erro:problema(a,valores[a.chave])});
  }
  return saida;
}

// Problemas que envolvem mais de um ajuste.
export function problemasGerais(estado,valores) {
  const lista=[],distribuicao=estado.ajustes.filter(a=>a.tipo==='distribution');
  if(distribuicao.some(a=>a.chave in valores&&valores[a.chave]!==a.valor)) {const soma=somaDasLojas(estado.ajustes,valores);if(soma!==100) lista.push(`Os percentuais das lojas somam ${soma}%. Precisam somar 100%.`);}
  const lojas=estado.ajustes.filter(a=>['SHOPEE_ATIVA','ALIEXPRESS_ATIVA','AMAZON_ATIVA','MERCADOLIVRE_ATIVA'].includes(a.chave));
  if(lojas.length&&lojas.every(a=>(valores[a.chave]??a.valor)!=='true')) lista.push('Pelo menos uma loja precisa ficar ativa.');
  return lista;
}

export const pedido=lista=>({itens:Object.fromEntries(lista.map(m=>[m.chave,m.depois])),antes:Object.fromEntries(lista.map(m=>[m.chave,m.antes]))});

export const ERROS={login_antigo:'Seu login tem mais de 1 hora. Saia, entre de novo e repita a alteração.',pedido_em_andamento:'Ainda há uma alteração sendo aplicada. Espere um minuto e tente de novo.',
  controles_indisponiveis:'Os controles estão fora do ar agora. Pelo Telegram, os ajustes continuam funcionando.',origem_invalida:'Abra o painel pelo endereço canaltabarato.com.br e tente de novo.'};
