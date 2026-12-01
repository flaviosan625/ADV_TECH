# Pull Request Template

## Descrição
<!-- Resuma brevemente a mudança proposta, por que ela foi feita e quais problemas resolve. -->

## Tipo de mudança
- [ ] Nova funcionalidade (feature)
- [ ] Correção de bug (bugfix)
- [ ] Refatoração / melhoria de código
- [ ] Atualização de documentação

## Checklist de implementação
- [ ] **Planejamento** definido e registrado na issue correspondente.
- [ ] Branch criada seguindo a convenção `type/descricao`.
- [ ] Código implementado de acordo com as boas práticas do projeto.
- [ ] **Testes automáticos** adicionados (verifique que o teste de validação de fontes está presente).
- [ ] Todos os testes locais passam (`pytest -q`).
- [ ] Cobertura de teste nas áreas modificadas **≥ 90 %**.
- [ ] Linter/formatter executado sem erros.
- [ ] Documentação atualizada (README, docstrings, diagramas).

## Como validar
1. **Execute os testes**:
   ```bash
   pytest -q
   ```
2. **Cheque a cobertura** (ex.: usando `coverage`):
   ```bash
   coverage run -m pytest && coverage report -m
   ```
3. **Valide fontes** – garanta que o teste `test_source_validation.py` (ou equivalente) esteja incluído e aprovado.

## Screenshots / Demo (se aplicável)
<!-- Anexe imagens, GIFs ou links para demonstração visual da funcionalidade. -->

## Referências
- Issue vinculada: #<numero>
- Documentos de design: (links, se houver)

---
*Ao submeter este PR, você confirma que todas as regras de validação acima foram atendidas.*