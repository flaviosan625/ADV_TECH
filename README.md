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

## Geração de petição e laudo (#16)

O módulo `adv_tech.gerador` recebe um `ContratoExtraido` revisado e o respectivo
`ResultadoCalculo`. O PDF usa os cenários do cálculo e, quando houver um
`TaxaBacen` detalhado, inclui série SGS, competência e fonte. A petição usa
`templates/revisional_veiculo_v1.docx` e exige os dados de qualificação e
patrono. O endereço da instituição ré vem, por ordem, do argumento explícito,
da CCB ou do catálogo, quando verificado; sem endereço, a geração falha.
O cálculo carrega uma assinatura da CCB usada, e os dois documentos recusam
um resultado associado a outra versão do contrato.
Uma taxa numérica informada sem `TaxaBacen` detalhado aparece como referência
manual, sem atribuição de fonte SGS. A fonte detalhada deve apontar para a série
oficial e cobrir a competência usada.

```python
from adv_tech.gerador import gerar_laudo_pdf, gerar_peticao, preparar_contexto_peticao

# autor: DadosAutor; patrono: DadosPatrono; contrato: ContratoExtraido
# resultado: ResultadoCalculo produzido por adv_tech.calculo.calcular
contexto = preparar_contexto_peticao(
    autor, patrono, contrato, resultado
)
gerar_peticao("templates/revisional_veiculo_v1.docx", contexto, "output/peticao.docx")
gerar_laudo_pdf(contrato, resultado, "output/laudo.pdf")
print(contexto["sistema_e_cidade"])
```

O catálogo `config/comarcas.yaml` contém entradas verificadas para Montes
Claros/MG, São Paulo/SP e Salvador/BA. A resolução usa CEP catalogado e,
quando a faixa não está disponível, cidade/UF; devolve `cep_confirmado=False`
nesse caso. Com CEP fora da faixa, a petição só é preparada se o operador
conferir comarca e sistema e passar `foro_confirmado_manualmente=True`.
Um foro desconhecido gera `LookupError`. O campo `sistema` aceita
eproc, PJe e e-SAJ, mas o catálogo não presume o sistema apenas pela UF.
As fontes e a data de revisão acompanham cada entrada e devem ser atualizadas
quando o tribunal mudar o peticionamento.

O catálogo contém endereços oficiais de BV, Itaú e Pan; para outras instituições,
informe ou extraia o endereço da CCB. A profissão pode ser fornecida já
flexionada em `DadosAutor.profissao` ou como radical em `profissao_base` (por
exemplo, `"profissional autônom"`, que resulta em `autônomo`/`autônoma`).
Quando a CCB não informa o sistema de amortização, a tabela do laudo sinaliza
que Price é apenas uma hipótese de simulação. Para SAC, as até 12 parcelas
vincendas do valor da causa são somadas individualmente.

O DOCX versionado é um template-base editável. O modelo da advogada referido
na issue #16 não está no repositório; o texto jurídico do template precisa
ser confrontado com esse modelo antes de uso em um caso real. Para alterá-lo,
edite `scripts/gerar_template_revisional.py` e execute o script novamente.
Arquivos gerados e dados pessoais permanecem fora do Git pelas regras de
`.gitignore`.
O catálogo de comarcas é inicial e cobre apenas as três localidades listadas;
os testes de Itaú e Pan usam contratos sintéticos distintos até existirem casos
anonimizados e revisados dessas instituições.
