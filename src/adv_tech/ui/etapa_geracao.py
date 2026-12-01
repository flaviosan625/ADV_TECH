"""Etapa 5 — Dados do autor/patrono e geração de petição DOCX + laudo PDF."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from adv_tech.config import PROJECT_ROOT, Settings
from adv_tech.ui.sessao import obter_contrato_atual, voltar_etapa

UFS = [
    "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS",
    "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC",
    "SE", "SP", "TO",
]

_TEXTO_GRATUIDADE = (
    "Desejando obter os benefícios da \"Justiça Gratuita\", declara, sob as "
    "penas da lei, que não possui recursos suficientes para pagar custas "
    "processuais sem prejuízo do sustento próprio e da família, pelo que, "
    "nos termos da Lei nº 1.060 de 05 de fevereiro de 1950 c/c os artigos "
    "98 e 99 e seus incisos/parágrafos, ambos do Código de Processo Civil, "
    "faz jus aos benefícios da gratuidade da Justiça."
)


def renderizar() -> None:
    st.header("5. Geração de Documentos")

    contrato = obter_contrato_atual()
    resultado = st.session_state.resultado_calculo
    if contrato is None or resultado is None:
        st.warning("Cálculo não realizado. Volte à etapa anterior.")
        if st.button("Voltar"):
            voltar_etapa()
            st.rerun()
        return

    cli = contrato.cliente

    with st.expander("Resumo do Contrato (dados extraídos)", expanded=False):
        from adv_tech.gerador.formatacao import moeda as _moeda
        from adv_tech.gerador.formatacao import percentual as _pct
        c1, c2, c3 = st.columns(3)
        c1.metric("Valor Financiado", _moeda(contrato.valor_total_financiado))
        c2.metric("Parcela", _moeda(contrato.valor_parcela))
        c3.metric("Prazo", f"{contrato.prazo_meses} meses")
        c1, c2, c3 = st.columns(3)
        c1.metric("Taxa Mensal", _pct(contrato.taxa_juros_mensal_pct, 4))
        c2.metric("IOF", _moeda(contrato.iof_total))
        c3.metric("Nº CCB", contrato.numero_contrato_ccb or "Não extraído")
        total_seg = sum(s.valor_premio for s in contrato.seguros)
        total_tar = sum(t.valor for t in contrato.tarifas_acessorias)
        c1, c2, c3 = st.columns(3)
        c1.metric("Seguros", _moeda(total_seg))
        c2.metric("Tarifas", _moeda(total_tar))
        c3.metric("Instituição", contrato.instituicao_financeira.nome_curto or "Não identificada")
        if contrato.valor_liquido_liberado <= 0:
            st.caption("Valor líquido liberado não encontrado no contrato — foi deduzido automaticamente para o cálculo.")

    col_autor, col_patrono = st.columns(2)

    with col_autor:
        st.subheader("Dados do Autor (do contrato)")
        nome = st.text_input(
            "Nome completo",
            value=cli.nome or "",
            key="autor_nome",
        )
        genero = st.selectbox(
            "Gênero", ["F", "M"],
            format_func=lambda g: "Feminino" if g == "F" else "Masculino",
            key="autor_genero",
        )
        cpf = st.text_input("CPF", value=cli.cpf or "", key="autor_cpf")
        profissao = st.text_input(
            "Profissão",
            value=cli.profissao or st.session_state.get("profissao_cliente", ""),
            key="autor_profissao",
        )
        estado_civil = st.text_input(
            "Estado civil",
            value=cli.estado_civil or "",
            placeholder="ex: solteiro, casada",
            key="autor_estado_civil",
        )
        endereco = st.text_input(
            "Endereço completo",
            value=cli.endereco or "",
            key="autor_endereco",
        )
        c1, c2, c3 = st.columns(3)
        cep = c1.text_input("CEP", value=cli.cep or "", key="autor_cep")
        cidade_default = cli.cidade or st.session_state.get("domicilio_cidade", "")
        cidade = c2.text_input("Cidade", value=cidade_default, key="autor_cidade")
        uf_default = cli.uf or st.session_state.get("domicilio_uf", "")
        uf_idx = UFS.index(uf_default.upper()) if uf_default.upper() in UFS else 10
        uf = c3.selectbox("UF", UFS, index=uf_idx, key="autor_uf")

    with col_patrono:
        st.subheader("Dados do Patrono")
        patrono_nome = st.text_input("Nome do advogado(a)", key="patrono_nome")
        c1, c2 = st.columns(2)
        oab_numero = c1.text_input("Nº OAB", key="patrono_oab")
        oab_uf = c2.selectbox("UF OAB", UFS, index=10, key="patrono_uf")

    st.divider()

    st.subheader("Opções Jurídicas")
    c1, c2 = st.columns(2)
    justica_gratuita = c1.checkbox("Justiça Gratuita", value=True, key="opt_gratuidade")
    tutela = c2.checkbox("Tutela de Busca e Apreensão", key="opt_tutela")

    fundamento_gratuidade = ""
    if justica_gratuita:
        fundamento_gratuidade = st.text_area(
            "Fundamento da gratuidade",
            value=_TEXTO_GRATUIDADE,
            height=120,
            key="fund_gratuidade",
        )
    fundamento_tutela = ""
    if tutela:
        fundamento_tutela = st.text_area("Fundamento da tutela", key="fund_tutela")

    endereco_reu = st.text_input(
        "Endereço do réu (opcional — usa catálogo se vazio)",
        key="endereco_reu",
    )
    foro_manual = st.checkbox(
        "Confirmar foro manualmente (CEP não catalogado)",
        key="foro_manual",
    )

    st.divider()

    st.subheader("Dados para Contrato e Procuração")
    c1, c2, c3 = st.columns(3)
    chave_pix = c1.text_input("Chave PIX do contratado", key="chave_pix")
    banco_cliente = c2.text_input("Banco do cliente", key="banco_cliente")
    c_ag, c_cc = c3.columns(2)
    agencia_cliente = c_ag.text_input("Agência", key="agencia_cliente")
    conta_cliente = c_cc.text_input("Conta", key="conta_cliente")

    st.divider()

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        gerar_peticao = st.button("Gerar Petição", type="primary", use_container_width=True)
    with col2:
        gerar_laudo = st.button("Gerar Laudo", type="primary", use_container_width=True)
    with col3:
        gerar_docs_cliente = st.button("Contrato + Procuração", type="primary", use_container_width=True)
    with col4:
        gerar_ambos = st.button("Gerar Todos", type="primary", use_container_width=True)

    if gerar_peticao or gerar_laudo or gerar_docs_cliente or gerar_ambos:
        if not nome or not cpf or not endereco or not cep or not cidade:
            st.error("Preencha os campos obrigatórios do autor: Nome, CPF, Endereço, CEP e Cidade.")
            return
        if not patrono_nome or not oab_numero:
            st.error("Preencha os campos obrigatórios do patrono: Nome e Nº OAB.")
            return

        from adv_tech.gerador import (
            DadosAutor,
            DadosPatrono,
            gerar_contrato_prestacao,
            gerar_laudo_pdf,
            gerar_procuracao,
            preparar_contexto_peticao,
        )
        from adv_tech.gerador import gerar_peticao as gerar_peticao_fn

        autor = DadosAutor(
            nome_completo=nome,
            genero=genero,
            cpf=cpf,
            profissao=profissao,
            estado_civil_base=estado_civil,
            endereco=endereco,
            cep=cep,
            cidade=cidade,
            uf=uf,
        )
        patrono = DadosPatrono(nome=patrono_nome, oab_uf=oab_uf, oab_numero=oab_numero)

        cfg = Settings()
        temp_dir = Path(cfg.adv_tech_temp_dir)
        temp_dir.mkdir(parents=True, exist_ok=True)

        if gerar_peticao or gerar_ambos:
            try:
                with st.spinner("Gerando petição DOCX..."):
                    contexto = preparar_contexto_peticao(
                        autor,
                        patrono,
                        contrato,
                        resultado,
                        endereco_reu=endereco_reu,
                        justica_gratuita=justica_gratuita,
                        fundamento_gratuidade=fundamento_gratuidade,
                        tutela_busca_apreensao=tutela,
                        fundamento_tutela=fundamento_tutela,
                        foro_confirmado_manualmente=foro_manual,
                    )
                    template = PROJECT_ROOT / "templates" / "revisional_veiculo_v1.docx"
                    saida_docx = temp_dir / "peticao_revisional.docx"
                    gerar_peticao_fn(template, contexto, saida_docx)
                    st.session_state.caminho_peticao = str(saida_docx)

                dados_docx = saida_docx.read_bytes()
                st.download_button(
                    "Baixar Petição DOCX",
                    data=dados_docx,
                    file_name="peticao_revisional.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                )
                st.success("Petição gerada com sucesso.")
            except LookupError as e:
                st.warning(f"Foro: {e}. Marque 'Confirmar foro manualmente' e tente novamente.")
            except (ValueError, FileNotFoundError, OSError) as e:
                st.error(f"Erro ao gerar petição: {e}")

        if gerar_laudo or gerar_ambos:
            try:
                with st.spinner("Gerando laudo técnico PDF..."):
                    saida_pdf = temp_dir / "laudo_tecnico.pdf"
                    gerar_laudo_pdf(
                        contrato,
                        resultado,
                        saida_pdf,
                        taxa_bacen=st.session_state.get("taxa_bacen"),
                    )
                    st.session_state.caminho_laudo = str(saida_pdf)

                dados_pdf = saida_pdf.read_bytes()
                st.download_button(
                    "Baixar Laudo PDF",
                    data=dados_pdf,
                    file_name="laudo_tecnico.pdf",
                    mime="application/pdf",
                    use_container_width=True,
                )
                st.success("Laudo gerado com sucesso.")
            except (ValueError, FileNotFoundError, OSError) as e:
                st.error(f"Erro ao gerar laudo: {e}")

        if gerar_docs_cliente or gerar_ambos:
            try:
                with st.spinner("Gerando contrato de prestação de serviços..."):
                    saida_contrato = temp_dir / "contrato_prestacao_servicos.docx"
                    gerar_contrato_prestacao(
                        autor, patrono, contrato, saida_contrato,
                        chave_pix=chave_pix,
                    )
                dados_contrato = saida_contrato.read_bytes()
                st.download_button(
                    "Baixar Contrato de Prestação",
                    data=dados_contrato,
                    file_name="contrato_prestacao_servicos.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                )

                with st.spinner("Gerando procuração particular..."):
                    saida_procuracao = temp_dir / "procuracao_particular.docx"
                    gerar_procuracao(
                        autor, patrono, contrato, saida_procuracao,
                        banco_autor=banco_cliente,
                        agencia_autor=agencia_cliente,
                        conta_autor=conta_cliente,
                    )
                dados_procuracao = saida_procuracao.read_bytes()
                st.download_button(
                    "Baixar Procuração Particular",
                    data=dados_procuracao,
                    file_name="procuracao_particular.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    use_container_width=True,
                )
                st.success("Contrato e procuração gerados com sucesso.")
            except (ValueError, FileNotFoundError, OSError) as e:
                st.error(f"Erro ao gerar documentos do cliente: {e}")

    st.divider()
    if st.button("Voltar ao Cálculo"):
        voltar_etapa()
        st.rerun()
