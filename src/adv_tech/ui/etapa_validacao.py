"""Etapa 3 — Revisão humana dos dados extraídos."""

from __future__ import annotations

from datetime import date

import streamlit as st

from adv_tech.extrator_ccb.schemas import ModalidadeCCB, SeguroExtraido, TarifaAcessoria
from adv_tech.ui.componentes import exibir_alertas_auditoria
from adv_tech.ui.sessao import avancar_etapa, obter_contrato_atual, voltar_etapa

MODALIDADES: list[str] = list(ModalidadeCCB.__args__)  # type: ignore[attr-defined]
AMORTIZACOES = ["price", "sac", "nao_informado"]
UFS = [
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
]
SEGURO_CATEGORIAS = ["prestamista", "protecao_financeira", "acidentes_pessoais", "assistencia", "outro"]
TARIFA_CATEGORIAS = ["tarifa_cadastro", "tarifa_avaliacao", "registro_contrato", "servicos_terceiros", "correspondente_bancario", "outro"]


def _revisar_seguros(seguros: list[SeguroExtraido], erros: dict[str, str]) -> list[dict]:
    erros_seguros = any("seguro" in campo for campo in erros)
    with st.expander("Seguros: confira, corrija ou adicione itens não extraídos", expanded=not seguros or erros_seguros):
        with st.expander("Adicionar ou remover seguros", expanded=False):
            quantidade = st.number_input(
                "Quantidade de seguros",
                min_value=0,
                max_value=20,
                value=len(seguros),
                step=1,
            )
        quantidade = len(seguros) if "quantidade" not in locals() else quantidade
        revisados = []
        for i in range(quantidade):
            original = seguros[i].model_dump() if i < len(seguros) else SeguroExtraido(nome_literal="", categoria="outro").model_dump()
            st.markdown(f"**Seguro {i + 1}**")
            c1, c2 = st.columns(2)
            nome_campo = f"Nome do seguro {i + 1}"
            premio_campo = f"Prêmio do seguro {i + 1} (R$)"
            nome = c1.text_input(nome_campo, value=original["nome_literal"])
            premio = c2.number_input(premio_campo, min_value=0.0, value=float(original["valor_premio"]), format="%.2f")
            if nome_campo in erros:
                c1.error(erros[nome_campo])
            if premio_campo in erros:
                c2.error(erros[premio_campo])
            c1, c2, c3 = st.columns(3)
            categoria = c1.selectbox(f"Tipo do seguro {i + 1}", SEGURO_CATEGORIAS, index=SEGURO_CATEGORIAS.index(original["categoria"]))
            financiado = c2.checkbox(f"Financiado na CCB {i + 1}", value=original["financiado_junto"])
            pagina = c3.number_input(f"Página do seguro {i + 1}", min_value=0, value=original["pagina"], step=1)
            revisados.append({**original, "nome_literal": nome.strip(), "valor_premio": premio, "categoria": categoria, "financiado_junto": financiado, "pagina": pagina})
        return revisados


def _revisar_tarifas(tarifas: list[TarifaAcessoria], erros: dict[str, str]) -> list[dict]:
    erros_tarifas = any("tarifa" in campo for campo in erros)
    with st.expander("Tarifas: confira, corrija ou adicione itens não extraídos", expanded=erros_tarifas):
        quantidade = st.number_input("Quantidade de tarifas", min_value=0, max_value=30, value=len(tarifas), step=1)
        revisadas = []
        for i in range(quantidade):
            original = tarifas[i].model_dump() if i < len(tarifas) else TarifaAcessoria(nome_literal="", categoria_canonica="outro").model_dump()
            st.markdown(f"**Tarifa {i + 1}**")
            c1, c2 = st.columns(2)
            nome_campo = f"Nome da tarifa {i + 1}"
            nome = c1.text_input(nome_campo, value=original["nome_literal"])
            if nome_campo in erros:
                c1.error(erros[nome_campo])
            valor = c2.number_input(f"Valor da tarifa {i + 1} (R$)", min_value=0.0, value=float(original["valor"]), format="%.2f")
            c1, c2, c3 = st.columns(3)
            categoria = c1.selectbox(f"Tipo da tarifa {i + 1}", TARIFA_CATEGORIAS, index=TARIFA_CATEGORIAS.index(original["categoria_canonica"]))
            financiado = c2.checkbox(f"Financiada na CCB {i + 1}", value=original["financiado_junto"])
            pagina = c3.number_input(f"Página da tarifa {i + 1}", min_value=0, value=original["pagina"], step=1)
            revisadas.append({**original, "nome_literal": nome.strip(), "valor": valor, "categoria_canonica": categoria, "financiado_junto": financiado, "pagina": pagina})
        return revisadas


def _campos_invalidos(
    numero_ccb: str,
    valor_financiado: float,
    valor_parcela: float,
    seguros: list[dict],
    tarifas: list[dict],
) -> dict[str, str]:
    erros: dict[str, str] = {}
    if not numero_ccb.strip():
        erros["Nº CCB"] = "Informe o número da CCB."
    if valor_financiado <= 0:
        erros["Valor Total Financiado"] = "Informe um valor maior que zero."
    if valor_parcela <= 0:
        erros["Valor da Parcela"] = "Informe um valor maior que zero."
    for i, seguro in enumerate(seguros, start=1):
        if not seguro["nome_literal"]:
            erros[f"Nome do seguro {i}"] = "Preencha o nome deste seguro."
        if seguro["valor_premio"] <= 0:
            erros[f"Prêmio do seguro {i} (R$)"] = "Informe o prêmio cobrado, maior que zero."
    for i, tarifa in enumerate(tarifas, start=1):
        if not tarifa["nome_literal"]:
            erros[f"Nome da tarifa {i}"] = "Preencha o nome desta tarifa."
    return erros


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
    erros = st.session_state.get("erros_validacao") or {}

    with st.form("form_validacao"):
        st.subheader("Dados Contratuais")

        c1, c2 = st.columns(2)
        numero_ccb = c1.text_input("Nº CCB", value=contrato.numero_contrato_ccb)
        if "Nº CCB" in erros:
            c1.error(erros["Nº CCB"])
        numero_cac = contrato.numero_cac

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
        valor_bem = contrato.valor_bem_ou_credito
        valor_entrada = contrato.valor_entrada
        valor_liquido = contrato.valor_liquido_liberado
        valor_financiado = st.number_input(
            "Valor Total Financiado",
            value=contrato.valor_total_financiado,
            format="%.2f",
            min_value=0.0,
        )
        if "Valor Total Financiado" in erros:
            c2.error(erros["Valor Total Financiado"])

        c1, c2 = st.columns(2)
        prazo = c1.number_input("Prazo (meses)", value=contrato.prazo_meses, min_value=1, step=1)
        valor_parcela = c2.number_input("Valor da Parcela", value=contrato.valor_parcela, format="%.2f", min_value=0.0)
        if "Valor da Parcela" in erros:
            c2.error(erros["Valor da Parcela"])

        st.subheader("Taxas")
        c1, c2, c3 = st.columns(3)
        taxa_mensal = c1.number_input("Taxa Mensal (%)", value=contrato.taxa_juros_mensal_pct, format="%.4f", min_value=0.0)
        taxa_anual = contrato.taxa_juros_anual_pct
        iof_total = c3.number_input("IOF Total", value=contrato.iof_total, format="%.2f", min_value=0.0)

        with st.expander("Campos técnicos opcionais"):
            c1, c2, c3 = st.columns(3)
            numero_cac = c1.text_input("Nº CAC", value=contrato.numero_cac)
            valor_bem = c2.number_input("Valor do Bem/Crédito", value=contrato.valor_bem_ou_credito, format="%.2f", min_value=0.0)
            valor_entrada = c3.number_input("Valor da Entrada", value=contrato.valor_entrada, format="%.2f", min_value=0.0)
            c1, c2, c3 = st.columns(3)
            valor_liquido = c1.number_input("Valor Líquido Liberado", value=contrato.valor_liquido_liberado, format="%.2f", min_value=0.0)
            taxa_anual = c2.number_input("Taxa Anual (%)", value=contrato.taxa_juros_anual_pct, format="%.4f", min_value=0.0)
            taxa_diaria = c3.number_input("Taxa Diária (%)", value=contrato.taxa_juros_diaria_pct, format="%.6f", min_value=0.0)
            c1, c2, c3 = st.columns(3)
            cet_mensal = c1.number_input("CET Mensal (%)", value=contrato.cet_mensal_pct, format="%.4f", min_value=0.0)
            cet_anual = c2.number_input("CET Anual (%)", value=contrato.cet_anual_pct, format="%.4f", min_value=0.0)

        st.subheader("Seguros e tarifas")
        st.caption("Compare cada item com a CCB. Valores ausentes ou zerados podem reduzir o valor da causa.")
        seguros_prestamista = [
            seguro for seguro in contrato.seguros
            if seguro.categoria in {"prestamista", "protecao_financeira"}
        ]
        total_prestamista = sum(seguro.valor_premio for seguro in seguros_prestamista)
        if seguros_prestamista:
            st.info(
                f"Seguro prestamista detectado: **{len(seguros_prestamista)} item(ns)** "
                f"totalizando **R$ {total_prestamista:,.2f}**."
            )
        else:
            st.warning("Nenhum seguro prestamista foi identificado automaticamente.")
        seguros_revisados = _revisar_seguros(contrato.seguros, erros)
        tarifas_revisadas = _revisar_tarifas(contrato.tarifas_acessorias, erros)

        atualizar = st.form_submit_button("Atualizar campos após mudar a quantidade de itens")
        submitted = st.form_submit_button("Validar e Prosseguir", type="primary", use_container_width=True)

    if erros:
        lista_campos = ", ".join(f"**{campo}**" for campo in erros)
        st.error(f"Corrija os campos indicados acima: {lista_campos}.")

    if atualizar:
        st.session_state.erros_validacao = None
        st.rerun()

    if submitted:
        correcoes: dict = {}
        erros = _campos_invalidos(numero_ccb, valor_financiado, valor_parcela, seguros_revisados, tarifas_revisadas)
        if erros:
            st.session_state.erros_validacao = erros
            st.rerun()
        st.session_state.erros_validacao = None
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
            "seguros": [SeguroExtraido.model_validate(s).model_dump() for s in seguros_revisados],
            "tarifas_acessorias": [TarifaAcessoria.model_validate(t).model_dump() for t in tarifas_revisadas],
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

    if st.button("Voltar"):
        voltar_etapa()
        st.rerun()
