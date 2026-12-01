"""Tela de execução Streamlit — wizard de revisão de CCBs."""

from __future__ import annotations

import streamlit as st

from adv_tech.config import Settings
from adv_tech.ui.componentes import indicador_etapas
from adv_tech.ui.sessao import inicializar_sessao, resetar_sessao

st.set_page_config(
    page_title="ADV_TECH — Revisão de CCBs",
    page_icon="⚖️",
    layout="wide",
)

inicializar_sessao()

# --- Sidebar ---
st.sidebar.title("ADV_TECH")
st.sidebar.caption("Automação Jurídica — Revisão de CCBs")
st.sidebar.divider()
indicador_etapas(st.session_state.etapa_atual)
st.sidebar.divider()

if st.sidebar.button("Nova Análise", use_container_width=True):
    resetar_sessao()
    st.rerun()

try:
    cfg = Settings()
    if not cfg.gemini_api_key and not cfg.anthropic_api_key:
        st.sidebar.warning(
            "Nenhuma chave de IA (GEMINI_API_KEY / ANTHROPIC_API_KEY) configurada. "
            "Use o modo automático (regex)."
        )
except (OSError, ValueError):
    st.sidebar.warning("Erro ao carregar configurações (.env).")

# --- Dispatch de etapas ---
etapa = st.session_state.etapa_atual

if etapa == 1:
    from adv_tech.ui.etapa_upload import renderizar
    renderizar()
elif etapa == 2:
    from adv_tech.ui.etapa_extracao import renderizar
    renderizar()
elif etapa == 3:
    from adv_tech.ui.etapa_validacao import renderizar
    renderizar()
elif etapa == 4:
    from adv_tech.ui.etapa_calculo import renderizar
    renderizar()
elif etapa == 5:
    from adv_tech.ui.etapa_geracao import renderizar
    renderizar()
