import {SITE,footer,head,header,responseHead,responseHtml} from './_site.js';

// "O desconto é de verdade?": cola o link e vê o preço de hoje contra o normal.
export function onRequestGet() {
  const title='O desconto é de verdade? Confira pelo link | Tá Barato';
  const description='Cole o link de um produto da Amazon, do Mercado Livre, da Shopee ou do AliExpress e veja se o preço de hoje está abaixo do normal. Grátis, sem cadastro.';
  return responseHtml(`<!doctype html><html lang="pt-BR"><head>${head({title,description,canonical:`${SITE}/conferir`})}<script src="/conferir.js?v=20261229-1" defer></script></head><body>${header('check')}<main class="alerts-page check-page">
<p class="eyebrow">CONFERIR DESCONTO</p>
<h1>O desconto é de verdade?</h1>
<p class="alerts-lead">Cole o link do produto. A gente compara com os preços que anotou nos últimos 90 dias.</p>
<form id="check-form" class="check-form" novalidate>
<label for="check-link">Link do produto</label>
<input id="check-link" name="link" type="text" inputmode="url" autocomplete="off" maxlength="1500" placeholder="https://" required>
<label for="check-price">Preço que aparece para você <span>(opcional)</span></label>
<input id="check-price" name="preco" type="text" inputmode="decimal" autocomplete="off" maxlength="20" placeholder="Ex.: 199,90">
<button class="alerts-cta" type="submit">Conferir</button>
</form>
<div id="check-result" class="check-result" aria-live="polite"></div>
<noscript><p class="alerts-note">Esta página precisa de JavaScript. Você também pode mandar <b>/conferir</b> com o link no nosso bot do Telegram.</p></noscript>
<h2>Como a gente decide</h2>
<ol class="alerts-steps">
<li><span class="alerts-num" aria-hidden="true">1</span><div><strong>Anotamos o preço todo dia</strong><p>De mais de 3 mil produtos da Amazon, do Mercado Livre, da Shopee e do AliExpress.</p></div></li>
<li><span class="alerts-num" aria-hidden="true">2</span><div><strong>Achamos o preço normal</strong><p>É o do meio entre os dias anotados. Um dia muito caro ou muito barato não muda a conta.</p></div></li>
<li><span class="alerts-num" aria-hidden="true">3</span><div><strong>Comparamos com o de hoje</strong><p>5% ou mais abaixo do normal é preço baixo. 5% ou mais acima é preço alto. Com menos de 7 dias, a gente não opina.</p></div></li>
</ol>
<p class="alerts-note">O preço "de" da loja não entra na conta. Não guardamos o link que você consulta.</p>
</main>${footer()}</body></html>`,200,'public, max-age=3600, stale-while-revalidate=86400');
}

export function onRequestHead(context) {
  return responseHead(onRequestGet(context));
}
