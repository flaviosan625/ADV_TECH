"""Etapa 4 — Cálculo financeiro com cenários A/B/C."""

from __future__ import annotations

import streamlit as st

from adv_tech.gerador.formatacao import moeda, percentual
from adv_tech.ui.componentes import tabela_cenarios
from adv_tech.ui.sessao import avancar_etapa, obter_contrato_atual, voltar_etapa


def _exibir_resultado() -> None:
    resultado = st.session_state.resultado_calculo

    st.subheader("Validação da Equação CCB")
    if resultado.equacao_valida:
        st.success(f"Equação válida (diferença: {moeda(resultado.diferenca_equacao)})")
    else:
        st.error(f"Equação divergente — diferença de {moeda(resultado.diferenca_equacao)}")

    if resultado.capitalizacao_duodecuplo:
        st.warning("Capitalização duodecuplo detectada (Súmula 541 STJ)")

    st.subheader("Métricas Principais")
    c1, c2, c3 = st.columns(3)
    c1.metric("Parcela Original", moeda(resultado.parcela_original))
    c2.metric("Parcela s/ Seguro+Tarifas", moeda(resultado.parcela_recalculada_sem_seguro_tarifas))
    c3.metric("Valor Incontroverso", moeda(resultado.valor_incontroverso))

    c1, c2, c3 = st.columns(3)
    c1.metric("Valor da Causa", moeda(resultado.valor_causa))
    c2.metric("Restituição Seguros", moeda(resultado.total_restituicao_seguro))
    c3.metric("Restituição Tarifas", moeda(resultado.total_restituicao_tarifas))

    if resultado.alerta_abusividade_bacen:
        razao = resultado.razao_juros
        st.error(
            f"Taxa contratual é **{razao:.1f}x** a média BACEN — indício de abusividade. "
            f"{resultado.ressalva_tema_1378_stj}"
        )
    elif resultado.taxa_media_bacen is not None:
        st.success(
            f"Taxa contratual dentro do parâmetro BACEN "
            f"(razão: {resultado.razao_juros:.2f}x)"
        )

    if resultado.taxa_bacen_detalhada:
        tb = resultado.taxa_bacen_detalhada
        with st.expander("Detalhes da Taxa BACEN"):
            c1, c2 = st.columns(2)
            c1.metric("Taxa Mensal BACEN", percentual(tb.taxa_mensal_pct, 4))
            c2.metric("Taxa Anual BACEN", percentual(tb.taxa_anual_pct, 4))
            st.caption(f"Modalidade: {tb.modalidade} | Competência: {tb.competencia}")

    st.subheader("Cenários de Recálculo")
    tabela_cenarios(resultado.cenarios)

    with st.expander("Memória do Valor da Causa (Art. 292 CPC)"):
        st.markdown(f"- **Cenário base**: {resultado.cenario_base_valor_causa}")
        st.markdown(f"- **Parcelas pagas**: {resultado.parcelas_pagas}")
        st.markdown(f"- **Meses vincendas**: {resultado.meses_vincendas_valor_causa}")
        st.markdown(f"- **Restituição direta seguro**: {moeda(resultado.restituicao_direta_seguro)}")
        st.markdown(f"- **Economia vincendas**: {moeda(resultado.economia_vincendas_valor_causa)}")
        if resultado.dobro_cdc_aplicado:
            st.info("Repetição em dobro (Art. 42 CDC) aplicada nas vencidas.")

    if resultado.faixa_alvo_6000_6500:
        st.info("Valor da causa na faixa-alvo R$ 6.000 – R$ 6.500")


def renderizar() -> None:
    st.header("4. Cálculo Financeiro")

    contrato = obter_contrato_atual()
    if contrato is None:
        st.warning("Nenhum contrato validado. Volte à etapa anterior.")
        if st.button("Voltar"):
            voltar_etapa()
            st.rerun()
        return

    if st.session_state.resultado_calculo is None:
        st.markdown("Configure os parâmetros e execute o cálculo revisional.")

        parcelas_pagas = st.number_input(
            "Parcelas já pagas",
            value=st.session_state.parcelas_pagas,
            min_value=0,
            max_value=contrato.prazo_meses,
            step=1,
        )
        st.session_state.parcelas_pagas = int(parcelas_pagas)

        fonte_bacen = st.radio(
            "Fonte da taxa BACEN",
            ["Consultar API BACEN automaticamente", "Informar taxa manualmente", "Pular comparativo BACEN"],
            index=0,
        )

        taxa_manual = None
        if fonte_bacen == "Informar taxa manualmente":
            taxa_manual = st.number_input(
                "Taxa BACEN mensal (%)", value=0.0, format="%.4f", min_value=0.0
            )

        incluir_dobro = st.checkbox("Incluir repetição em dobro (Art. 42, CDC)")

        if st.button("Calcular", type="primary", use_container_width=True):
            try:
                from adv_tech.calculo import calcular

                kwargs: dict = {
                    "parcelas_pagas": st.session_state.parcelas_pagas,
                    "incluir_dobro_cdc": incluir_dobro,
                }
                if fonte_bacen == "Consultar API BACEN automaticamente":
                    kwargs["consultar_api_bacen"] = True
                elif fonte_bacen == "Informar taxa manualmente" and taxa_manual:
                    kwargs["taxa_bacen_mensal_pct"] = taxa_manual

                with st.spinner("Calculando cenários revisionais..."):
                    resultado = calcular(contrato, **kwargs)

                st.session_state.resultado_calculo = resultado
                if resultado.taxa_bacen_detalhada:
                    st.session_state.taxa_bacen = resultado.taxa_bacen_detalhada
                st.rerun()
            except LookupError as e:
                st.warning(f"BACEN: {e}. Tente informar a taxa manualmente.")
            except (ValueError, TypeError, ArithmeticError) as e:
                st.error(f"Erro no cálculo: {e}")
    else:
        _exibir_resultado()

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Voltar", use_container_width=True):
                voltar_etapa()
                st.rerun()
        with col2:
            if st.button("Prosseguir para Geração", type="primary", use_container_width=True):
                avancar_etapa()
                st.rerun()

        if st.button("Recalcular com outros parâmetros"):
            st.session_state.resultado_calculo = None
            st.session_state.taxa_bacen = None
            st.rerun()
