"""Testes iniciais de flexão de gênero e modelos do Gerador (Issue #16)."""

from adv_tech.gerador.gerador import DadosAutor, flexionar_genero


def test_flexionar_genero() -> None:
    assert flexionar_genero("brasileir", "M") == "brasileiro"
    assert flexionar_genero("brasileir", "F") == "brasileira"
    autor = DadosAutor(nome_completo="Maria Silva", genero="F")
    assert autor.genero == "F"
