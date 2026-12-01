"""Etapa 2 — Extração de dados da CCB (regex padrão, IA opcional)."""

from __future__ import annotations

import streamlit as st

from adv_tech.gerador.formatacao import data_br, moeda, percentual
from adv_tech.ui.componentes import (
    exibir_alertas_auditoria,
    exibir_confianca,
    tabela_seguros,
    tabela_tarifas,
)
from adv_tech.ui.sessao import avancar_etapa, voltar_etapa


def _exibir_contrato() -> None:
    contrato = st.session_state.contrato_extraido
    exibir_confianca(contrato.nivel_confianca)

    st.subheader("Dados do Contrato")
    c1, c2, c3 = st.columns(3)
    inst = contrato.instituicao_financeira
    c1.metric("Instituição", inst.nome_curto or inst.razao_social or "Não identificada")
    c2.metric("Nº CCB", contrato.numero_contrato_ccb or "—")
    c3.metric("Modalidade", contrato.modalidade.replace("_", " ").title())

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Valor Financiado", moeda(contrato.valor_total_financiado))
    c2.metric("Parcela", moeda(contrato.valor_parcela))
    c3.metric("Prazo", f"{contrato.prazo_meses} meses")
    c4.metric("Data", data_br(contrato.data_contratacao))

    c1, c2, c3 = st.columns(3)
    c1.metric("Taxa Mensal", percentual(contrato.taxa_juros_mensal_pct, 4))
    c2.metric("Taxa Anual", percentual(contrato.taxa_juros_anual_pct, 4))
    c3.metric("Amortização", contrato.sistema_amortizacao.upper())

    if contrato.seguros:
        st.subheader("Seguros Vinculados")
        tabela_seguros(contrato.seguros)

    if contrato.tarifas_acessorias:
        st.subheader("Tarifas Acessórias")
        tabela_tarifas(contrato.tarifas_acessorias)

    exibir_alertas_auditoria(contrato.alertas_auditoria)


def _exibir_texto_pdf() -> None:
    resultado_pdf = st.session_state.get("resultado_pdf")
    if not resultado_pdf:
        return
    with st.expander("Texto extraído do PDF (referência para revisão)", expanded=False):
        for pag in resultado_pdf.paginas:
            if pag.texto:
                st.markdown(f"**Página {pag.numero}**")
                st.text(pag.texto[:3000])
                if len(pag.texto) > 3000:
                    st.caption(f"... ({len(pag.texto)} caracteres no total)")
                st.divider()


def renderizar() -> None:
    st.header("2. Extração de Dados da CCB")

    if not st.session_state.caminho_pdf_temp:
        st.warning("Nenhum PDF carregado. Volte à etapa anterior.")
        if st.button("Voltar"):
            voltar_etapa()
            st.rerun()
        return

    st.info(f"Arquivo: **{st.session_state.nome_arquivo_pdf}**")

    if st.session_state.contrato_extraido is None:
        with st.expander("Informações opcionais (melhoram a auditoria)", expanded=False):
            st.session_state.profissao_cliente = st.text_input(
                "Profissão do cliente", value=st.session_state.profissao_cliente
            )
            c1, c2 = st.columns(2)
            st.session_state.domicilio_cidade = c1.text_input(
                "Cidade de domicílio", value=st.session_state.domicilio_cidade
            )
            st.session_state.domicilio_uf = c2.text_input(
                "UF de domicílio", value=st.session_state.domicilio_uf, max_chars=2
            )

        senha = st.text_input("Senha do PDF (se criptografado)", type="password")

        metodo = st.radio(
            "Método de extração",
            [
                "Automático (regex + tabelas)",
                "Extração por IA — Gemini (requer GEMINI_API_KEY)",
                "Extração por IA — Claude (requer ANTHROPIC_API_KEY)",
            ],
            index=0,
            help="O método automático extrai dados por padrões no texto do PDF. "
            "A IA é mais precisa mas requer chave de API configurada.",
        )

        if st.button("Iniciar Extração", type="primary", use_container_width=True):
            if metodo == "Automático (regex + tabelas)":
                try:
                    from adv_tech.extrator_ccb import extrair_ccb_regex

                    with st.spinner("Extraindo dados da CCB por análise de texto..."):
                        contrato, resultado_pdf = extrair_ccb_regex(
                            st.session_state.caminho_pdf_temp,
                            senha=senha or None,
                            profissao_cliente=st.session_state.profissao_cliente,
                            domicilio_cidade=st.session_state.domicilio_cidade,
                            domicilio_uf=st.session_state.domicilio_uf,
                        )
                        st.session_state.contrato_extraido = contrato
                        st.session_state.resultado_pdf = resultado_pdf
                        st.rerun()
                except PermissionError:
                    st.error("PDF criptografado. Informe a senha acima e tente novamente.")
                except (ValueError, OSError) as e:
                    st.error(f"Erro na extração: {e}")
            elif "Gemini" in metodo:
                try:
                    from google.genai.errors import APIError as GeminiAPIError

                    from adv_tech.extrator_ccb import ProvedorGemini, extrair_ccb

                    with st.spinner(
                        "Extraindo dados da CCB via Gemini... Isso pode levar até 60 segundos."
                    ):
                        provedor = ProvedorGemini()
                        contrato = extrair_ccb(
                            st.session_state.caminho_pdf_temp,
                            senha=senha or None,
                            profissao_cliente=st.session_state.profissao_cliente,
                            domicilio_cidade=st.session_state.domicilio_cidade,
                            domicilio_uf=st.session_state.domicilio_uf,
                            provedor_ia=provedor,
                        )
                        st.session_state.contrato_extraido = contrato
                        st.rerun()
                except ValueError as e:
                    st.error(f"Erro de configuração: {e}")
                except PermissionError:
                    st.error("PDF criptografado. Informe a senha acima e tente novamente.")
                except (RuntimeError, OSError, GeminiAPIError) as e:
                    st.error(f"Erro na extração: {e}")
            else:
                try:
                    import anthropic

                    from adv_tech.extrator_ccb import ProvedorAnthropic, extrair_ccb

                    with st.spinner(
                        "Extraindo dados da CCB via Claude... Isso pode levar até 60 segundos."
                    ):
                        provedor = ProvedorAnthropic()
                        contrato = extrair_ccb(
                            st.session_state.caminho_pdf_temp,
                            senha=senha or None,
                            profissao_cliente=st.session_state.profissao_cliente,
                            domicilio_cidade=st.session_state.domicilio_cidade,
                            domicilio_uf=st.session_state.domicilio_uf,
                            provedor_ia=provedor,
                        )
                        st.session_state.contrato_extraido = contrato
                        st.rerun()
                except ValueError as e:
                    st.error(f"Erro de configuração: {e}")
                except PermissionError:
                    st.error("PDF criptografado. Informe a senha acima e tente novamente.")
                except (RuntimeError, OSError, anthropic.APIError) as e:
                    st.error(f"Erro na extração: {e}")
    else:
        _exibir_contrato()
        _exibir_texto_pdf()

        if st.session_state.contrato_extraido.nivel_confianca == "baixo":
            st.warning(
                "Extração automática (regex) — **revise os dados com atenção** na próxima etapa. "
                "Campos não encontrados ficaram zerados."
            )

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Voltar", use_container_width=True):
                voltar_etapa()
                st.rerun()
        with col2:
            if st.button("Prosseguir para Revisão", type="primary", use_container_width=True):
                avancar_etapa()
                st.rerun()
