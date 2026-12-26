# Plano: vídeos curtos (Reels) com as melhores ofertas

Ideia tirada dos posts do @dutradotdev (dez/2026): vídeo curto vende mais que
post de texto, o Instagram é a rede que vende, e o foco num nicho ajuda.
Nossas vendas da Shopee confirmam o nicho **casa** (potes, toalhas, lençol,
mop, capas de almofada).

## O que já temos e será reaproveitado
- Ofertas com a queda real medida (média de 30 dias do site) e a reserva da Shopee.
- `story_card.py`: cartão 1080×1920 com foto, preço, logo e link impresso.
- `instagram_stories.py`: publica pela API oficial da Meta, com o token da página.
- Direct automático "responda QUERO" nos Stories (`_instagram_dm.js`, `meta-webhook.js`).
- Links curtos com canal por rede, e o placar semanal das redes.

## Fase 1: o bot gera e posta 2 Reels por dia (este plano)

### 1. Gerador de vídeo (`video_reel.py`)
- 4 cenas verticais de 1080×1920, cada uma com cerca de 3 s e transição suave. O vídeo tem entre 12 e 14 s.
  1. **Gancho:** "ACHADO DE CASA 👀" ou "CAIU DE PREÇO" e a foto grande.
  2. **Foto com zoom lento** e o título curto.
  3. **Preço:** "Média 30 dias R$ X → hoje R$ Y · −Z%". É o nosso diferencial: a queda é medida, não inventada.
  4. **Chamada:** o link curto impresso e "link no perfil · canal Tá Barato no Telegram".
- As cenas são desenhadas com o Pillow, nas mesmas fontes e logo do `story_card`.
- O vídeo é montado com o **ffmpeg**, que já vem instalado no GitHub Actions:
  - formato MP4 H.264, 30 fps;
  - trilha de áudio muda, porque algumas redes recusam vídeo sem trilha;
  - tamanho de 2 a 4 MB.
- Sem narração e sem música na fase 1: custo zero e nenhum risco de direitos autorais.

### 2. Publicação
- **Instagram Reels** pela mesma API dos Stories:
  - o contêiner é `media_type=REELS` com upload direto do arquivo (`upload_type=resumable`), sem precisar hospedar o vídeo;
  - o bot espera o status `FINISHED` e publica;
  - o Reel aparece também no feed (`share_to_feed`).
- **Facebook Reels** da página (`video_reels`) com o mesmo vídeo. É opcional e liga só se o token da página tiver a permissão. O bot confere isso na primeira vez e avisa.
- **YouTube Shorts fica para depois.** A API do YouTube deixa como *privado* todo vídeo enviado por um app não auditado pelo Google, e a auditoria leva semanas. Além disso, o próprio dutra disse que o YouTube "não vende".

### 3. Escolha das ofertas
- Nova campanha `reels`, no mesmo esquema do post do dia, com horários configuráveis. O padrão é **12h e 19h**.
- Os candidatos são ofertas já postadas no dia que cumprem tudo isto:
  - queda real de 20% ou mais (pela média de 30 dias ou pelo histórico);
  - sem selo de desconto inflado;
  - com foto;
  - não estiveram em um Reel nos últimos 14 dias.
- Ofertas de **casa** têm prioridade: cozinha, banho, cama, limpeza, organização e decoração.
- Um vídeo por horário, com controle para não repetir, pelo mesmo mecanismo de campanha.

### 4. Legenda e medição
- **Legenda:** título, preço, a queda e uma chamada para o link no perfil e o canal. Leva no máximo 5 hashtags: `#achadinhos #achadinhosdacasa #ofertas #promoção #casa`.
- **Link impresso no vídeo:** é um link curto com a etiqueta **`reels`**, para o placar das redes mostrar cliques e vendas dos Reels separados dos Stories.
- O relatório do dia ganha a linha "🎬 Reels: N publicados".

### 5. Configuração (variáveis no GitHub)
`REELS_ATIVO` (true) · `REELS_HORAS` ("12,19") · `REELS_POR_DIA` (2) ·
`REELS_FACEBOOK_ATIVO` (true) · `REELS_HASHTAGS`.

### 6. Testes
- **Gerador:** confere o tamanho das cenas, os textos e o comando do ffmpeg. O teste real de montagem só roda onde o ffmpeg estiver instalado.
- **Publicação:** usa respostas falsas da Meta (contêiner, upload, status e publicação), cobrindo falha e nova tentativa.
- **Escolha:** testa prioridade de casa, a regra dos 14 dias, o desconto inflado e o horário.
- Antes de ligar de vez, o bot faz **um Reel de teste real**, com o seu OK.

### O que depende de você
- Na fase 1 do Instagram, nada: o token que já publica Stories pode publicar Reels, porque a permissão é a mesma (`instagram_content_publish`).
- No Facebook Reels, talvez seja preciso marcar uma permissão no app da Meta. Só se o bot avisar.

## Fase 2: "Comente QUERO" nos Reels
- O webhook da Meta passa a receber **comentários**, além das respostas dos Stories.
- Quem comentar QUERO recebe por Direct o link da oferta daquele Reel. A API permite uma resposta privada por comentário, em até 7 dias.
- Reaproveita a tabela e a mensagem que os Stories já usam.
- **Do seu lado:** ativar o campo "comments" no webhook do app da Meta e a permissão de comentários.
- Com isso, a chamada do vídeo passa a ser "Comente QUERO que eu te mando o link".

## Fase 3: depois de medir (2 a 3 semanas)
- **Narração por IA (TTS)** nos vídeos. Tem custo baixo, mas é preciso avisar que é conteúdo sintético quando a voz for realista.
- **Perfil só de "achadinhos da casa"**, se os Reels de casa venderem mais.
- **YouTube Shorts e TikTok**, se valer a pena passar pela auditoria ou aprovação de cada um.

## Riscos
- **Entrega menor:** Instagram e YouTube entregam menos conteúdo repetitivo. Por isso a fase 1 começa com só 2 vídeos por dia e o gancho alterna entre modelos.
- **Tempo da rodada:** montar o vídeo leva alguns segundos e enviar uns 30 s. Roda só nos horários dos Reels.
- **Falha não trava o bot:** um erro na publicação do Reel não afeta as outras redes, só fica registrado no relatório.

## Situação (12/12/2026)
- Fase 1 codada:
  - `video_reel.py` monta o vídeo (as cenas e o ffmpeg vindo do `imageio-ffmpeg`);
  - `reels.py` publica no Instagram e no Facebook;
  - `main.escolher_reel` e `main.publicar_reels_se_preciso` escolhem a oferta e publicam;
  - a campanha manual `reels` está no workflow.
- Os testes estão em `tests/test_reels.py` e incluem a montagem real de um MP4.
- Variáveis ligadas no workflow: `REELS_ATIVO`, `REELS_HORAS`, `REELS_FACEBOOK_ATIVO`, `REELS_HASHTAGS` e também `X_HASHTAG`.
