# Critérios de conclusão do projeto

**Estado:** PROPOSTO em 2026-12-22, por recomendação do mantenedor. Este documento só vale depois de aprovado pelo mantenedor, com a linha de estado trocada para "APROVADO pelo mantenedor em AAAA-MM-DD" num commit próprio. Mudanças posteriores entram por emenda datada.

## Princípio

O AYORAI ATTRACTOR não é declarado pronto porque alguém decidiu que está pronto. Um marco só é concluído quando atende a todos os critérios abaixo e a evidência exigida está registrada no repositório.

1. **Concluir não é ter bom resultado.** Um marco científico é concluído quando o protocolo pré-registrado foi executado e o resultado foi publicado, seja ele favorável ou não. Nenhum critério deste documento fixa um valor mínimo de acurácia: esses valores pertencem aos pré-registros e às decisões aprovadas.
2. **Evidência verificável.** Cada critério aponta para um commit, uma execução de CI, um run de workflow, um relatório ou uma decisão registrada. Um critério sem evidência conta como não atendido.
3. **Quem declara.** Só o mantenedor declara um marco concluído (AGENTS.md §1). A declaração entra em `docs/STATUS.md`, com data, commit e as evidências de cada critério. Ferramentas automatizadas podem reunir a evidência, mas não declaram conclusão.
4. **Regressão reabre.** Se uma evidência deixar de valer, o marco volta a "em aberto" no `STATUS.md`. São exemplos um check que passa a falhar no mesmo commit, um resultado retratado ou uma decisão substituída.
5. **Fato e hipótese.** O registro distingue o que foi medido do que é inferência ou hipótese.

## Marcos

| Marco | O que significa | Depende de |
|---|---|---|
| M1 | Release de software publicada | — |
| M2 | Serviço em produção num servidor real | M1 |
| M3 | Detector padrão decidido com evidência | Estudo de decomposição |
| M4 | Benchmark RGC PT-BR (Golden v1) executado | Gates humanos do RGC |
| M5 | Reprodução e avaliação independentes | M1, e M4 para a parte científica |

### M1 — Release de software publicada

| # | Critério | Evidência obrigatória | Responsável |
|---|---|---|---|
| 1.1 | CI verde no commit da versão, com todos os checks obrigatórios | Link da execução de CI do SHA da tag | Mantenedor |
| 1.2 | `scripts/reproduce.py` passa no commit da versão, com o Golden igual às referências aprovadas | Saída registrada nas notas | Mantenedor ou ferramenta |
| 1.3 | Versão coerente em `pyproject.toml`, `__init__.py`, `CITATION.cff`, `CHANGELOG.md` e `docs/release/v<versão>.md` | PR de versão integrada | Mantenedor |
| 1.4 | Mudanças incompatíveis listadas, com guia de atualização | Seção das notas | Mantenedor |
| 1.5 | Distribuições reconstruídas fora do CI com SHA-256 idênticos, e atestações verificadas | Registro em `RELEASE-PREP-NEXT.md` §5 ou nas notas | Mantenedor |
| 1.6 | Tag assinada, GitHub Release com `SHA256SUMS.txt` e DOI de versão | Links | Mantenedor |
| 1.7 | Seção "O que esta release não afirma" presente e verdadeira | Notas | Mantenedor |

### M2 — Serviço em produção num servidor real

| # | Critério | Evidência obrigatória | Responsável |
|---|---|---|---|
| 2.1 | Roda uma release com tag (M1), não um commit avulso | Versão em `attractor_build_info` | Mantenedor |
| 2.2 | HTTPS com certificado público válido; HTTP redireciona; a porta da API não fica exposta | Verificações de `deploy/README.md` §3, feitas de outra máquina | Mantenedor |
| 2.3 | Segredos num gerenciador; nenhum segredo em repositório, imagem ou log | Declaração do mantenedor, mais a varredura de segredos do CI | Mantenedor |
| 2.4 | Backup diário fora do servidor, e uma restauração real testada com `verify_all()` íntegro | Data e resultado da restauração | Mantenedor |
| 2.5 | Coleta de métricas e alertas ligados, e o caminho de alerta testado (API parada → alerta recebido) | `deploy/observability/README.md` §5, com data | Mantenedor |
| 2.6 | 30 dias seguidos de operação, com os SLOs de `docs/observability/SLO-AND-ALERTS.md` medidos e publicados como medidos, atendidos ou não | Relatório com as consultas e os valores | Mantenedor |
| 2.7 | Teste de carga prolongado no servidor real | Relatório como `docs/benchmarks/CAPACITY-*.md` | Mantenedor ou ferramenta |
| 2.8 | Runbook de incidente exercitado uma vez (restauração ou reversão) | Registro datado | Mantenedor |

### M3 — Detector padrão decidido com evidência

| # | Critério | Evidência obrigatória | Responsável |
|---|---|---|---|
| 3.1 | Decomposição pré-registrada executada como aprovada, com o controle de implementação aprovado | Run do workflow e relatório de resultado | Mantenedor aprova; ferramenta executa e relata |
| 3.2 | Resultado publicado como descritivo, sem tuning em TEST | Relatório em `docs/benchmarks/` | Ferramenta redige; mantenedor aprova |
| 3.3 | Decisão sobre o padrão (`rules` ou `factcg`) registrada, com alternativas e justificativa | ADR ou DEC aprovada | Mantenedor |
| 3.4 | Se o padrão mudar: `/ready` reflete a carga do modelo (emenda à ADR-015) e a imagem padrão muda de acordo | ADR emendada, PR integrada e CI | Mantenedor |

### M4 — Benchmark RGC PT-BR (Golden v1) executado

| # | Critério | Evidência obrigatória | Responsável |
|---|---|---|---|
| 4.1 | Piloto 02 concluído por pessoas, sem IA e sem executar o sistema | Relatório do piloto | Pessoas designadas pelo mantenedor |
| 4.2 | Segunda anotação independente, com concordância calculada pela ferramenta do projeto | Relatório de concordância | Anotador independente |
| 4.3 | Revisão humana independente F-01 | Parecer registrado | Revisor independente |
| 4.4 | Protocolo e pré-registro congelados por decisão do mantenedor | Emenda datada e DEC aprovada | Mantenedor |
| 4.5 | Conjunto oculto isolado e íntegro (hashes registrados antes da execução) | Manifesto e hashes | Mantenedor |
| 4.6 | Execução única autorizada, com o runner fixado | Run e relatório completos | Mantenedor autoriza |
| 4.7 | Resultado publicado como saiu, com intervalos e limitações | Relatório de resultado | Mantenedor |

Agentes automatizados não criam, veem, rotulam nem executam casos deste marco (AGENTS.md §5).

### M5 — Reprodução e avaliação independentes

| # | Critério | Evidência obrigatória | Responsável |
|---|---|---|---|
| 5.1 | Alguém de fora do projeto instala a release a partir da documentação e reproduz `scripts/reproduce.py` | Relatório assinado pela pessoa | Revisor externo |
| 5.2 | Revisão técnica externa do código e da metodologia | Parecer publicado | Revisor externo |
| 5.3 | Achados do revisor tratados ou registrados como limitação | Issues ou PRs vinculadas | Mantenedor |

## O que estes critérios não afirmam

- Que o produto tem uma acurácia determinada, ou que é melhor que outro sistema.
- Certificação, conformidade legal, parceria ou endosso de qualquer instituição.
- Soberania tecnológica comprovada: isso depende da auditoria descrita em AGENTS.md §6.2.

## Estado dos marcos (2026-12-22, `main` @ `3c656f8`)

| Marco | Estado | O que falta |
|---|---|---|
| M1 | Em aberto | 1.3 a 1.6 (PR de versão, reprodução no commit da versão, tag, DOI). Notas em rascunho na PR #720 |
| M2 | Em aberto | Todos os critérios. A configuração existe (`deploy/`), testada só localmente |
| M3 | Em aberto | 3.1: a run `51005382209` aguarda aprovação; o cache do C0 expira em 2026-12-29 |
| M4 | Em aberto | 4.1 a 4.7: gates humanos |
| M5 | Em aberto | Todos os critérios |
