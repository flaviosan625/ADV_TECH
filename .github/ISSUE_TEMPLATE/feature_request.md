# Requisição de Funcionalidade

## Descrição
<!-- Descreva brevemente a funcionalidade desejada. -->

## Passo a passo da implementação
1. **Planejamento** – Defina o escopo da mudança e quais arquivos serão afetados.
2. **Crie a branch** – `git checkout -b feature/<nome-da-funcionalidade>`.
3. **Desenvolva** – Implemente a funcionalidade seguindo as boas práticas de código do projeto.
4. **Teste** – Adicione testes unitários e, se necessário, testes de integração. Certifique‑se de que o novo código:
   - Cobrem **100 %** das linhas modificadas.
   - Não introduzem regressões (executar `pytest` localmente).
5. **Documente** – Atualize a documentação (README, docstrings, etc.).
6. **Commit** – Escreva mensagens claras (`feat: <descrição curta>`).
7. **Abra o Pull Request** – Siga o template de PR abaixo.

## Critérios de Aceite (regra de validação)
- [ ] Código compilado/lintado sem erros.
- [ ] Todos os testes passam (`pytest -q`).
- [ ] Cobertura de testes >= 90 % nas áreas alteradas.
- [ ] Documentação atualizada.
- [ ] Review aprovado por ao menos **um** mantenedor.

---
*Esta issue segue a política de contribuição do projeto. Qualquer mudança deve respeitar as regras acima.*