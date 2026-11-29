# ADV_TECH

Automação jurídica e financeira para **revisão de contratos bancários (CCBs de quaisquer financeiras do mercado)** e **cancelamento/restituição de seguro prestamista**, operando em duas esteiras (extrajudicial e judicial) com compliance OAB e LGPD.

## Arquitetura (Fase 1 — MVP)

- **Orquestração:** `n8n` (Queue Mode + Wait Node) + `PostgreSQL` + `Redis`
- **Backend & Microserviços:** Python 3.12+ / FastAPI / Pydantic v2 / Celery
- **Motor PDF (sem MuPDF):** `pypdfium2` + `pdfplumber` + `pypdf` + `Pillow` + `reportlab`
- **Extração Multi-Financeiras:** Schema canônico + `config/sinonimos_encargos.yaml` + auditoria matemática
- **Cálculo Financeiro:** Price/SAC, API BACEN SGS (`config/bacen_series.yaml`), *pro rata temporis* (CNSP 439/2022) e Valor da Causa (Art. 292 CPC)
- **Geração de Peças:** `docxtpl` (templates DOCX com flexão de gênero e blocos condicionais) + `reportlab` (laudos PDF)

## Restrições Obrigatórias

1. **Zero MuPDF:** É proibido usar `mupdf`, `PyMuPDF`, `fitz` ou `mutool` em qualquer camada.
2. **Duas Esteiras:** Separação estrita entre empresa extrajudicial e escritório de advocacia (OAB Provimento 205/2021).
3. **LGPD:** Dados pessoais e CCBs reais de clientes nunca devem ser versionados no Git nem registrados em logs.

## Setup Local

```bash
uv venv --python 3.12
uv pip install -e ".[dev]"
python scripts/check_no_mupdf.py
pytest
```
