"""Atribuição determinística de variantes, sem dados pessoais."""
import hashlib

import config


def atribuir(oferta: dict) -> str:
    if not config.AB_TEST_ATIVO:
        return "controle"
    identidade = f"{config.AB_TEST_NOME}:{oferta.get('oferta_id') or ''}"
    digest = hashlib.sha256(identidade.encode("utf-8")).digest()
    return "A" if digest[0] % 2 == 0 else "B"


def aplicar(oferta: dict) -> dict:
    if not config.AB_TEST_ATIVO or config.TEXTO_NATURAL:
        oferta["experimento"] = None
        oferta["variante"] = "controle"
        return oferta
    # Sem categoria confiável não existe chamada humana para comparar. Não
    # contaminar o A/B com duas variantes visualmente idênticas.
    if config.CHAMADAS_HUMANAS_ATIVAS and oferta.get("categoria") == "outros":
        oferta["experimento"] = None
        oferta["variante"] = "controle"
        return oferta
    oferta["experimento"] = config.AB_TEST_NOME
    oferta["variante"] = oferta.get("variante") or atribuir(oferta)
    return oferta


def usa_chamada_humana(oferta: dict) -> bool:
    return not config.AB_TEST_ATIVO or oferta.get("variante") != "B"


def usa_formato_fatos(oferta: dict) -> bool:
    """Formato novo (chamada de fato, preço por unidade...): "on" ou variante B do A/B."""
    if config.TEXTO_NATURAL:
        return True
    modo = config.FORMATO_FATOS
    if modo == "on":
        return True
    return modo == "ab" and config.AB_TEST_ATIVO and oferta.get("variante") == "B"
