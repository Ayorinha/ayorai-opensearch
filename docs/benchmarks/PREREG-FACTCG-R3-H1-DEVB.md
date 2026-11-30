# Pré-registro — FactCG Research 3.0, estudo H1: C10 contra C0 no DEV-B

**Estado:** PROPOSTA — aguarda decisão do mantenedor. Nada deste estudo foi executado.

Linha experimental FactCG Research 3.0 (`docs/benchmarks/research3/FACTCG-RESEARCH-3.0.md`).
Não altera o FactCG oficial, seus limiares, o pré-registro do FactCG v2
(`PREREG-FACTCG-V2-INFERENCE.md`), Judge, Golden, RGC, TEST nem resultados anteriores.

## 1. Origem da hipótese (declarada)

A seleção DEV-A do FactCG v2 (avaliação na run 46453469680, inferência na run
46274781419, relatório com SHA-256
`49d4d4689f3312dc3606e13cc4eccf93ecfbde16ef06c0f9fd10eb365a501352`) não indicou
nenhuma candidata pela regra pré-registrada, e a etapa confirmatória do v2 não ocorreu.
O DEV-B não foi lido por nenhuma análise.

A hipótese H1 foi **gerada depois** de observar o resultado exploratório do DEV-A, no qual
a C10 (janelas de 1.000 palavras, máximo entre janelas) teve o maior ganho observado sem
queda relevante por dataset. Por isso:

- H1 é um estudo novo, separado do v2, e não uma reinterpretação dele;
- a estimativa do DEV-A sofre viés de seleção (*winner's curse*); só a estimativa do
  DEV-B é usada para decidir;
- o relatório final deve dizer que a hipótese veio de análise exploratória.

## 2. Hipótese

H1: no DEV-B, a C10 tem balanced accuracy macro (média sobre os 11 datasets) maior que a
do C0 (FactCG oficial, janelas de 550 palavras, máximo).

## 3. Dados e partições

- Escores: os escores por janela já gravados e cifrados pela run de inferência 46274781419
  (mesmos pesos, mesmo protocolo de entrada). Não há nova inferência.
- Rótulos: cache cifrado de rótulos da mesma run.
- Partição: a divisão DEV-A/DEV-B fixa do Calibration V2 (`split_dev_a_b`); o hash da
  divisão deve ser igual ao do relatório DEV-A.
- TEST não é lido. Nenhum dado sintético é usado.

## 4. Parâmetros, todos ajustados só no DEV-A

- Limiares por dataset do C0 e da C10: regra da Camada 1 do Calibration V2 sobre todo o
  DEV-A (os parâmetros que o v2 teria congelado).
- Calibrador IVAP (apenas para a ECE): ajustado no DEV-A, aplicado ao DEV-B.
- Verificação de integridade antes de ler o DEV-B: a BA macro do DEV-A com validação
  cruzada do C0 e da C10 é recalculada e deve ser igual (tolerância 1e-12) à do relatório
  DEV-A registrado.

## 5. Regra de decisão (fixada antes de ler o DEV-B)

Bootstrap pareado, estratificado por dataset, com 10.000 réplicas e semente 20261201.

**Confirmada** se, e somente se:

1. o limite inferior unilateral de 95% do ganho de BA macro (C10 − C0) for maior que zero; e
2. nenhum dataset perder mais de 3 pontos de BA (C10 − C0).

Há uma única comparação, sem correção de multiplicidade. O estudo roda uma única vez.

## 6. Resultados relatados, sem uso na decisão

- Relevância prática: ganho observado de pelo menos 0,5 ponto (o mesmo ganho mínimo do v2).
  "Confirmada" e "relevante na prática" são relatados separadamente.
- Acurácia, precisão, recall e F1 das duas classes, macro F1, AUROC e ECE/Brier/log-loss
  das probabilidades IVAP, todos no DEV-B.
- BA por dataset com IC95 e diferenças por dataset.
- Heterogeneidade entre datasets: Q de Cochran e I² de Higgins-Thompson, com pesos de
  variância inversa obtidos do bootstrap.
- Erro padrão do bootstrap e poder aproximado para um ganho de 0,5 ponto.

## 7. Poder e interpretação

O erro padrão do ganho no DEV-B deve ser parecido com o do DEV-A (tamanho semelhante,
mesmas proporções por dataset). A análise de poder feita com o bootstrap do DEV-A está
no relatório de revisão entregue ao mantenedor, e não neste documento público. Um
resultado não confirmado **não** prova que a C10 é equivalente ao C0: indica apenas que o
DEV-B não sustenta o ganho com o nível exigido. Um resultado confirmado com ganho pequeno
deve ser lido junto com a relevância prática (seção 6) e com o risco de erro de magnitude
(*Type M*).

## 8. Execução e restrições

- Workflow: `.github/workflows/phase1b-dev-factcg-r3-h1.yml`, somente por dispatch manual
  em `main`, atrás do Environment `international-benchmark-maintainer-approval`.
- O workflow recusa rodar:
  - sem a linha de aprovação do mantenedor neste documento;
  - se qualquer confirmação DEV-B do v2 tiver sido disparada;
  - se o código de inferência ou de avaliação tiver mudado desde as runs;
  - se o H1 já tiver sido concluído com sucesso.
- Prazo técnico: os escores cifrados por parte expiram em 2026-12-06 14:51 UTC (retenção
  de 7 dias). Depois disso, o H1 exigiria refazer a inferência.
- Saída somente agregada (`phase1b-factcg-r3-h1`, retenção de 90 dias). Nenhum resultado é
  publicado sem autorização do mantenedor.

## 9. O que este estudo não autoriza

- Não troca o modelo oficial. Uma C10 confirmada vira candidata a uma decisão separada
  do mantenedor (ADR), com análise de custo e com validação no TEST apenas pelo protocolo
  que já o governa.
- Não permite testar outra candidata no mesmo DEV-B: depois do H1, o DEV-B passa a ter
  sido usado.
- Não muda métricas, limiares nem critérios depois de observar o DEV-B.

## 10. Aprovação

A aprovação é feita pelo mantenedor, trocando a linha de estado por
`**Estado:** APROVADO pelo mantenedor em AAAA-MM-DD.` em um commit próprio, antes de
qualquer execução.
