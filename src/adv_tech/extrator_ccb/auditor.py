"""Auditor automático de red flags jurídicos e financeiros em CCBs (Issue #14)."""

from __future__ import annotations

import re
import unicodedata

from adv_tech.extrator_ccb.schemas import AlertaAuditoria, ContratoExtraido

_PROFISSOES_SEM_CLT = (
    "rural",
    "lavrador",
    "agricultor",
    "autonom",
    "mei",
    "empresar",
    "aposentad",
    "pensionista",
    "informal",
)

_TERMOS_COBERTURA_CLT = ("desemprego", "clt", "vinculo empregaticio")


def _norm(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto or "")
    sem = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem).strip().lower()


def auditar_contrato(
    contrato: ContratoExtraido,
    *,
    profissao_cliente: str = "",
    domicilio_cidade: str = "",
    domicilio_uf: str = "",
    texto_completo: str = "",
) -> list[AlertaAuditoria]:
    """Executa as 6 regras universais de auditoria cruzada sobre o contrato extraído."""
    alertas: list[AlertaAuditoria] = list(contrato.alertas_auditoria)
    # Remove divergencia_matematica antiga para recalcular com base atualizada
    alertas = [a for a in alertas if a.tipo != "divergencia_matematica"]

    texto_norm = _norm(texto_completo)
    prof_norm = _norm(profissao_cliente)

    # 1. Seguro incompatível com profissão
    if prof_norm and any(p in prof_norm for p in _PROFISSOES_SEM_CLT):
        for seg in contrato.seguros:
            for cob in seg.coberturas:
                cob_norm = _norm(f"{cob.tipo} {cob.elegibilidade}")
                if any(t in cob_norm for t in _TERMOS_COBERTURA_CLT):
                    alertas.append(
                        AlertaAuditoria(
                            tipo="seguro_incompativel_profissao",
                            descricao=(
                                f"Cobertura '{cob.tipo}' (R$ {cob.valor:.2f}) incompatível "
                                f"com a profissão '{profissao_cliente}'."
                            ),
                            trecho_literal=seg.trecho_literal or cob.elegibilidade,
                            pagina=seg.pagina,
                        )
                    )

    # 2. Oferta Combo / majoração de taxa em caso de cancelamento
    if texto_norm and ("oferta combo" in texto_norm or "cancelamento do seguro" in texto_norm):
        alertas.append(
            AlertaAuditoria(
                tipo="oferta_combo",
                descricao="Indício de cláusula Oferta Combo vinculando taxa de juros à manutenção do seguro.",
                trecho_literal="Oferta Combo / vinculação da taxa ao seguro",
                pagina=0,
            )
        )

    # 3. Contradição na forma de cobrança (boleto/custeado vs financiado na CCB)
    for seg in contrato.seguros:
        custeio_norm = _norm(seg.forma_custeio_declarada)
        if seg.financiado_junto and any(
            k in custeio_norm for k in ("boleto", "custeado pelo seguro", "a vista")
        ):
            alertas.append(
                AlertaAuditoria(
                    tipo="contradicao_cobranca",
                    descricao=(
                        f"Seguro '{seg.nome_literal}' (R$ {seg.valor_premio:.2f}) declara "
                        f"'{seg.forma_custeio_declarada}', mas está financiado na CCB."
                    ),
                    trecho_literal=seg.trecho_literal or seg.forma_custeio_declarada,
                    pagina=seg.pagina,
                )
            )

    # 4. Venda casada (Tema 972 STJ)
    for seg in contrato.seguros:
        if seg.valor_premio > 0 and (
            not seg.termo_apartado
            or not seg.opcao_recusa_explicita
            or not seg.liberdade_escolha_seguradora
        ):
            alertas.append(
                AlertaAuditoria(
                    tipo="venda_casada",
                    descricao=(
                        f"Indício de venda casada (Tema 972 STJ) no seguro '{seg.nome_literal}': "
                        f"termo_apartado={seg.termo_apartado}, "
                        f"opcao_recusa={seg.opcao_recusa_explicita}, "
                        f"liberdade_escolha={seg.liberdade_escolha_seguradora}."
                    ),
                    trecho_literal=seg.trecho_literal,
                    pagina=seg.pagina,
                )
            )

    # 5. Divergência matemática na equação da CCB
    from adv_tech.calculo.amortizacao import validar_equacao_ccb

    valida, diff = validar_equacao_ccb(contrato)
    if not valida and contrato.valor_total_financiado > 0:
        alertas.append(
            AlertaAuditoria(
                tipo="divergencia_matematica",
                descricao=(
                    f"Equação da CCB não fecha: diferença de R$ {diff:.2f} em relação ao "
                    f"valor total financiado (R$ {contrato.valor_total_financiado:.2f})."
                ),
                pagina=0,
            )
        )

    # 6. Foro / local de emissão diverso do domicílio do consumidor (Art. 101, I, CDC)
    if (
        domicilio_cidade
        and contrato.local_assinatura_cidade
        and _norm(domicilio_cidade) != _norm(contrato.local_assinatura_cidade)
    ):
        alertas.append(
            AlertaAuditoria(
                tipo="foro_desfavoravel",
                descricao=(
                    f"Contrato emitido em {contrato.local_assinatura_cidade}/"
                    f"{contrato.local_assinatura_uf}, distinto do domicílio em "
                    f"{domicilio_cidade}/{domicilio_uf} (Art. 101, I, CDC)."
                ),
                pagina=0,
            )
        )

    # Deduplicação preservando ordem
    vistos: set[tuple[str, int, str]] = set()
    unicos: list[AlertaAuditoria] = []
    for alerta in alertas:
        chave = (alerta.tipo, alerta.pagina, alerta.descricao[:80])
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(alerta)
    return unicos
