"""Pipeline híbrido de extração estruturada de CCBs multi-financeiras (Issue #14)."""

from __future__ import annotations

import base64
import shutil
from pathlib import Path
from typing import Any, Protocol

import anthropic

from adv_tech.config import Settings
from adv_tech.extrator_ccb.auditor import auditar_contrato
from adv_tech.extrator_ccb.normalizador import (
    normalizar_contrato_extraido,
    sanitizar_pii_para_ia,
)
from adv_tech.extrator_ccb.schemas import (
    AlertaAuditoria,
    BemOperacao,
    CoberturaSeguro,
    ContratoExtraido,
    InstituicaoFinanceira,
    ModalidadeCCB,
    SeguroExtraido,
    TarifaAcessoria,
)
from adv_tech.motor_pdf import ResultadoPDF, ler_pdf


class ProvedorExtracaoIA(Protocol):
    """Protocolo para provedores de extração estruturada (Anthropic, mock, etc.)."""

    def extrair(self, resultado_pdf: ResultadoPDF, prompt: str) -> ContratoExtraido:
        """Recebe páginas extraídas/rasterizadas e retorna ContratoExtraido validado."""


class ProvedorAnthropic:
    """Extrator estruturado via Claude API (texto digital + Vision para páginas escaneadas)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "claude-sonnet-4-5-20250929",
    ) -> None:
        key = api_key or Settings().anthropic_api_key
        if not key:
            raise ValueError("ANTHROPIC_API_KEY não configurada para extração por IA.")
        self._client = anthropic.Anthropic(api_key=key)
        self._model = model

    def extrair(self, resultado_pdf: ResultadoPDF, prompt: str) -> ContratoExtraido:
        """Envia texto + imagens escaneadas exigindo tool-use no schema ContratoExtraido."""
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        for pag in resultado_pdf.paginas:
            if not pag.tem_texto and pag.imagem_path:
                img_path = Path(pag.imagem_path)
                if img_path.exists():
                    b64 = base64.standard_b64encode(img_path.read_bytes()).decode("ascii")
                    content.append(
                        {"type": "text", "text": f"Imagem rasterizada da página {pag.numero}:"}
                    )
                    content.append(
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": b64,
                            },
                        }
                    )

        tool_def = {
            "name": "registrar_contrato_extraido",
            "description": "Registra os dados financeiros e jurídicos extraídos da CCB.",
            "input_schema": ContratoExtraido.model_json_schema(),
        }

        resp = self._client.messages.create(
            model=self._model,
            max_tokens=4096,
            system=(
                "Você é um perito bancário e jurídico brasileiro. Extraia com precisão os dados "
                "da CCB de qualquer instituição financeira, preservando os nomes literais de "
                "tarifas e seguros, citando trecho_literal e pagina exata. Nunca invente valores."
            ),
            tools=[tool_def],
            tool_choice={"type": "tool", "name": "registrar_contrato_extraido"},
            messages=[{"role": "user", "content": content}],
        )

        for block in resp.content:
            if getattr(block, "type", None) == "tool_use":
                return ContratoExtraido.model_validate(block.input)
        raise RuntimeError("Resposta da IA não retornou payload estruturado.")


class ProvedorGemini:
    """Extrator estruturado via Google Gemini API (texto + visão)."""

    MODELOS_FALLBACK: tuple[str, ...] = (
        "gemini-3.8-flash",
        "gemini-3.5-flash-lite",
    )
    _SYSTEM_PROMPT = (
        "Você é um perito bancário e jurídico brasileiro. Extraia com precisão os dados "
        "da CCB de qualquer instituição financeira, preservando os nomes literais de "
        "tarifas e seguros, citando trecho_literal e pagina exata. Nunca invente valores. "
        "Responda SOMENTE com JSON válido no schema solicitado, sem markdown ou texto extra."
    )

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gemini-3.8-flash",
    ) -> None:
        from google import genai

        key = (api_key or Settings().gemini_api_key).strip()
        if not key:
            raise ValueError("GEMINI_API_KEY não configurada para extração por IA.")
        self._client = genai.Client(api_key=key)
        self._modelos = tuple(dict.fromkeys([model, *self.MODELOS_FALLBACK]))

    def extrair(self, resultado_pdf: ResultadoPDF, prompt: str) -> ContratoExtraido:
        """Envia texto + imagens para o Gemini e retorna ContratoExtraido validado."""
        import json

        from google.genai import errors as genai_errors
        from PIL import Image

        parts: list[Any] = [prompt]
        schema_json = json.dumps(ContratoExtraido.model_json_schema(), ensure_ascii=False)
        parts.append(
            f"\n\nRetorne SOMENTE um JSON válido que siga este schema:\n{schema_json}"
        )

        imagens: list[Image.Image] = []
        try:
            for pag in resultado_pdf.paginas:
                if not pag.tem_texto and pag.imagem_path:
                    img_path = Path(pag.imagem_path)
                    if img_path.exists():
                        with Image.open(img_path) as raw:
                            img = raw.copy()
                        imagens.append(img)
                        parts.append(f"Imagem rasterizada da página {pag.numero}:")
                        parts.append(img)

            resp = None
            ultimo_erro: Exception | None = None
            for nome_modelo in self._modelos:
                try:
                    resp = self._client.models.generate_content(
                        model=nome_modelo,
                        contents=parts,
                        config={
                            "system_instruction": self._SYSTEM_PROMPT,
                            "response_mime_type": "application/json",
                        },
                    )
                    break
                except (genai_errors.APIError, genai_errors.ServerError) as exc:
                    ultimo_erro = exc
                    continue

            if resp is None:
                raise RuntimeError(
                    f"Falha ao consultar Gemini ({type(ultimo_erro).__name__}): {ultimo_erro}"
                ) from ultimo_erro
        finally:
            for img in imagens:
                img.close()

        texto_resp = resp.text.strip()
        if texto_resp.startswith("```"):
            texto_resp = texto_resp.split("\n", 1)[1].rsplit("```", 1)[0].strip()

        dados = json.loads(texto_resp)
        return ContratoExtraido.model_validate(dados)


def montar_prompt_extracao(resultado_pdf: ResultadoPDF, redact_pii: bool = True) -> str:
    """Monta prompt multi-páginas com redação opcional de PII (LGPD)."""
    partes = [
        f"Documento PDF ({resultado_pdf.total_paginas} páginas, tipo={resultado_pdf.tipo}).",
        (
            "Extraia todos os dados do Quadro Resumo, taxas, CET, seguros, tarifas, IOF, "
            "cláusulas e identificação do bem, quando constar no documento."
        ),
    ]
    for pag in resultado_pdf.paginas:
        if pag.tem_texto:
            texto = sanitizar_pii_para_ia(pag.texto) if redact_pii else pag.texto
            partes.append(f"\n--- PÁGINA {pag.numero} ---\n{texto}")
        else:
            partes.append(
                f"\n--- PÁGINA {pag.numero} ---\n[Página escaneada enviada como imagem]"
            )
    return "\n".join(partes)


def _limpar_imagens_temporarias(resultado_pdf: ResultadoPDF) -> None:
    pastas: set[Path] = set()
    for pag in resultado_pdf.paginas:
        if pag.imagem_path:
            pastas.add(Path(pag.imagem_path).parent)
    for pasta in pastas:
        if pasta.exists():
            shutil.rmtree(pasta, ignore_errors=True)


def extrair_ccb(
    caminho_pdf: str | Path,
    *,
    senha: str | None = None,
    profissao_cliente: str = "",
    domicilio_cidade: str = "",
    domicilio_uf: str = "",
    provedor_ia: ProvedorExtracaoIA | None = None,
    redact_pii: bool | None = None,
    limpar_temp: bool = True,
) -> ContratoExtraido:
    """Extrai dados estruturados de uma CCB de qualquer financeira e executa auditoria."""
    cfg = Settings()
    aplicar_redacao = cfg.adv_tech_redact_pii if redact_pii is None else redact_pii

    resultado_pdf = ler_pdf(caminho_pdf, senha=senha)
    try:
        prompt = montar_prompt_extracao(resultado_pdf, redact_pii=aplicar_redacao)
        extrator_ia = provedor_ia or ProvedorAnthropic()
        bruto = extrator_ia.extrair(resultado_pdf, prompt)
    finally:
        if limpar_temp:
            _limpar_imagens_temporarias(resultado_pdf)

    texto_completo = "\n".join(p.texto for p in resultado_pdf.paginas if p.texto)
    normalizado = normalizar_contrato_extraido(bruto, texto_referencia=texto_completo)
    alertas = auditar_contrato(
        normalizado,
        profissao_cliente=profissao_cliente,
        domicilio_cidade=domicilio_cidade,
        domicilio_uf=domicilio_uf,
        texto_completo=texto_completo,
    )

    confianca = normalizado.nivel_confianca
    if any(a.tipo == "divergencia_matematica" for a in alertas):
        confianca = "baixo"
    elif resultado_pdf.tipo != "digital" and confianca == "alto":
        confianca = "medio"

    return normalizado.model_copy(
        update={"alertas_auditoria": alertas, "nivel_confianca": confianca}
    )


def validar_extracao_humana(
    contrato: ContratoExtraido,
    correcoes: dict[str, Any] | None = None,
    *,
    profissao_cliente: str = "",
    domicilio_cidade: str = "",
    domicilio_uf: str = "",
) -> ContratoExtraido:
    """Aplica revisão human-in-the-loop, re-normaliza e re-audita o contrato."""
    dados = contrato.model_dump()
    if correcoes:
        dados.update(correcoes)
    revalidado = ContratoExtraido.model_validate(dados)
    normalizado = normalizar_contrato_extraido(revalidado)
    alertas = auditar_contrato(
        normalizado,
        profissao_cliente=profissao_cliente,
        domicilio_cidade=domicilio_cidade,
        domicilio_uf=domicilio_uf,
    )
    confianca = "baixo" if any(a.tipo == "divergencia_matematica" for a in alertas) else "alto"
    return normalizado.model_copy(
        update={"alertas_auditoria": alertas, "nivel_confianca": confianca}
    )


__all__ = [
    "AlertaAuditoria",
    "BemOperacao",
    "CoberturaSeguro",
    "ContratoExtraido",
    "InstituicaoFinanceira",
    "ModalidadeCCB",
    "ProvedorAnthropic",
    "ProvedorExtracaoIA",
    "ProvedorGemini",
    "SeguroExtraido",
    "TarifaAcessoria",
    "extrair_ccb",
    "montar_prompt_extracao",
    "validar_extracao_humana",
]
