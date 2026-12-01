# FactCG Next N7/N8 — status de implementação (2026-12-01)

**Estado:** implementação em Draft; não mesclada, não despachada e sem execução em dados DEV.

Este registro complementa o pré-registro aprovado sem alterar sua metodologia ou seu conteúdo normativo.

## Implementação

- PR de implementação: #666.
- Workflow manual: `.github/workflows/phase1b-dev-factcg-next.yml`.
- Execução condicionada a branch `main`, confirmação explícita no `workflow_dispatch` e Environment `international-benchmark-maintainer-approval`.
- Artefatos de entrada pertencem à execução DEV de origem `46191173647`, commit `53fbf4ed145a3eac04806331f4c0b98ff4de754d`.
- Downloads sequenciais usam `run_artifacts.py`, que verifica origem, expiração e digest dos arquivos.
- A inferência aceita somente os campos de entrada sem rótulo; o executor reconstrói a partição congelada e envia ao modelo somente DEV-A.
- Os dois pacotes NLI são cifrados antes de serem tratados como artefatos.
- A avaliação valida proveniência, cobertura integral de DEV-A e ausência de qualquer registro DEV-B; publica somente métricas agregadas.
- A chave de rótulos só é disponibilizada no passo de avaliação, depois do N0 e das duas inferências.
- Não existe job, leitura ou inferência para TEST.

## N0 — proveniência e limitação

O cartão do modelo `tasksource/ModernBERT-large-nli` declara DocNLI entre os conjuntos usados no fine-tuning. O workflow implementa o rastreio de sobreposição de 13-gramas previsto no pré-registro usando a partição `train` de `tasksource/doc-nli`, fixada na revisão pública `9b32389b6e21e232b8114f259f762f91fb486aff`.

A revisão é um snapshot público reprodutível do conjunto. O cartão do modelo não identifica o commit exato do DocNLI usado durante o treinamento. Portanto, o N0 mede sobreposição com esse snapshot e registra essa limitação; não certifica que o corpus de treinamento exato foi integralmente recuperado. Nenhum caso será excluído por sobreposição.

O relatório N0 contém somente contagens agregadas, proveniência e hashes dos arquivos públicos de treino. Não contém documentos, claims, IDs ou hashes de textos do benchmark.

## Sequência e gates

1. Validar o run de origem e baixar os artefatos cifrados.
2. Decifrar apenas manifesto e entrada de inferência.
3. Executar N0 em DEV-A, sem disponibilizar a chave de rótulos.
4. Executar smoke test sintético de cada modelo e inferir somente DEV-A.
5. Cifrar os escores NLI.
6. Disponibilizar as chaves na etapa protegida, juntar somente os registros DEV-A e avaliar N7/N8 contra C0.
7. Publicar apenas o relatório agregado.

A implementação não autoriza merge, dispatch, aprovação de Environment, confirmação em DEV-B, release ou tag. Esses gates permanecem sob controle do mantenedor.

## Retenção dos artefatos de origem

Na consulta de 2026-12-01, os artefatos de inferência e manifesto da run `46191173647` indicavam expiração em 2026-12-05 21:23 UTC; o cache de escores e o cache cifrado de rótulos indicavam retenção até 2026-12-29. A validade será novamente verificada no momento de qualquer execução. Artefato expirado implica bloqueio, não substituição silenciosa.
