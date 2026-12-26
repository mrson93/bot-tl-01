// Busca pelo nome sem depender de acento ("idole" acha "Idôle"). O LIKE do
// SQLite só ignora maiúsculas em letras sem acento, então os dois lados são
// comparados sem acento: o termo aqui e o título dentro da consulta.
const ACENTOS={a:'áàâãäÁÀÂÃÄ',e:'éèêëÉÈÊË',i:'íìîïÍÌÎÏ',o:'óòôõöÓÒÔÕÖ',u:'úùûüÚÙÛÜ',c:'çÇ',n:'ñÑ'};
// O D1 recusa padrão de LIKE com mais de 50 bytes.
const TERMO_MAXIMO=40;

export const semAcento=texto=>String(texto??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'');

export function colunaSemAcento(coluna) {
  return Object.entries(ACENTOS).reduce((sql,[letra,variantes])=>
    [...variantes].reduce((dentro,v)=>`replace(${dentro},'${v}','${letra}')`,sql),coluna);
}

export const condicaoTitulo=coluna=>`${colunaSemAcento(coluna)} LIKE ? ESCAPE '\\'`;

export function termosDeBusca(texto,limite=8) {
  return semAcento(texto).trim().slice(0,80).split(/\s+/).filter(Boolean).slice(0,limite)
    .map(termo=>`%${termo.slice(0,TERMO_MAXIMO).replace(/[\\%_]/g,'\\$&')}%`);
}
