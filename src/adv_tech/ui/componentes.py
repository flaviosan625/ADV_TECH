"""Componentes visuais reutilizáveis do wizard Streamlit."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from adv_tech.extrator_ccb.schemas import AlertaAuditoria, SeguroExtraido, TarifaAcessoria
from adv_tech.gerador.formatacao import moeda

SEVERIDADE_ALERTA: dict[str, str] = {
    "venda_casada": "error",
    "divergencia_matematica": "error",
    "seguro_incompativel_profissao": "warning",
    "oferta_combo": "warning",
    "contradicao_cobranca": "warning",
    "foro_desfavoravel": "info",
}

NOMES_ETAPAS = {
    1: "Upload do PDF",
    2: "Extração por IA",
    3: "Revisão Humana",
    4: "Cálculo Financeiro",
    5: "Geração de Documentos",
}


def indicador_etapas(etapa_atual: int) -> None:
    for num, nome in NOMES_ETAPAS.items():
        if num < etapa_atual:
            st.sidebar.markdown(f"~~{num}. {nome}~~  ✓")
        elif num == etapa_atual:
            st.sidebar.markdown(f"**{num}. {nome}** ◀")
        else:
            st.sidebar.markdown(f"{num}. {nome}")


def exibir_confianca(nivel: str) -> None:
    cores = {"alto": "green", "medio": "orange", "baixo": "red"}
    rotulos = {"alto": "Alta", "medio": "Média", "baixo": "Baixa"}
    cor = cores.get(nivel, "gray")
    rotulo = rotulos.get(nivel, nivel)
    st.markdown(f"**Confiança da extração:** :{cor}[{rotulo}]")


def exibir_alertas_auditoria(alertas: list[AlertaAuditoria]) -> None:
    if not alertas:
        st.success("Nenhum alerta de auditoria detectado.")
        return
    st.subheader(f"Alertas de Auditoria ({len(alertas)})")
    for alerta in alertas:
        severidade = SEVERIDADE_ALERTA.get(alerta.tipo, "info")
        rotulo = alerta.tipo.replace("_", " ").title()
        texto = f"**{rotulo}**: {alerta.descricao}"
        if alerta.trecho_literal:
            texto += f'\n\n> "{alerta.trecho_literal}" (pág. {alerta.pagina})'
        getattr(st, severidade)(texto)


def tabela_seguros(seguros: list[SeguroExtraido]) -> None:
    if not seguros:
        st.info("Nenhum seguro detectado no contrato.")
        return
    linhas = []
    for s in seguros:
        linhas.append(
            {
                "Nome": s.nome_literal,
                "Categoria": s.categoria,
                "Seguradora": s.seguradora,
                "Prêmio": moeda(s.valor_premio),
                "Financiado": "Sim" if s.financiado_junto else "Não",
            }
        )
    st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True)


def tabela_tarifas(tarifas: list[TarifaAcessoria]) -> None:
    if not tarifas:
        st.info("Nenhuma tarifa acessória detectada no contrato.")
        return
    linhas = []
    for t in tarifas:
        linhas.append(
            {
                "Nome": t.nome_literal,
                "Categoria": t.categoria_canonica.replace("_", " ").title(),
                "Valor": moeda(t.valor),
                "Financiada": "Sim" if t.financiado_junto else "Não",
            }
        )
    st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True)


def tabela_cenarios(cenarios: list) -> None:
    if not cenarios:
        return
    linhas = []
    for c in cenarios:
        linhas.append(
            {
                "Cenário": c.codigo,
                "Descrição": c.descricao,
                "Financiado Recalculado": moeda(c.valor_financiado_recalculado),
                "Parcela Recalculada": moeda(c.parcela_recalculada),
                "Economia Mensal": moeda(c.economia_mensal),
                "Restituição Vencidas": moeda(c.restituicao_vencidas),
                "Economia Vincendas": moeda(c.economia_vincendas),
            }
        )
    st.dataframe(pd.DataFrame(linhas), use_container_width=True, hide_index=True)
