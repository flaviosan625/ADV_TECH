"""Extrator de CCB baseado em regex e tabelas — sem dependência de IA."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

from adv_tech.extrator_ccb.auditor import auditar_contrato
from adv_tech.extrator_ccb.normalizador import (
    identificar_instituicao,
    normalizar_contrato_extraido,
)
from adv_tech.extrator_ccb.schemas import (
    ContratoExtraido,
    DadosCliente,
    SeguroExtraido,
    TarifaAcessoria,
)
from adv_tech.motor_pdf import ResultadoPDF, ler_pdf

_RE_CNPJ = re.compile(r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}")
_RE_DATA = re.compile(r"\b(\d{2}/\d{2}/\d{4})\b")
_RE_MOEDA = re.compile(r"R\$\s*([\d.]+,\d{2})")
_RE_TAXA_MENSAL = re.compile(
    r"(?:"
    r"(\d+[.,]\d+)\s*%\s*(?:a\.?\s*m\.?|ao\s*m[eê]s|mensal)"
    r"|"
    r"(?:mensal|a\.?\s*m\.?)\s*[:\-]?\s*%?\s*(?:a\.?\s*m\.?\s*[:\-]?\s*)?(\d+[.,]\d+)\s*%"
    r"|"
    r"(?:taxa\s*(?:de\s*)?juros?\s*mensal)\s*[:\-]?\s*(\d+[.,]\d+)\s*%"
    r")",
    re.IGNORECASE,
)
_RE_TAXA_ANUAL = re.compile(
    r"(?:"
    r"(\d+[.,]\d+)\s*%\s*(?:a\.?\s*a\.?|ao\s*ano|anual)"
    r"|"
    r"(?:anual|a\.?\s*a\.?)\s*[:\-]?\s*%?\s*(?:a\.?\s*a\.?\s*[:\-]?\s*)?(\d+[.,]\d+)\s*%"
    r"|"
    r"(?:taxa\s*(?:de\s*)?juros?\s*anual)\s*[:\-]?\s*(\d+[.,]\d+)\s*%"
    r")",
    re.IGNORECASE,
)
_RE_CET_MENSAL = re.compile(
    r"CET[^%]*?(\d+[.,]\d+)\s*%\s*(?:a\.?\s*m|mensal)"
    r"|"
    r"CET\s*mensal\s*[:\-]?\s*(\d+[.,]\d+)\s*%",
    re.IGNORECASE,
)
_RE_CET_ANUAL = re.compile(
    r"CET[^%]*?(\d+[.,]\d+)\s*%\s*(?:a\.?\s*a|anual)"
    r"|"
    r"CET\s*anual\s*[:\-]?\s*(\d+[.,]\d+)\s*%",
    re.IGNORECASE,
)
_RE_PRAZO = re.compile(
    r"(?:"
    r"(\d+)\s*(?:parcelas?|meses|presta[çc][õo]es)"
    r"|"
    r"(?:n[úu]mero\s*de\s*parcelas?\s*(?:mensais?)?\s*[:\-]?\s*)(\d+)"
    r"|"
    r"(?:prazo\s*(?:do\s*)?(?:contrato|financiamento)\s*[:\-]?\s*)(\d+)"
    r"|"
    r"(?:quantidade\s*de\s*parcelas?\s*[:\-]?\s*)(\d+)"
    r")",
    re.IGNORECASE,
)
_RE_IOF = re.compile(r"IOF[^R]*R\$\s*([\d.]+,\d{2})", re.IGNORECASE)
_RE_CCB_NUM = re.compile(
    r"(?:CCB|C[ée]dula|Contrato|Opera[çc][ãa]o)[^\d]{0,30}(?:n[ºo°.]?\s*)?(\d[\d./-]+\d)",
    re.IGNORECASE,
)
_RE_AMORT = re.compile(r"(Tabela\s*Price|PRICE|SAC|Amortiza[çc][ãa]o\s*Constante)", re.IGNORECASE)

_RE_CPF = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}")
_RE_CEP = re.compile(r"\d{5}-\d{3}")
_RE_ESTADO_CIVIL = re.compile(
    r"\b(solteir[oa]|casad[oa]|divorciad[oa]|vi[úu]v[oa]|uni[ãa]o\s*est[áa]vel)\b",
    re.IGNORECASE,
)
_RE_UF = re.compile(r"\b(AC|AL|AM|AP|BA|CE|DF|ES|GO|MA|MG|MS|MT|PA|PB|PE|PI|PR|RJ|RN|RO|RR|RS|SC|SE|SP|TO)\b")

_TERMOS_SEGURO = re.compile(
    r"(prestamista|prote[çc][ãa]o\s*financeira|acidentes?\s*pessoais|"
    r"seguro\s*auto|auto\s*seguro|assist[eê]ncia|seguro\s*vida|MIP|DFI|"
    r"m[ãa]o\s*na\s*roda|casco|roubo|furto|colisão|"
    r"seguro\s*AP|A\.?\s*P\.?\s*(?:seguro)?|"
    r"seguro\s*(?:do\s*)?ve[ií]culo|seguro)", re.IGNORECASE
)
_CABECALHO_PREMIO = re.compile(
    r"\b(?:pr[eê]mio|valor\s+(?:do\s+)?seguro|valor\s+cobrado)\b",
    re.IGNORECASE,
)
_TERMOS_TARIFA = re.compile(
    r"(tarifa\s*de?\s*cadastro|TAC|tarifa\s*de?\s*avalia[çc][ãa]o|"
    r"avalia[çc][ãa]o\s*(?:do\s*)?(?:bem|ve[ií]culo)|"
    r"registro\s*(?:de?\s*)?(?:contrato|tr[âa]nsito)|"
    r"servi[çc]os?\s*de?\s*terceiros|"
    r"correspondente\s*banc[áa]rio|grav[áa]me|aliena[çc][ãa]o|"
    r"inclus[ãa]o\s*(?:de\s*)?grav[áa]me)", re.IGNORECASE
)


def _first_group(m: re.Match) -> str:
    """Retorna o primeiro grupo de captura não-None de um match com alternativas."""
    for g in m.groups():
        if g is not None:
            return g
    return ""


def _parse_brl(texto: str) -> float:
    return float(texto.replace(".", "").replace(",", "."))


def _parse_pct(texto: str) -> float:
    return float(texto.replace(",", "."))


def _parse_data(texto: str) -> date | None:
    try:
        d, m, a = texto.split("/")
        return date(int(a), int(m), int(d))
    except (ValueError, IndexError):
        return None


def _extrair_valores_contextuais(texto: str) -> dict[str, float]:
    """Extrai valores monetários tentando associar pelo contexto textual próximo."""
    resultados: dict[str, float] = {}
    padroes_contexto = [
        (r"(?:valor\s*(?:do\s*)?(?:bem|cr[ée]dito|ve[ií]culo))[^\d]*R\$\s*([\d.]+,\d{2})",
         "valor_bem_ou_credito"),
        (r"(?:entrada|sinal)[^\d]*R\$\s*([\d.]+,\d{2})", "valor_entrada"),
        (r"(?:l[ií]quido\s*liberado|valor\s*liberado)[^\d]*R\$\s*([\d.]+,\d{2})",
         "valor_liquido_liberado"),
        (r"(?:total\s*(?:do\s*)?financiado|valor\s*(?:total\s*)?financiado|total\s*a\s*pagar|total\s*do\s*cr[ée]dito)[^\d]*R\$\s*([\d.]+,\d{2})",
         "valor_total_financiado"),
        (r"(?:valor\s*(?:de\s*cada\s*)?(?:da\s*)?parcela\s*(?:mensal)?|presta[çc][ãa]o\s*mensal|parcela\s*mensal|PMT)[^\d]*R\$\s*([\d.]+,\d{2})",
         "valor_parcela"),
        (r"R\$\s*([\d.]+,\d{2})\s*(?:por\s*parcela|/\s*parcela|mensal)",
         "valor_parcela"),
    ]
    for padrao, campo in padroes_contexto:
        m = re.search(padrao, texto, re.IGNORECASE)
        if m:
            resultados[campo] = _parse_brl(m.group(1))
    return resultados


def _extrair_seguros_de_tabelas(tabelas: list[list[list[str | None]]]) -> list[SeguroExtraido]:
    """Tenta encontrar seguros nas tabelas extraídas pelo pdfplumber."""
    seguros: list[SeguroExtraido] = []
    for tabela in tabelas:
        if not tabela or len(tabela) < 2:
            continue
        cabecalho = [str(c or "").strip() for c in tabela[0]]
        colunas_premio = [
            indice
            for indice, celula in enumerate(cabecalho)
            if _CABECALHO_PREMIO.search(celula)
        ]
        if not colunas_premio and not _TERMOS_SEGURO.search(" ".join(cabecalho)):
            continue
        for linha in tabela[1:]:
            celulas = [str(c or "").strip() for c in linha]
            texto_linha = " ".join(celulas)
            if not _TERMOS_SEGURO.search(texto_linha):
                continue
            nome = next(
                (celula for celula in celulas if _TERMOS_SEGURO.search(celula)),
                None,
            )
            if nome is None:
                continue
            if colunas_premio:
                celulas_valor = [
                    celulas[indice]
                    for indice in colunas_premio
                    if indice < len(celulas)
                ]
            else:
                celulas_valor = celulas
            valores = {
                _parse_brl(m.group(1))
                for celula in celulas_valor
                if (m := re.search(r"([\d.]+,\d{2})", celula))
            }
            valor = valores.pop() if len(valores) == 1 else 0.0
            if valor <= 0:
                continue
            seguros.append(
                SeguroExtraido(
                    nome_literal=nome,
                    valor_premio=valor,
                )
            )
    return seguros


def _extrair_tarifas_de_tabelas(tabelas: list[list[list[str | None]]]) -> list[TarifaAcessoria]:
    """Tenta encontrar tarifas acessórias nas tabelas extraídas pelo pdfplumber."""
    tarifas: list[TarifaAcessoria] = []
    for tabela in tabelas:
        if not tabela or len(tabela) < 2:
            continue
        for linha in tabela[1:]:
            celulas = [str(c or "").strip() for c in linha]
            texto_linha = " ".join(celulas)
            if not _TERMOS_TARIFA.search(texto_linha):
                continue
            valor = 0.0
            for cel in celulas:
                m = re.search(r"([\d.]+,\d{2})", cel)
                if m:
                    valor = _parse_brl(m.group(1))
                    break
            tarifas.append(
                TarifaAcessoria(
                    nome_literal=celulas[0] if celulas else "Tarifa detectada",
                    valor=valor,
                )
            )
    return tarifas


def _extrair_seguros_do_texto(texto: str) -> list[SeguroExtraido]:
    """Fallback: busca seguros no texto corrido com valor associado."""
    seguros: list[SeguroExtraido] = []
    for m in _TERMOS_SEGURO.finditer(texto):
        inicio = m.start()
        trecho = texto[max(0, inicio - 40) : inicio + 200]
        valor_m = _RE_MOEDA.search(trecho[m.start() - max(0, inicio - 40):])
        if not valor_m:
            valor_m = _RE_MOEDA.search(trecho)
        valor = _parse_brl(valor_m.group(1)) if valor_m else 0.0
        nome = m.group(0).strip()
        if nome.lower() == "seguro" and len(nome) < 8:
            continue
        if not any(s.nome_literal.lower() == nome.lower() for s in seguros):
            seguros.append(SeguroExtraido(nome_literal=nome, valor_premio=valor))
    return seguros


def _extrair_tarifas_do_texto(texto: str) -> list[TarifaAcessoria]:
    """Fallback: busca tarifas no texto corrido com valor associado."""
    tarifas: list[TarifaAcessoria] = []
    for m in _TERMOS_TARIFA.finditer(texto):
        inicio = m.start()
        trecho = texto[max(0, inicio - 20) : inicio + 120]
        valor_m = _RE_MOEDA.search(trecho)
        valor = _parse_brl(valor_m.group(1)) if valor_m else 0.0
        nome = m.group(0).strip()
        if not any(t.nome_literal.lower() == nome.lower() for t in tarifas):
            tarifas.append(TarifaAcessoria(nome_literal=nome, valor=valor))
    return tarifas


def _extrair_dados_cliente(texto: str) -> DadosCliente:
    """Extrai dados pessoais do cliente/devedor do texto do contrato."""
    cliente = DadosCliente()

    cpfs = _RE_CPF.findall(texto)
    if cpfs:
        cliente.cpf = cpfs[0]

    m_civil = _RE_ESTADO_CIVIL.search(texto)
    if m_civil:
        cliente.estado_civil = m_civil.group(1).strip()

    ceps = _RE_CEP.findall(texto)
    if ceps:
        cliente.cep = ceps[0]

    nome_padroes = [
        re.compile(
            r"(?:emitente|devedor|comprador|cliente|mutu[áa]rio|financiad[oa]|contratante)"
            r"\s*[:\-]?\s*([A-ZÀ-Ú][A-ZÀ-Ú\s]{5,50})",
            re.IGNORECASE,
        ),
        re.compile(r"(?:nome|Sr\.?a?)\s*[:\-]?\s*([A-ZÀ-Ú][A-ZÀ-Ú\s]{5,50})"),
    ]
    for padrao in nome_padroes:
        m = padrao.search(texto)
        if m:
            nome = m.group(1).strip()
            if len(nome.split()) >= 2:
                cliente.nome = nome.title()
                break

    prof_padroes = [
        re.compile(
            r"(?:profiss[ãa]o|atividade)\s*[:\-]?\s*([A-Za-zÀ-ú\s]{3,40}?)(?:\s*[,;\n]|\s+(?:estado|CPF|RG|nascid))",
            re.IGNORECASE,
        ),
    ]
    for padrao in prof_padroes:
        m = padrao.search(texto)
        if m:
            prof = m.group(1).strip()
            if len(prof) > 2:
                cliente.profissao = prof.title()
                break

    end_padroes = [
        re.compile(
            r"(?:endere[çc]o|residente|domicili[oa]d[oa])\s*[:\-]?\s*(?:em\s+|na?\s+)?(.{10,120}?\d{5}-\d{3})",
            re.IGNORECASE,
        ),
    ]
    for padrao in end_padroes:
        m = padrao.search(texto)
        if m:
            end = m.group(1).strip()
            cliente.endereco = end
            break

    ufs = _RE_UF.findall(texto[500:2000])
    if ufs:
        cliente.uf = ufs[0]

    return cliente


def extrair_ccb_regex(
    caminho_pdf: str | Path,
    *,
    senha: str | None = None,
    profissao_cliente: str = "",
    domicilio_cidade: str = "",
    domicilio_uf: str = "",
) -> tuple[ContratoExtraido, ResultadoPDF]:
    """Extrai dados de CCB usando regex e tabelas, sem IA. Retorna contrato + resultado_pdf."""
    resultado_pdf = ler_pdf(caminho_pdf, senha=senha)

    texto_completo = "\n".join(p.texto for p in resultado_pdf.paginas if p.texto)
    todas_tabelas: list[list[list[str | None]]] = []
    for p in resultado_pdf.paginas:
        todas_tabelas.extend(p.tabelas)

    # --- CNPJs ---
    cnpjs = _RE_CNPJ.findall(texto_completo)
    cnpj_instituicao = cnpjs[0] if cnpjs else ""

    # --- Instituição ---
    instituicao = identificar_instituicao(
        texto=texto_completo[:2000], cnpj=cnpj_instituicao
    )

    # --- Número do contrato ---
    m_ccb = _RE_CCB_NUM.search(texto_completo)
    numero_ccb = m_ccb.group(1).strip() if m_ccb else ""

    # --- Datas ---
    datas = _RE_DATA.findall(texto_completo)
    data_contratacao = _parse_data(datas[0]) if datas else None

    # --- Valores contextuais ---
    valores = _extrair_valores_contextuais(texto_completo)

    # --- Fallback: maiores valores R$ para campos não preenchidos ---
    todos_valores = sorted(
        [_parse_brl(m) for m in _RE_MOEDA.findall(texto_completo)], reverse=True
    )
    if "valor_total_financiado" not in valores and len(todos_valores) >= 1:
        valores.setdefault("valor_total_financiado", todos_valores[0])
    if "valor_parcela" not in valores and len(todos_valores) >= 2:
        menores = [v for v in todos_valores if v < valores.get("valor_total_financiado", float("inf"))]
        if menores:
            valores.setdefault("valor_parcela", menores[0])

    # --- Taxas ---
    m_mensal = _RE_TAXA_MENSAL.search(texto_completo)
    taxa_mensal = _parse_pct(_first_group(m_mensal)) if m_mensal else 0.0

    m_anual = _RE_TAXA_ANUAL.search(texto_completo)
    taxa_anual = _parse_pct(_first_group(m_anual)) if m_anual else 0.0

    if (taxa_mensal < 0.5 and taxa_anual > 5.0) or (taxa_mensal == 0.0 and taxa_anual > 0):
        taxa_mensal = round(((1 + taxa_anual / 100) ** (1 / 12) - 1) * 100, 4)

    m_cet_m = _RE_CET_MENSAL.search(texto_completo)
    cet_mensal = _parse_pct(_first_group(m_cet_m)) if m_cet_m else 0.0

    m_cet_a = _RE_CET_ANUAL.search(texto_completo)
    cet_anual = _parse_pct(_first_group(m_cet_a)) if m_cet_a else 0.0

    # --- Prazo ---
    m_prazo = _RE_PRAZO.search(texto_completo)
    prazo = int(_first_group(m_prazo)) if m_prazo else 0

    # --- IOF (soma todos os valores de IOF encontrados) ---
    iof = 0.0
    for m_iof in _RE_IOF.finditer(texto_completo):
        iof += _parse_brl(m_iof.group(1))

    # --- Amortização ---
    m_amort = _RE_AMORT.search(texto_completo)
    sistema = "nao_informado"
    if m_amort:
        txt = m_amort.group(1).upper()
        if "PRICE" in txt:
            sistema = "price"
        elif "SAC" in txt or "CONSTANTE" in txt:
            sistema = "sac"

    # --- Seguros: tabelas primeiro, texto como fallback ---
    seguros = _extrair_seguros_de_tabelas(todas_tabelas)
    if not seguros:
        seguros = _extrair_seguros_do_texto(texto_completo)

    # --- Tarifas: tabelas primeiro, texto como fallback ---
    tarifas = _extrair_tarifas_de_tabelas(todas_tabelas)
    if not tarifas:
        tarifas = _extrair_tarifas_do_texto(texto_completo)

    # --- Dados do cliente ---
    cliente = _extrair_dados_cliente(texto_completo)

    contrato = ContratoExtraido(
        cliente=cliente,
        instituicao_financeira=instituicao,
        numero_contrato_ccb=numero_ccb,
        data_contratacao=data_contratacao,
        sistema_amortizacao=sistema,
        valor_bem_ou_credito=valores.get("valor_bem_ou_credito", 0.0),
        valor_entrada=valores.get("valor_entrada", 0.0),
        valor_liquido_liberado=valores.get("valor_liquido_liberado", 0.0),
        valor_total_financiado=valores.get("valor_total_financiado", 0.0),
        valor_parcela=valores.get("valor_parcela", 0.0),
        prazo_meses=prazo,
        taxa_juros_mensal_pct=taxa_mensal,
        taxa_juros_anual_pct=taxa_anual,
        cet_mensal_pct=cet_mensal,
        cet_anual_pct=cet_anual,
        iof_total=iof,
        seguros=seguros,
        tarifas_acessorias=tarifas,
        nivel_confianca="baixo",
    )

    normalizado = normalizar_contrato_extraido(contrato, texto_referencia=texto_completo[:3000])
    alertas = auditar_contrato(
        normalizado,
        profissao_cliente=profissao_cliente,
        domicilio_cidade=domicilio_cidade,
        domicilio_uf=domicilio_uf,
    )
    normalizado.alertas_auditoria = alertas

    return normalizado, resultado_pdf
