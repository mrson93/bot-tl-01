// Cupom de ativar do Mercado Livre, lido pela extensão no cartão ou na página do
// produto: {price} é o preço com ele e {off}, quanto ele tira. Só passa se fizer
// sentido perto do preço da oferta; a regra (percentual, teto) é opcional.
export function limparCupomMl(raw,preco){
  if(!raw||typeof raw!=='object'||!(preco>0)) return null;
  const n=(valor,max)=>{const v=Math.round(Number(valor)*100)/100;return Number.isFinite(v)&&v>0&&v<=max?v:null;};
  const price=n(raw.price,preco),off=price?null:n(raw.off,preco);
  if(!price&&!off) return null;
  const saida=price?{price}:{off};
  const percent=n(raw.percent,90),cap=n(raw.cap,100_000),fixed=n(raw.fixed,100_000);
  if(percent){saida.percent=percent;if(cap)saida.cap=cap;}
  else if(fixed) saida.fixed=fixed;
  return saida;
}
