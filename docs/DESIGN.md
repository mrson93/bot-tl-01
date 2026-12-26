# Guia de design do Tá Barato

Regras para qualquer imagem, página ou logo do projeto. Uma fonte só: as
[Human Interface Guidelines da Apple](https://developer.apple.com/design/human-interface-guidelines/).
Não misturar com Material (Google), Fluent (Microsoft) ou Carbon (IBM): cada um
resolve espaço e cor de um jeito, e juntos deixam o visual confuso.

Os valores moram em `design.py` (artes) e `site/public/styles.css` (site). Se um
número mudar lá, atualize aqui.

## O que a Apple pede e como fazemos

| Princípio da Apple | Regra do Tá Barato |
|---|---|
| Conteúdo na frente da marca ([Branding](https://developer.apple.com/design/human-interface-guidelines/branding)) | O produto é o maior elemento. O logo que aparece na oferta é o da loja; o nosso só entra em capas e Stories gerais |
| O mais importante primeiro ([Layout](https://developer.apple.com/design/human-interface-guidelines/layout)) | Ordem fixa: loja, nome, preço, preço anterior e queda, foto, como comprar, aviso |
| Cada cor com um significado só ([Color](https://developer.apple.com/design/human-interface-guidelines/color)) | Vermelho = queda de preço. Amarelo = número do Top 5. Nada mais usa essas cores nas artes de oferta |
| Informação nunca só pela cor (idem) | A queda sai escrita ("46% menor"), além do vermelho |
| Texto legível, sem peso fino ([Typography](https://developer.apple.com/design/human-interface-guidelines/typography)) | Inter Medium, SemiBold e Bold. Nada abaixo de 28 px numa arte de 1080 px, menos o `#ad` (22 px) |
| Ícone simples, com poucas formas ([App icons](https://developer.apple.com/design/human-interface-guidelines/app-icons)) | Logo reconhecível em 32 px, centrada, sem frase dentro |

## Cores

| Nome | Valor | Uso |
|---|---|---|
| Branco | `#FFFFFF` | Fundo de toda arte |
| Tinta | `#161616` | Nome, preço e textos principais |
| Cinza texto | `#6E6E73` | Preço anterior e avisos |
| Cinza fundo | `#F5F5F7` | Caixa do link |
| Vermelho | `#E3161E` | Só a queda de preço |
| Amarelo | `#FFC400` | Só o número do Top 5 |
| Amarelo da marca | `#FFCB05` | Logo, topo e rodapé do site |
| Vermelho da marca | `#D6121A` | Logo e botão do topo do site ao passar o mouse |

A arte de cupom é a exceção aprovada: tem uma tarja na cor da loja.

Contraste medido (mínimo de 4,5 para texto comum):

- Tinta no branco 18,1; tinta no amarelo 11,3; cinza texto no branco 5,1;
  vermelho no branco 4,8; cinza texto no cinza fundo 4,7. Todos passam.
- **Vermelho no amarelo 3,0 e amarelo no branco 1,6: não usar em texto.**

## Texto

- Letra: Inter. Título e preço em Bold ou SemiBold, com as letras mais juntas.
- Nome do produto: até 2 linhas, sem palavra sozinha na última.
- Título que chega em MAIÚSCULAS ganha inicial maiúscula em cada palavra;
  siglas e medidas ficam como estão (`design.titulo_legivel`).
- Avisos que mudam a compra (Pix, app, Prime, cupom) ficam na própria arte.

## Tamanhos

| Peça | Tamanho | Área segura |
|---|---|---|
| Feed (X, Facebook, Bluesky) | 1080 × 1350 | 72 px dos lados |
| Story e Top 5 | 1080 × 1920 | 72 px dos lados; nada acima de 230 nem abaixo de 1650 |
| Foto de perfil | 1080 × 1080 | A rede corta em círculo: tudo dentro dos 66% centrais |

## Não fazer

- Sombra falsa, degradê, emoji ou enfeite na arte.
- Foto cortada ou esticada. O produto aparece inteiro.
- Mudar cor ou proporção do logo de uma loja.
- Mais de um destaque colorido por arte.
- Opinião ou experiência inventada sobre o produto.

## Conferir antes de publicar

1. Gerar a arte com um produto real e olhar a imagem, não só os testes.
2. Reduzir para a largura de um celular (cerca de 390 px) e ler tudo.
3. Testar um nome longo, um preço alto e uma foto vertical.
4. Conferir `#ad`, data do preço e link com o código de afiliado.
5. Em página do site: ver em celular e em computador.

## O que ainda foge deste guia

Os vídeos (`video_reel.py`) e os anúncios (`criativos_anuncio.py`) ainda usam o
amarelo da marca como fundo ou destaque.

O topo e o rodapé do site já usam o amarelo da marca. O resto tem outra
identidade: fundo creme `#F6F3EB`, laranja `#FF5A1F` e textos de 10 px (o mínimo
da Apple no celular é 11, e o recomendado é 17). Aproximar o site das artes é um
trabalho à parte.
