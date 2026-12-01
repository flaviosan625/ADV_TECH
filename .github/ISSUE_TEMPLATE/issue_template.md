# Requisição de Funcionalidade (Template padrão para todas as issues)

## Descrição
<!-- Descreva brevemente a funcionalidade, bug ou melhoria desejada. -->

## Passo a passo da implementação (para novas funcionalidades)
1. **Planejamento** – Defina o escopo da mudança e quais arquivos serão afetados.
2. **Crie a branch** – `git checkout -b <tipo>/<nome-da-mudança>` (ex.: `feature/novo-modulo`).
3. **Desenvolva** – Implemente a alteração seguindo as boas práticas de código do projeto.
4. **Teste automático (obrigatório)** – Crie **testes unitários/integrados** que:
   - Validem que todo acesso a dados externos (APIs, arquivos de referência, bases de dados) seja feito **apenas de fontes confiáveis** (ex.: `https://api.gov.br`, repositórios GitHub com licença MIT/Apache, bases GCP, etc.).
   - Utilizem **mocks/fixtures** para garantir que a chamada a essas fontes seja verificada (ex.: `assert mock_get.called_once && mock_get.url in ALLOWED_SOURCES`).
   - Falhem caso a implementação tente acessar recurso não‑autorizado ou inexistente.
5. **Execute os testes** – Rode `pytest -q` e assegure que:
   - Cobertura das linhas modificadas **≥ 100 %**.
   - Não há regressões (todos os testes existentes continuam verdes).
6. **Documente** – Atualize README, docstrings e, se necessário, diagramas de fluxo.
7. **Commit** – Use mensagens claras (`feat: <descrição curta>` ou `fix: <descrição curta>`).
8. **Abra o Pull Request** – Siga o template de PR abaixo.

## Critérios de Aceite (regra de validação)
- [ ] Código lintado/compilado sem erros.
- [ ] **Todos os testes passam** (`pytest -q`).
- [ ] **Cobertura de testes ≥ 90 %** nas áreas alteradas.
- [ ] **Teste automático de fontes válidas** está presente e aprovado.
- [ ] Documentação atualizada.
- [ ] Review aprovado por ao menos **um** mantenedor.

---
*Esta issue segue a política de contribuição do projeto. Qualquer mudança deve respeitar as regras acima.*