"""Etapa 1 — Upload do PDF da CCB."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from adv_tech.config import Settings
from adv_tech.ui.sessao import avancar_etapa, resetar_sessao


def renderizar() -> None:
    st.header("1. Upload do Contrato (CCB)")
    st.markdown("Envie o PDF da Cédula de Crédito Bancário para iniciar a análise.")

    arquivo = st.file_uploader(
        "Selecione o arquivo PDF",
        type=["pdf"],
        accept_multiple_files=False,
        key="uploader_pdf",
    )

    if arquivo is not None:
        cfg = Settings()
        tamanho_mb = len(arquivo.getbuffer()) / (1024 * 1024)

        if tamanho_mb > cfg.adv_tech_max_upload_mb:
            st.error(
                f"Arquivo excede o limite de {cfg.adv_tech_max_upload_mb} MB "
                f"({tamanho_mb:.1f} MB)."
            )
            return

        if st.session_state.nome_arquivo_pdf != arquivo.name:
            resetar_sessao()
            temp_dir = Path(cfg.adv_tech_temp_dir)
            temp_dir.mkdir(parents=True, exist_ok=True)
            caminho = temp_dir / arquivo.name
            caminho.write_bytes(arquivo.getbuffer())
            st.session_state.caminho_pdf_temp = str(caminho)
            st.session_state.nome_arquivo_pdf = arquivo.name

        col1, col2 = st.columns(2)
        col1.metric("Arquivo", arquivo.name)
        col2.metric("Tamanho", f"{tamanho_mb:.1f} MB")

        if st.button("Prosseguir para Extração", type="primary", use_container_width=True):
            avancar_etapa()
            st.rerun()
    else:
        if st.session_state.caminho_pdf_temp:
            st.info(
                f"Arquivo anteriormente carregado: **{st.session_state.nome_arquivo_pdf}**"
            )
            if st.button("Prosseguir para Extração", type="primary", use_container_width=True):
                avancar_etapa()
                st.rerun()
