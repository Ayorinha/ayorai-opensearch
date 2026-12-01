# FactCG — handoff operacional para Claude (D1, N7 e N8)

**Finalidade:** preparar a execução futura dos estudos autorizados pelo mantenedor. Este documento não autoriza dispatch, aprovação de Environment, leitura de rótulos, execução de benchmark ou publicação. Claude deve aguardar uma ordem explícita do mantenedor para iniciar cada execução.

## Estado de preparação

- PR #667: correção do gate de aprovação explícita do pré-registro FactCG v2.
- PR #665: workflow Research 3.0 / D1, exclusivamente DEV-A, sem inferência ou treino. O workflow H1 foi removido desta preparação; H1 continua adiado e DEV-B preservado.
- PR #666: workflow FactCG Next N7/N8, DEV-A apenas, com N0 obrigatório antes de disponibilizar a chave de rótulos.
- As três PRs precisam estar revisadas, com CI integral verde e mescladas em `main` antes de qualquer dispatch. Nenhuma PR deve ser mesclada por Claude.
- Ordem operacional: #667 antes de #665; #666 pode ser integrada separadamente, mas só executar N7/N8 depois de seus próprios gates.
- A PR #664 original não deve ser fechada automaticamente. Não usar branches de PR como alvo de execução protegida.

## Regras invioláveis

1. Executar somente D1 no DEV-A e, em etapa separada, N7/N8 no DEV-A.
2. H1 está adiado. O workflow H1 não faz parte desta entrega. Não acessar, pontuar, descriptografar ou usar DEV-B para seleção.
3. Não acessar TEST sob nenhuma circunstância.
4. Não ajustar pesos, limiares, janelas, modelos, candidatos, sementes, réplicas ou regras após observar resultados.
5. Não alterar Judge, Golden, FactCG oficial, pré-registros congelados, manifestos, artefatos ou thresholds protegidos.
6. Não repetir, regenerar ou substituir dados/artifacts expirados sem nova decisão explícita do mantenedor.
7. Não publicar dados por instância, textos, claims, IDs, scores individuais, rótulos ou chaves. Somente relatórios agregados permitidos.
8. Não criar release, tag, DOI, paper, anúncio ou conclusão científica. DEV-A é seleção exploratória; não é confirmação.
9. Se qualquer precondição falhar, parar e reportar o bloqueio; nunca contornar gate, Environment, CI ou proteção.

## Preflight obrigatório antes de qualquer dispatch

Claude deve:

- Confirmar que #667, #665 e #666 estão merged em `main`, com SHAs registrados, sem conflitos ou alterações posteriores não revisadas.
- Confirmar CI obrigatória integral verde em cada SHA final, incluindo Python 3.11/3.12/3.13, golden, judge, security, workflow lint, namespace compatibility, build e phase1b inference lock.
- Confirmar que os workflows existem em `main`:
  - `.github/workflows/phase1b-dev-factcg-r3-d1.yml`
  - `.github/workflows/phase1b-dev-factcg-next.yml`
- Confirmar a existência do Environment `international-benchmark-maintainer-approval`, seus required reviewers e secrets já configurados. Nunca ler, imprimir ou pedir valores dos secrets. O job precisa de aprovação humana no Environment.
- Confirmar a validade e existência de todos os artefatos necessários por run ID, nome, digest e `expired=false`. Não confiar em datas antigas deste documento; consultar o GitHub no momento da execução.
- Confirmar que os arquivos de protocolo e as linhas de estado dos pré-registros estão aprovados. Não editar os pré-registros para fazer um gate passar.
- Confirmar que nenhum outro run concorrente do mesmo estudo está em andamento.

## Validade dos artefatos (conferida em 2026-12-01)

- Run DEV base `46191173647`: manifesto cifrado expira em **2026-12-05 18:23:13 BRT**; entrada de inferência cifrada expira em **2026-12-05 18:23:15 BRT**. Cache de scores expira em 2026-12-29 e cache de rótulos em 2026-12-28.
- Run v2 `46274781419`: 248 artefatos de shards cifrados, todos disponíveis na consulta; o primeiro expira em **2026-12-06 11:51:41 BRT**. O conjunto completo tinha 251 artefatos na consulta.
- Essas datas são observações, não garantias. Claude deve consultar os artefatos novamente imediatamente antes de cada execução. Se manifesto, entrada ou qualquer shard necessário estiver expirado/ausente, parar e pedir nova decisão; não recriar dados, não repetir o run original e não substituir artefatos automaticamente.

## Estudo D1 — primeira prioridade

Origem registrada:

- Run v2: `46274781419`, commit de origem `ddfe6570b687b5bb74697034ee060a93d7f044a5`.
- Plano concluído e 248/248 shards concluídos com sucesso. O run geral teve falha no job final de avaliação por HTTP 403 / limite secundário da API GitHub; isso não invalida os 248 shards. O workflow D1 deve baixar os shards sequencialmente com retry e verificação de digest.
- Baseline oficial DEV: run `46191173647`, commit `53fbf4ed145a3eac04806331f4c0b98ff4de754d`.
- A workflow D1 verifica novamente run, jobs, artefatos e identidade do código; não presumir que os artefatos ainda existem.

Workflow: `.github/workflows/phase1b-dev-factcg-r3-d1.yml`

Inputs, somente depois de ordem explícita para executar D1:

- `confirmation=factcg-r3-d1-dev-a`
- `v2_run_id=46274781419`
- `baseline_run_id=46191173647`

O workflow exige ref `main` e Environment approval. Se o run v2 não estiver mais em `main`, os artefatos expiraram ou o gate AST de compatibilidade falhar, parar e reportar; não alterar o avaliador para forçar execução.

## Estudos FactCG Next N7/N8 — segunda etapa

Origem:

- DEV completo: run `46191173647`, SHA `53fbf4ed145a3eac04806331f4c0b98ff4de754d`.
- NLI models e revisions são definidos no registry `factcg_next_scorers.NLI_MODELS`; não trocar revisions.
- N0 usa o snapshot público DocNLI train em revision `9b32389b6e21e232b8114f259f762f91fb486aff`. A verificação é uma tela de sobreposição, não prova que o checkpoint usou exatamente aquele snapshot. Relatar a limitação sem excluir casos.
- O pré-registro N7/N8 aprovado em 2026-12-01 fixa as hipóteses, as duas comparações, 10.000 réplicas, seed 20261204, correção de Holm e critérios de qualificação. Não recalibrar ou alterar o método.

Workflow: `.github/workflows/phase1b-dev-factcg-next.yml`

Input, somente depois de ordem explícita para executar N7/N8:

- `confirmation=factcg-next-n7-n8-dev-a`

O workflow exige ref `main` e Environment approval. O N0 precisa concluir antes do primeiro passo que recebe `PHASE1B_GOLD_LABEL_ENCRYPTION_KEY`. Se N0 falhar, parar: não decifrar rótulos, não rodar NLI e não contornar o bloqueio.

## Ordem sugerida de comandos (apenas após ordem explícita do mantenedor)

D1:

```bash
gh workflow run phase1b-dev-factcg-r3-d1.yml \
  --ref main \
  -f confirmation=factcg-r3-d1-dev-a \
  -f v2_run_id=46274781419 \
  -f baseline_run_id=46191173647
```

N7/N8, em execução separada e após revisar D1:

```bash
gh workflow run phase1b-dev-factcg-next.yml \
  --ref main \
  -f confirmation=factcg-next-n7-n8-dev-a
```

Esses comandos são instruções para a futura execução, não foram executados ao preparar este handoff. O dispatch e a aprovação no Environment são ações distintas; Claude deve aguardar autorização explícita para cada execução e nunca aprovar o Environment em nome do mantenedor.

## Entregáveis que Claude deve devolver

Para cada run: run ID, SHA de main, workflow SHA, status/conclusion, aprovação do Environment, source run IDs, artifact names/digests/expiração, checks de integridade, logs de falhas sem dados sensíveis e SHA-256 do relatório agregado. Separar claramente:

- execução técnica concluída;
- integridade e proveniência aprovadas;
- resultado exploratório DEV-A;
- qualquer conclusão científica (não permitida por estes estudos).

Não afirmar que N7/N8 melhorou o modelo oficial. Um resultado qualificado apenas indica uma candidata para confirmação futura em dados intocados, mediante decisão separada do mantenedor.
