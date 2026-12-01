"""Gestão centralizada de session_state do wizard Streamlit."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from adv_tech.extrator_ccb.schemas import ContratoExtraido

CHAVES_POR_ETAPA: dict[int, list[str]] = {
    1: ["caminho_pdf_temp", "nome_arquivo_pdf"],
    2: ["contrato_extraido", "resultado_pdf", "profissao_cliente", "domicilio_cidade", "domicilio_uf"],
    3: ["contrato_validado", "erros_validacao"],
    4: ["resultado_calculo", "taxa_bacen", "parcelas_pagas"],
    5: ["dados_autor", "dados_patrono", "caminho_peticao", "caminho_laudo"],
}

DEFAULTS: dict[str, object] = {
    "etapa_atual": 1,
    "caminho_pdf_temp": None,
    "nome_arquivo_pdf": None,
    "contrato_extraido": None,
    "resultado_pdf": None,
    "contrato_validado": None,
    "erros_validacao": None,
    "resultado_calculo": None,
    "taxa_bacen": None,
    "dados_autor": None,
    "dados_patrono": None,
    "caminho_peticao": None,
    "caminho_laudo": None,
    "profissao_cliente": "",
    "domicilio_cidade": "",
    "domicilio_uf": "",
    "parcelas_pagas": 0,
}


def inicializar_sessao() -> None:
    for chave, padrao in DEFAULTS.items():
        if chave not in st.session_state:
            st.session_state[chave] = padrao


def _limpar_etapas_a_partir(etapa: int) -> None:
    for e in range(etapa, 6):
        for chave in CHAVES_POR_ETAPA.get(e, []):
            st.session_state[chave] = DEFAULTS.get(chave)


def avancar_etapa() -> None:
    atual = st.session_state.etapa_atual
    if atual < 5:
        _limpar_etapas_a_partir(atual + 1)
        st.session_state.etapa_atual = atual + 1


def voltar_etapa() -> None:
    atual = st.session_state.etapa_atual
    if atual > 1:
        st.session_state.etapa_atual = atual - 1


def resetar_sessao() -> None:
    temp = st.session_state.get("caminho_pdf_temp")
    if temp:
        p = Path(temp)
        if p.exists():
            p.unlink(missing_ok=True)
    for chave, padrao in DEFAULTS.items():
        st.session_state[chave] = padrao


def obter_contrato_atual() -> ContratoExtraido | None:
    return st.session_state.get("contrato_validado") or st.session_state.get(
        "contrato_extraido"
    )
