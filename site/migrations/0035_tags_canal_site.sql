-- Ofertas antigas do site: a tag genérica vira a do site. Troca só o valor
-- da marca do canal; o código de afiliado (tag da Amazon, matt_tool do
-- Mercado Livre) continua no link.
UPDATE offers SET destination=replace(destination,'tag=canaltabarato-20','tag=canaltb-site-20')
 WHERE id LIKE 'amazon_%' AND destination LIKE '%amazon.com.br%' AND destination LIKE '%tag=canaltabarato-20%';
UPDATE offers SET destination=replace(destination,'matt_word=canaltabarato','matt_word=tbsite')
 WHERE id LIKE 'mercadolivre_%' AND destination LIKE '%matt_tool=%'
   AND (destination LIKE '%matt_word=canaltabarato&%' OR destination LIKE '%matt_word=canaltabarato');
