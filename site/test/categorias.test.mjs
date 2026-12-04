import assert from 'node:assert/strict';
import test from 'node:test';
import {categoriaPeloNome,normalizeCategory} from '../functions/_site.js';

test('"Outros" vira categoria pelo nome do produto', () => {
  const casos={
    'Starlink Mini Kit Antena Satélite Com Roteador Wi-fi':'eletronicos',
    'Whisky Jack Daniel’s Old No. 7 Tennessee Whiskey 1L':'mercado',
    'Mochila Raquete Beach Tennis Bolsa Raqueteira':'esportes',
    'Raquete Elétrica Mata Mosquito Mosca Pernilongo':'casa',
    'Cadeira para Auto 0-36 Kg Isofix':'infantil',
    'Kit Wella Professionals Invigo Nutri-Enrich Salon Máscara':'beleza',
    'Conjunto de Bowls Tigelas de Inox com Tampa':'cozinha',
  };
  for(const [titulo,esperado] of Object.entries(casos)) assert.equal(normalizeCategory('outros',titulo),esperado,titulo);
  assert.equal(categoriaPeloNome('Philco Pcx7100 Preto'),null);
  assert.equal(normalizeCategory('eletronicos','Whisky 1L'),'eletronicos');   // a categoria do bot vale primeiro
});
