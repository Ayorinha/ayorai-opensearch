# Pré-registro — avaliação congelada da C10 no TEST oficial do LLM-AggreFact

**Estado:** PROPOSTA, aguardando aprovação do mantenedor.

Autorização de origem: mensagem do mantenedor de 2026-12-04 ("Validação no TEST oficial —
autorizada"), condicionada a seguir o protocolo, congelar código, parâmetros, limiares e
configuração antes da execução e não fazer ajustes orientados pelo resultado.

Não altera o FactCG oficial, Judge, Golden, RGC, os pré-registros anteriores nem resultados
registrados. Não troca o modelo oficial: a adoção da C10 é objeto de ADR própria.

## 1. Origem e natureza

- A C10 (janelas de 1.000 palavras, máximo entre janelas) foi selecionada no DEV-A
  (exploratório, FactCG v2) e confirmada uma única vez no DEV-B (H1, run `47255554852`,
  relatório com SHA-256 `a3d4ebea7e6bb7830b952bc4fb67f2f84b2cd44e134d77eaf4f8c2ba33585834`),
  pela regra pré-registrada. Os números do H1 estão no relatório entregue ao mantenedor e
  não são publicados por este documento.
- Esta é a **primeira e única** leitura do TEST por qualquer variante FactCG neste
  repositório. A única leitura anterior do TEST foi o baseline de regras de 2026-11-06
  (run `42276765499`), que não envolve o FactCG.
- O TEST é usado só para medir. Nenhum parâmetro é ajustado, escolhido ou alterado com ele.

## 2. Perguntas

1. **Desfecho primário (medição):** qual a BA macro da C10 no TEST, com os limiares
   congelados?
2. **Comparação única:** no TEST, a C10 tem BA macro maior que o C0 (FactCG oficial, janelas
   de 550 palavras) nas mesmas condições?

## 3. Dados

- Arquivo: `lytang/LLM-AggreFact`, revisão `981dfd0bd8e58e7238a9ab92b2e6ea44bce918e4`,
  `data/test-00000-of-00001.parquet`, SHA-256
  `ba6976c3da990a9d7b11670efaf4e3c93c1bd0530061ec742afd6b2d5bce698c`
  (`configs/benchmarks/llm-aggrefact-pin.json`). Termos de acesso: somente avaliação de
  benchmark.
- Contagens medidas antes (run `42276765499`): 29.320 linhas, 16.371 em RAGTruth. O job
  recusa rodar se forem diferentes.
- **Todas as linhas contam, como no ranking publicado.** Linhas com o mesmo documento,
  afirmação e dataset são pontuadas uma vez (o modelo é determinístico) e cada linha mantém
  seu próprio rótulo. Como análise de sensibilidade, que não decide nada, relata-se também a
  regra da DEC-034 (opção A) aplicada ao TEST: uma linha por identidade, identidades com
  rótulos divergentes excluídas.
- Nenhum dado sintético entra no benchmark.

## 4. Parâmetros congelados

Arquivo `configs/benchmarks/factcg-c10-test-frozen.json`, copiado do relatório do H1:

- **Modelo:** FactCG-DeBERTa-v3-Large, revisão `0430e3509dbd28d2dff7a117c0eae25359ff3e80`,
  FP32, CPU, protocolo de entrada oficial (`factcg_v2.FactCGScorer`).
- **Leituras:**
  - C0: janelas oficiais de 550 palavras, máximo;
  - C10: janelas de 1.000 palavras sem sobreposição, máximo.
  - Ambas usam `factcg_v2.window_document`, cuja sobreposição 0 reproduz o fatiador oficial
    (verificado contra os escores oficiais no DEV).
- **Limiares por dataset:** ajustados só no DEV-A pela regra da Camada 1 do Calibration V2,
  com SHA-256 dos parâmetros `53009195d29dc36c456ece6dc397021b8596306d0f6a17c87c14a759b2388df6`.
  - O workflow baixa o relatório do H1 e recusa rodar se os limiares do arquivo forem
    diferentes, se os hashes não conferirem ou se o H1 não tiver confirmado a C10.
- **Decisão:** escore > limiar significa SUPPORTED.

## 5. Condições de avaliação

| Condição | Uso | Limiares |
|---|---|---|
| A. Limiar por dataset (DEV-A) | **Primária** | Os congelados da seção 4 |
| B. Limiar fixo 0,5 | Descritiva | 0,5 em todos os datasets; nenhum ajuste |

A condição A supõe que o dataset de cada caso é conhecido, o que vale no benchmark. A
condição B não usa nenhum rótulo. As duas são sempre relatadas juntas.

## 6. Métrica e regra de decisão (fixadas antes de ler o TEST)

- **Métrica:** BA macro, a média simples da BA dos 11 datasets, a mesma do ranking
  publicado.
- **Desfecho primário:** BA macro da C10 na condição A, com IC95 por bootstrap.
- **Comparação C10 − C0 (uma só, sem correção de multiplicidade):**
  - método: bootstrap pareado, estratificado por dataset, com 10.000 réplicas e semente
    20261205;
  - **confirmada** se, e somente se, o limite inferior unilateral de 95% do ganho for maior
    que zero **e** nenhum dataset perder mais de 3 pontos.

## 7. Relatado, sem uso na decisão

- **Por dataset:** BA, acurácia, precisão, recall e F1 das duas classes, AUROC, e contagens
  de falsos positivos e falsos negativos (contagens abaixo de 5 suprimidas).
- **Condição B completa.**
- **Sensibilidade da DEC-034.**
- **Custo medido no TEST:** tempo de modelo por caso, passagens do modelo por caso, tokens e
  memória residente de pico de C0 e C10 (máquina padrão do GitHub Actions, CPU).
  - Esses números alimentam a ADR da C10.

## 8. Comparação com o ranking mundial

A comparação com a tabela de `docs/benchmarks/snapshots/LLM-AGGREFACT-LEADERBOARD-2026-11-07.md`
será feita no relatório, com as condições explícitas:

- **O que é igual:** a mesma divisão TEST, a mesma métrica (BA macro dos 11 datasets) e
  todas as linhas.
- **O que pode diferir:** o procedimento de limiar de cada modelo publicado.
  - O artigo do FactCG (arXiv 2501.17144, seção 6.2, "Dynamic Threshold") ajusta o limiar
    de cada dataset do LLM-AggreFact com duas casas decimais, otimizando o desempenho no
    conjunto de validação. A condição A segue o mesmo procedimento, mas ajustada só na
    metade DEV-A da validação.
  - O valor publicado do FactCG-DeBERTa-L (75,6) é uma referência externa. O C0 deste
    estudo é uma medição própria do mesmo modelo e não precisa coincidir com ela.
  - Para outros modelos do ranking, o procedimento de limiar não foi verificado e será
    declarado como "não verificado".
- **Linguagem do relatório:** não dirá "primeiro lugar", "certificado" ou "validado pelo
  ranking". Dirá apenas a posição numérica da BA medida, sob as condições declaradas.

## 9. Execução e restrições

- **Workflow:** `.github/workflows/phase1b-test-factcg-c10.yml`, somente por dispatch manual
  em `main`, atrás do Environment `international-benchmark-maintainer-approval`.
- **Jobs:**
  - plan: verifica o pino e os limiares, separa as entradas dos rótulos e cifra ambos;
  - shards: 8 partes por shard, cada uma pontua C0 e C10 e cifra a saída;
  - evaluate: decifra no job protegido e publica só os agregados.
- **O workflow recusa rodar:**
  - sem a linha de aprovação deste documento;
  - se já tiver concluído com sucesso uma vez;
  - se o arquivo TEST não conferir com o pino;
  - se os limiares diferirem do relatório do H1.
- **Repetição permitida:** só após falha técnica, antes de qualquer métrica, com o mesmo
  código. Uma falha depois do cálculo das métricas não autoriza repetir.
- **Saída:** somente o agregado `phase1b-factcg-c10-test`, com retenção de 90 dias. Os
  intermediários são cifrados e retidos por 7 dias. Nenhum texto, rótulo ou escore por caso
  é publicado.
- **Publicação:** nenhum resultado é publicado sem autorização do mantenedor.

## 10. O que este estudo não autoriza

- Não troca o modelo oficial (ver ADR da C10).
- Não autoriza outra leitura do TEST, com esta ou outra variante, nem ajuste depois do
  resultado.
- Não autoriza afirmar posição oficial no ranking. A submissão ao ranking é decisão separada
  do mantenedor.

## 11. Aprovação

O mantenedor aprova trocando a linha de estado por
`**Estado:** APROVADO pelo mantenedor em AAAA-MM-DD.`, em commit próprio, antes de qualquer
execução.
