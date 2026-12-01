"""Etapa 3 — Revisão humana dos dados extraídos."""

from __future__ import annotations

from datetime import date

import streamlit as st

from adv_tech.extrator_ccb.schemas import ModalidadeCCB
from adv_tech.ui.componentes import exibir_alertas_auditoria, tabela_seguros, tabela_tarifas
from adv_tech.ui.sessao import avancar_etapa, obter_contrato_atual, voltar_etapa

MODALIDADES: list[str] = list(ModalidadeCCB.__args__)  # type: ignore[attr-defined]
AMORTIZACOES = ["price", "sac", "nao_informado"]
UFS = [
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
]


def renderizar() -> None:
    st.header("3. Revisão Humana")

    contrato = obter_contrato_atual()
    if contrato is None:
        st.warning("Nenhum contrato extraído. Volte à etapa anterior.")
        if st.button("Voltar"):
            voltar_etapa()
            st.rerun()
        return

    st.markdown("Revise e corrija os dados extraídos pela IA antes de prosseguir ao cálculo.")

    with st.form("form_validacao"):
        st.subheader("Dados Contratuais")

        c1, c2 = st.columns(2)
        numero_ccb = c1.text_input("Nº CCB", value=contrato.numero_contrato_ccb)
        numero_cac = c2.text_input("Nº CAC", value=contrato.numero_cac)

        c1, c2, c3 = st.columns(3)
        idx_mod = MODALIDADES.index(contrato.modalidade) if contrato.modalidade in MODALIDADES else 0
        modalidade = c1.selectbox("Modalidade", MODALIDADES, index=idx_mod)
        idx_amort = AMORTIZACOES.index(contrato.sistema_amortizacao) if contrato.sistema_amortizacao in AMORTIZACOES else 0
        sistema_amortizacao = c2.selectbox("Amortização", AMORTIZACOES, index=idx_amort)
        data_contratacao = c3.date_input(
            "Data de Contratação",
            value=contrato.data_contratacao or date.today(),
        )

        st.subheader("Valores")
        c1, c2 = st.columns(2)
        valor_bem = c1.number_input("Valor do Bem/Crédito", value=contrato.valor_bem_ou_credito, format="%.2f", min_value=0.0)
        valor_entrada = c2.number_input("Valor da Entrada", value=contrato.valor_entrada, format="%.2f", min_value=0.0)
        c1, c2 = st.columns(2)
        valor_liquido = c1.number_input("Valor Líquido Liberado", value=contrato.valor_liquido_liberado, format="%.2f", min_value=0.0)
        valor_financiado = c2.number_input("Valor Total Financiado", value=contrato.valor_total_financiado, format="%.2f", min_value=0.0)

        c1, c2 = st.columns(2)
        prazo = c1.number_input("Prazo (meses)", value=contrato.prazo_meses, min_value=1, step=1)
        valor_parcela = c2.number_input("Valor da Parcela", value=contrato.valor_parcela, format="%.2f", min_value=0.0)

        st.subheader("Taxas")
        c1, c2, c3 = st.columns(3)
        taxa_mensal = c1.number_input("Taxa Mensal (%)", value=contrato.taxa_juros_mensal_pct, format="%.4f", min_value=0.0)
        taxa_anual = c2.number_input("Taxa Anual (%)", value=contrato.taxa_juros_anual_pct, format="%.4f", min_value=0.0)
        iof_total = c3.number_input("IOF Total", value=contrato.iof_total, format="%.2f", min_value=0.0)

        with st.expander("CET e Taxa Diária"):
            c1, c2, c3 = st.columns(3)
            cet_mensal = c1.number_input("CET Mensal (%)", value=contrato.cet_mensal_pct, format="%.4f", min_value=0.0)
            cet_anual = c2.number_input("CET Anual (%)", value=contrato.cet_anual_pct, format="%.4f", min_value=0.0)
            taxa_diaria = c3.number_input("Taxa Diária (%)", value=contrato.taxa_juros_diaria_pct, format="%.6f", min_value=0.0)

        submitted = st.form_submit_button("Validar e Prosseguir", type="primary", use_container_width=True)

    if submitted:
        correcoes: dict = {}
        campos = {
            "numero_contrato_ccb": numero_ccb,
            "numero_cac": numero_cac,
            "modalidade": modalidade,
            "sistema_amortizacao": sistema_amortizacao,
            "data_contratacao": data_contratacao,
            "valor_bem_ou_credito": valor_bem,
            "valor_entrada": valor_entrada,
            "valor_liquido_liberado": valor_liquido,
            "valor_total_financiado": valor_financiado,
            "prazo_meses": int(prazo),
            "valor_parcela": valor_parcela,
            "taxa_juros_mensal_pct": taxa_mensal,
            "taxa_juros_anual_pct": taxa_anual,
            "iof_total": iof_total,
            "cet_mensal_pct": cet_mensal,
            "cet_anual_pct": cet_anual,
            "taxa_juros_diaria_pct": taxa_diaria,
        }
        original = contrato.model_dump()
        for campo, valor in campos.items():
            if original.get(campo) != valor:
                correcoes[campo] = valor

        try:
            from adv_tech.extrator_ccb import validar_extracao_humana

            validado = validar_extracao_humana(
                contrato,
                correcoes=correcoes if correcoes else None,
                profissao_cliente=st.session_state.get("profissao_cliente", ""),
                domicilio_cidade=st.session_state.get("domicilio_cidade", ""),
                domicilio_uf=st.session_state.get("domicilio_uf", ""),
            )
            st.session_state.contrato_validado = validado

            if correcoes:
                st.success(f"{len(correcoes)} campo(s) corrigido(s). Contrato re-validado.")
            else:
                st.success("Nenhuma correção necessária. Contrato validado.")

            if validado.alertas_auditoria:
                exibir_alertas_auditoria(validado.alertas_auditoria)

            avancar_etapa()
            st.rerun()
        except (ValueError, TypeError) as e:
            st.error(f"Erro na validação: {e}")

    # Exibir seguros e tarifas como referência (read-only)
    with st.expander("Seguros vinculados (somente leitura)"):
        tabela_seguros(contrato.seguros)
    with st.expander("Tarifas acessórias (somente leitura)"):
        tabela_tarifas(contrato.tarifas_acessorias)

    if st.button("Voltar"):
        voltar_etapa()
        st.rerun()
