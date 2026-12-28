CREATE TABLE IF NOT EXISTS offers (id TEXT PRIMARY KEY,title TEXT NOT NULL,price REAL NOT NULL,original_price REAL,discount REAL NOT NULL DEFAULT 0,rating REAL,sales INTEGER,shop TEXT,image_url TEXT NOT NULL,destination TEXT NOT NULL,source TEXT NOT NULL,category TEXT,published_at INTEGER NOT NULL,coupon_code TEXT,coupon_condition TEXT,coupon_expires_at INTEGER,payment_label TEXT,cataloged_at INTEGER,last_checked_at INTEGER,last_seen_at INTEGER,availability TEXT NOT NULL DEFAULT 'active',refresh_failures INTEGER NOT NULL DEFAULT 0,price_changed_at INTEGER);
CREATE INDEX IF NOT EXISTS idx_offers_published ON offers(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_offers_category_published ON offers(category,published_at DESC);
CREATE INDEX IF NOT EXISTS idx_offers_shop_published ON offers(shop,published_at DESC);
CREATE INDEX IF NOT EXISTS idx_offers_availability_checked ON offers(availability,last_checked_at);
CREATE INDEX IF NOT EXISTS idx_offers_cataloged ON offers(cataloged_at DESC);
CREATE TABLE IF NOT EXISTS clicks (offer_id TEXT NOT NULL,clicked_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_site_clicks_time ON clicks(clicked_at);
CREATE TABLE IF NOT EXISTS coupons (id TEXT PRIMARY KEY,source TEXT NOT NULL,code TEXT NOT NULL,title TEXT,kind TEXT NOT NULL DEFAULT 'code',condition TEXT,destination TEXT NOT NULL,active_at INTEGER,expires_at INTEGER,published_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_coupons_expires_published ON coupons(expires_at,published_at DESC);
CREATE TABLE IF NOT EXISTS store_links (slug TEXT PRIMARY KEY,name TEXT NOT NULL,destination TEXT NOT NULL,updated_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS offer_prices (offer_id TEXT NOT NULL,observed_on TEXT NOT NULL,price REAL NOT NULL,observed_at INTEGER NOT NULL,PRIMARY KEY (offer_id,observed_on));
CREATE INDEX IF NOT EXISTS idx_offer_prices_offer_time ON offer_prices(offer_id,observed_at DESC);
CREATE TABLE IF NOT EXISTS offer_feedback (offer_id TEXT NOT NULL,kind TEXT NOT NULL,quantity INTEGER NOT NULL DEFAULT 0,updated_at INTEGER NOT NULL,PRIMARY KEY (offer_id,kind));
CREATE TABLE IF NOT EXISTS page_views_daily (observed_on TEXT NOT NULL,path TEXT NOT NULL,quantity INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (observed_on,path));
CREATE INDEX IF NOT EXISTS idx_page_views_daily_date ON page_views_daily(observed_on);
CREATE TABLE IF NOT EXISTS traffic_sources_daily (observed_on TEXT NOT NULL,source TEXT NOT NULL,landing_path TEXT NOT NULL,quantity INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (observed_on,source,landing_path));
CREATE INDEX IF NOT EXISTS idx_traffic_sources_daily_date ON traffic_sources_daily(observed_on);
CREATE TABLE IF NOT EXISTS story_assets (id TEXT PRIMARY KEY,image BLOB NOT NULL,created_at INTEGER NOT NULL,expires_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_story_assets_expires ON story_assets(expires_at);
CREATE TABLE IF NOT EXISTS instagram_story_offers (media_id TEXT PRIMARY KEY,container_id TEXT NOT NULL,offer_id TEXT,title TEXT NOT NULL,price REAL,link TEXT NOT NULL,published_at INTEGER NOT NULL,expires_at INTEGER NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS idx_instagram_story_offers_container ON instagram_story_offers(container_id);
CREATE INDEX IF NOT EXISTS idx_instagram_story_offers_time ON instagram_story_offers(published_at DESC);
CREATE TABLE IF NOT EXISTS instagram_dm_events (event_hash TEXT PRIMARY KEY,status TEXT NOT NULL,created_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_instagram_dm_events_time ON instagram_dm_events(created_at);
CREATE TABLE IF NOT EXISTS instagram_story_clicks_daily (observed_on TEXT NOT NULL,media_id TEXT NOT NULL,offer_id TEXT NOT NULL,quantity INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (observed_on,media_id,offer_id));
CREATE INDEX IF NOT EXISTS idx_instagram_story_clicks_date ON instagram_story_clicks_daily(observed_on);
CREATE TABLE IF NOT EXISTS abuse_events (event_key TEXT PRIMARY KEY,expires_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_abuse_events_expires ON abuse_events(expires_at);
CREATE TABLE IF NOT EXISTS blog_posts (id TEXT PRIMARY KEY,slug TEXT NOT NULL UNIQUE,title TEXT NOT NULL,excerpt TEXT NOT NULL,body_markdown TEXT NOT NULL,cover_image_url TEXT,category TEXT,status TEXT NOT NULL DEFAULT 'draft',meta_title TEXT,meta_description TEXT,published_at INTEGER,created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_blog_posts_status_published ON blog_posts(status,published_at DESC);
CREATE TABLE IF NOT EXISTS blog_post_offers (post_id TEXT NOT NULL,offer_id TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (post_id,offer_id),FOREIGN KEY (post_id) REFERENCES blog_posts(id) ON DELETE CASCADE,FOREIGN KEY (offer_id) REFERENCES offers(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_blog_post_offers_post ON blog_post_offers(post_id,position);
CREATE TABLE IF NOT EXISTS blog_post_products (post_id TEXT NOT NULL,id TEXT NOT NULL,name TEXT NOT NULL,brand TEXT,summary TEXT,image_url TEXT,affiliate_url TEXT NOT NULL,price_label TEXT,price_checked_at INTEGER,specs_json TEXT NOT NULL DEFAULT '{}',position INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (post_id,id),FOREIGN KEY (post_id) REFERENCES blog_posts(id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_blog_post_products_post ON blog_post_products(post_id,position);
CREATE TABLE IF NOT EXISTS blog_product_links (post_id TEXT NOT NULL,product_id TEXT NOT NULL,id TEXT NOT NULL,store TEXT NOT NULL,label TEXT NOT NULL,affiliate_url TEXT NOT NULL,position INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (post_id,product_id,id),FOREIGN KEY (post_id,product_id) REFERENCES blog_post_products(post_id,id) ON DELETE CASCADE);
CREATE INDEX IF NOT EXISTS idx_blog_product_links_product ON blog_product_links(post_id,product_id,position);
CREATE TABLE IF NOT EXISTS editorial_metrics_daily (observed_on TEXT NOT NULL,post_slug TEXT NOT NULL,product_id TEXT NOT NULL,store TEXT NOT NULL DEFAULT '',placement TEXT NOT NULL,source TEXT NOT NULL,event_type TEXT NOT NULL CHECK(event_type IN ('view','click')),quantity INTEGER NOT NULL DEFAULT 0,PRIMARY KEY (observed_on,post_slug,product_id,store,placement,source,event_type));
CREATE INDEX IF NOT EXISTS idx_editorial_metrics_date ON editorial_metrics_daily(observed_on);
CREATE TABLE IF NOT EXISTS catalog_search_daily(observed_on TEXT NOT NULL,source TEXT NOT NULL,device TEXT NOT NULL,outcome TEXT NOT NULL CHECK(outcome IN ('results','empty')),quantity INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(observed_on,source,device,outcome));
CREATE INDEX IF NOT EXISTS idx_catalog_search_date ON catalog_search_daily(observed_on);
CREATE TABLE IF NOT EXISTS alert_subscriptions (chat_id TEXT NOT NULL,keyword TEXT NOT NULL,created_at INTEGER NOT NULL,PRIMARY KEY (chat_id,keyword));
CREATE TABLE IF NOT EXISTS alert_deliveries (chat_id TEXT NOT NULL,offer_id TEXT NOT NULL,sent_at INTEGER NOT NULL,PRIMARY KEY (chat_id,offer_id));
CREATE INDEX IF NOT EXISTS idx_alert_deliveries_sent ON alert_deliveries(chat_id,sent_at);
CREATE TABLE IF NOT EXISTS amazon_list_pages (list_id TEXT NOT NULL,idx INTEGER NOT NULL,html TEXT NOT NULL,captured_at INTEGER NOT NULL,PRIMARY KEY (list_id,idx));
CREATE INDEX IF NOT EXISTS idx_clicks_offer_time ON clicks(offer_id,clicked_at);
CREATE INDEX IF NOT EXISTS idx_offers_category_discount ON offers(category,discount DESC);
CREATE INDEX IF NOT EXISTS idx_offers_category_checked ON offers(category,COALESCE(last_checked_at,published_at) DESC);
CREATE INDEX IF NOT EXISTS idx_offers_shop_checked ON offers(shop,COALESCE(last_checked_at,published_at) DESC);

-- Monitor de preços (migração 0022).
CREATE TABLE IF NOT EXISTS monitor_produtos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  loja TEXT NOT NULL CHECK (loja IN ('amazon','mercadolivre','shopee')),
  id_produto TEXT NOT NULL,
  tipo TEXT,
  nome TEXT,
  categoria TEXT,
  link_afiliado TEXT,
  imagem TEXT,
  ativo INTEGER NOT NULL DEFAULT 1,
  canal INTEGER NOT NULL DEFAULT 1,
  criado_em INTEGER NOT NULL,
  UNIQUE (loja, id_produto)
);
CREATE TABLE IF NOT EXISTS monitor_leituras (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER NOT NULL,
  preco REAL,
  preco_antigo REAL,
  disponivel INTEGER NOT NULL,
  lido_em INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_monitor_leituras_produto ON monitor_leituras (produto_id, lido_em);
CREATE TABLE IF NOT EXISTS monitor_posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  produto_id INTEGER NOT NULL,
  preco REAL NOT NULL,
  motivo TEXT NOT NULL,
  postado_em INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_monitor_posts_produto ON monitor_posts (produto_id, postado_em);
CREATE INDEX IF NOT EXISTS idx_monitor_posts_data ON monitor_posts (postado_em);
CREATE TABLE IF NOT EXISTS monitor_fila (
  produto_id INTEGER PRIMARY KEY,
  preco REAL NOT NULL,
  entrou_em INTEGER NOT NULL
);

-- Alertas de preço do bot público (migração 0023).
CREATE TABLE IF NOT EXISTS alerta_precos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  chat_id TEXT NOT NULL,
  produto_id INTEGER NOT NULL,
  preco_alvo REAL,
  ativo INTEGER NOT NULL DEFAULT 1,
  criado_em INTEGER NOT NULL,
  expira_em INTEGER NOT NULL,
  ultimo_aviso_em INTEGER,
  ultimo_aviso_preco REAL,
  avisar_menor INTEGER NOT NULL DEFAULT 0,
  queda_percent REAL,
  avisar_estoque INTEGER NOT NULL DEFAULT 0,
  preco_base REAL,
  origem TEXT,
  editando_em INTEGER,
  lembrete_em INTEGER,
  UNIQUE (chat_id, produto_id)
);
CREATE INDEX IF NOT EXISTS idx_alerta_precos_produto ON alerta_precos (produto_id, ativo);

-- Avisos de preço entregues (migração 0025).
CREATE TABLE IF NOT EXISTS alerta_avisos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  alerta_id INTEGER NOT NULL,
  chat_id TEXT NOT NULL,
  produto_id INTEGER NOT NULL,
  motivo TEXT NOT NULL,
  preco REAL NOT NULL,
  enviado_em INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerta_avisos_data ON alerta_avisos (enviado_em);

-- Resumo diário do painel administrativo (migração 0038).
CREATE TABLE IF NOT EXISTS relatorio_diario (
  data TEXT PRIMARY KEY,
  dados TEXT NOT NULL,
  texto TEXT,
  atualizado_em INTEGER NOT NULL
);

-- Saúde do bot no painel (migração 0039).
CREATE TABLE IF NOT EXISTS saude_bot (
  id INTEGER PRIMARY KEY CHECK (id=1),
  dados TEXT NOT NULL,
  atualizado_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS uso_d1 (
  dia TEXT PRIMARY KEY,
  lidas INTEGER NOT NULL,
  medido_em INTEGER NOT NULL
);

-- Controles do painel (migração 0040).
CREATE TABLE IF NOT EXISTS controle_estado (
  id INTEGER PRIMARY KEY CHECK (id=1),
  dados TEXT NOT NULL,
  atualizado_em INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS controle_pedidos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  itens TEXT NOT NULL,
  antes TEXT NOT NULL,
  estado TEXT NOT NULL DEFAULT 'pendente',
  erro TEXT,
  criado_em INTEGER NOT NULL,
  respondido_em INTEGER
);
CREATE INDEX IF NOT EXISTS idx_controle_abertos ON controle_pedidos (id) WHERE estado IN ('pendente','aplicando');
CREATE TABLE IF NOT EXISTS conteudo_pedidos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  oferta_id TEXT NOT NULL,
  estado TEXT NOT NULL,
  leitura TEXT,
  previa TEXT,
  resultado TEXT,
  erro TEXT,
  criado_em INTEGER NOT NULL,
  mudou_em INTEGER NOT NULL,
  disparado_em INTEGER,
  disparos INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_conteudo_estado ON conteudo_pedidos (estado, mudou_em);
CREATE TABLE IF NOT EXISTS conteudo_threads (
  id TEXT PRIMARY KEY,
  data TEXT NOT NULL,
  dados TEXT NOT NULL,
  versao TEXT NOT NULL,
  decisao TEXT,
  decisao_versao TEXT,
  decidido_em INTEGER
);
CREATE TABLE IF NOT EXISTS guia_catalogo (slug TEXT PRIMARY KEY,calculado_em INTEGER NOT NULL,ids TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS caderno_precos (id TEXT PRIMARY KEY,precos TEXT NOT NULL,anunciado REAL NOT NULL DEFAULT 0,visto_em INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS caderno_precos_meta (id INTEGER PRIMARY KEY CHECK (id=1),calculado_em INTEGER NOT NULL);
