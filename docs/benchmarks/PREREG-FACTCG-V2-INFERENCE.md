# Pré-registro — FactCG v2 de inferência (DEV-A)

Revisão por ferramenta automatizada, publicada pelo mantenedor.

**Estado:** PROPOSTA — aguarda aprovação do mantenedor. O workflow `phase1b-dev-factcg-v2.yml` recusa rodar enquanto esta linha não for substituída pela linha de aprovação definida em `scripts/benchmarks/phase1b/factcg_v2_eval.py`.

**Data:** 2026-11-29
**Natureza:** seleção exploratória no DEV-A. Confirmação, se houver candidata, só numa execução única no DEV-B, autorizada à parte. TEST não é lido.

## 1. Motivação

Relatório `error-analysis-v1` (execução `46221303217`, DEV-A, 15.186 casos), só agregados:

- **Falsos negativos:** 77% dos erros do FactCG (2.865 de 3.714), e 1.680 deles no RAGTruth, com documentos longos.
- **Falsos positivos altos:** MediaS (45%), CNN (37%) e ClaimVerify (31%).
- **Erros perto do limiar:** 35% dos erros estão a menos de 0,15 do limiar.
- **Erros compartilhados:** 42% dos erros do FactCG não são corrigidos por nenhum outro modelo.
- **Incerteza da medida:** IC95% da acurácia balanceada macro de 74,33% a 76,89%.

## 2. O que não muda

O modelo continua o mesmo: FactCG-DeBERTa-v3-Large, revisão `0430e350…`. Também ficam como estão:

- o `tokenizer.json` fixado;
- o template de instrução, o `max_length` de 2.048 e o truncamento;
- a segmentação (nltk 3.9.4 embutido);
- os rótulos, as coortes, a partição DEV-A/DEV-B e as dobras;
- a regra de limiar por coorte da Calibration V2.

Nada é treinado. Judge, Golden, RGC e thresholds de produção não são tocados.

## 3. Leituras (uma execução do modelo)

- `w550-o0`: blocos oficiais de 550 palavras, sem sobreposição (controle).
- `w300-o1`: 300 palavras, repetindo a última frase do bloco anterior.
- `w150-o1`: 150 palavras, com a mesma sobreposição.
- `w1000-o0`: 1.000 palavras, sem sobreposição. O `max_length` oficial de 2.048 tokens comporta esse tamanho; o recorte oficial usa cerca de um terço dele.
- **Busca por palavras:** as 8 frases do documento que mais compartilham palavras de 3 ou mais letras com a afirmação, na ordem original. Não usa modelo extra.
- **Afirmação limpa:** quando remover marcas de citação ("[1]", "[2, 3]", "[4-6]") muda a afirmação, ela é pontuada de novo nos blocos oficiais.
- **Top-2:** os dois melhores blocos de 150 palavras, lidos juntos.
- **Afirmação com várias frases** (cada uma com 3 ou mais palavras): cada frase também é pontuada em cada leitura.

## 4. Candidatas (fixadas antes de qualquer resultado)

| id | regra | custo relativo |
|---|---|---|
| C0 | blocos oficiais, máximo (controle) | 1,0 |
| C1 | 300 palavras com sobreposição, máximo | 1,3 |
| C2 | 150 palavras com sobreposição, máximo | 1,6 |
| C3 | blocos oficiais, média dos 2 melhores | 1,0 |
| C4 | os 2 melhores blocos de 150 palavras lidos juntos | 1,8 |
| C5 | média das probabilidades de C0, C1 e C2 | 3,9 |
| C6 | média dos logits de C0, C1 e C2 | 3,9 |
| C7 | afirmação com várias frases: mínimo, entre as frases, do máximo oficial | 1,2 |
| C8 | máximo entre C0 e C4 | 2,8 |
| C9 | média dos logits de C0, C1, C2 e C4 | 5,7 |
| C10 | blocos de 1.000 palavras, máximo | 1,0 |
| C11 | busca por palavras (8 frases) | 0,3 |
| C12 | máximo entre C0 e C11 | 1,3 |
| C13 | blocos oficiais, máximo, afirmação sem marcas de citação | 1,1 |
| C14 | combinação logística das leituras do FactCG (C0, C1, C2, C3, C4, C7, C10, C11 e C13, em logits), com L2 = 1 e cross-fitting aninhado: cada dobra é pontuada por um modelo e por limiares que nunca a viram | 6,6 |

| C15 | **consenso contra falsos positivos:** menor valor entre C0 (máximo nos blocos de 550 palavras) e C10 (máximo nos blocos de 1.000 palavras). A afirmação só é aceita se as duas leituras a apoiarem. Não entra como variável do C14 | 2,0 |

**Limiar de todas as candidatas, inclusive C15 (fixado antes da avaliação):**
- é o da Camada 1 da Calibration V2;
- para cada dobra de DEV-A, o limiar de cada coorte é escolhido nas outras 4 dobras, maximizando a acurácia balanceada (empate vai para o limiar menor);
- esse limiar é aplicado à dobra que ficou de fora;
- as 5 dobras são as mesmas para todas as candidatas.

Não há escolha de candidata, leitura ou limiar específica por dataset além desse limiar por coorte já usado no controle.

**Análise T (só reportada, nunca usada para indicar candidata):** limiar por coorte puxado para o limiar geral, com peso n_c/(n_c+500) no limiar da coorte. É aplicada ao C0 e à candidata de maior acurácia balanceada.

## 5. Métrica e regra de decisão

- **Métrica:** acurácia balanceada macro no DEV-A, com limiares por coorte e cross-fitting em 5 dobras, idênticos à Camada 1 da Calibration V2.
- **Também reportados, para cada candidata:** AUROC (sem limiar), taxas gerais de falso positivo e de falso negativo, acurácia balanceada por coorte e **falsos positivos e falsos negativos por dataset** (contagens e taxas; contagens menores que 5 ficam ocultas).
- **Comparação:** bootstrap pareado contra C0, estratificado por coorte, com 10.000 réplicas e semente 20261129.
- **Correção de multiplicidade (Bonferroni):** são 15 comparações com o controle (C1 a C15). Para manter o erro de família em 5%, o intervalo usado na decisão tem nível 1 − 0,05/15 ≈ 99,67%, com percentis de 0,167% e 99,833%. O IC95% sem correção também é reportado, só como informação.
- **Uma candidata qualifica se cumprir as três condições:**
  - ganho de pelo menos +0,5 ponto;
  - limite inferior do **intervalo com correção de Bonferroni** acima de zero;
  - nenhuma coorte cai mais de 3 pontos.
- **Escolha entre as que qualificam:** a de maior acurácia balanceada. Diferença menor que 0,2 ponto conta como empate, decidido pelo menor custo e depois pelo id.
- **Resultado:** a escolhida é só **indicada** para uma confirmação única no DEV-B. Se nenhuma qualificar, o resultado é registrado como negativo e o FactCG oficial continua.

## 6. Execução

124 jobs: 31 shards × 4 partes, cada parte com até 4 horas, no máximo 20 em paralelo.

## 7. Checagens obrigatórias

- O C0 precisa reproduzir as pontuações oficiais da execução completa `46191173647`, com diferença máxima de 1e-4. Se não reproduzir, a execução para.
- Na CI, em texto sintético, o C0 precisa reproduzir o executor oficial com diferença máxima de 1e-5 (`factcg_v2_smoke.py`).
- Saída só com agregados; o gold fica nos jobs `plan` e `evaluate`.

## 8. Limitações conhecidas

- Dezesseis candidatas no mesmo DEV-A aumentam a chance de um ganho por acaso. A correção de Bonferroni controla isso no DEV-A, de forma conservadora, e a confirmação única no DEV-B continua obrigatória.
- Os 42% de erros compartilhados provavelmente não melhoram por inferência.
- A melhoria esperada [HIPÓTESE] é de +0,5 a +2 pontos.
