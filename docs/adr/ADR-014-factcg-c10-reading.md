# ADR-014 — Leitura C10 do FactCG (janelas de 1.000 palavras): rejeitada

- **Status:** Rejected. Decisão do mantenedor em 2026-12-04: a C10 não é adotada e o C0
  (protocolo oficial do FactCG) continua como baseline oficial. A decisão ainda não está
  registrada em `docs/DECISIONS-APPROVED.md`.
- **Data:** 2026-12-04
- **Decisor:** Anderson Leon Ayora
- **Relaciona-se com:**
  - `docs/benchmarks/PREREG-FACTCG-V2-INFERENCE.md` (seleção no DEV-A);
  - `docs/benchmarks/PREREG-FACTCG-R3-H1-DEVB.md` (confirmação no DEV-B);
  - `docs/benchmarks/PREREG-FACTCG-C10-TEST.md` (avaliação única no TEST);
  - `docs/benchmarks/research3/FACTCG-RESEARCH-3.0.md`.
- **Não altera:**
  - os pesos do FactCG nem o protocolo `factcg-deberta-official`;
  - regras do Judge, Golden, RGC, limiares protegidos, pré-registros e resultados
    registrados;
  - o código e os workflows das execuções concluídas.

Legenda: **FATO** (medido ou verificado, com fonte), **INFERÊNCIA**, **HIPÓTESE**.

## Contexto

O FactCG-DeBERTa-v3-Large (435M parâmetros, MIT) é o verificador selecionado na Phase 1b.

**Como o FactCG lê um documento (C0):**
- o protocolo oficial corta o documento em janelas de até 550 palavras;
- a nota do caso é a maior nota entre as janelas;
- o modelo aceita até 2.048 tokens por entrada.

**Hipótese da C10:** janelas maiores evitam separar a afirmação das frases que a sustentam.
A C10 usa janelas de até 1.000 palavras, sem sobreposição, e também toma o máximo entre
janelas. Nada mais muda: os mesmos pesos, o mesmo modelo de instrução, o mesmo `max_length`
e o mesmo truncamento.

**Critério de adoção, fixado antes do TEST:** a C10 só seria adotada se a avaliação única no
TEST confirmasse o ganho sobre o C0 pela regra do pré-registro. O DEV-B, sozinho, não basta.

## Evidência

### 1. Seleção (DEV-A, exploratória)

- **FATO.** No FactCG v2 (avaliação na run 46453469680), a C10 teve a maior BA macro entre
  as candidatas: 76,47 contra 75,62 do C0. Nenhuma candidata passou o critério com correção
  de Bonferroni (15 comparações).
- **FATO.** No D1 (run 47222522959), nenhuma das outras regras de agregação de janelas
  superou a C10 no DEV-A.

### 2. Confirmação no DEV-B (H1)

Run 47255554852; relatório com SHA-256
`a3d4ebea7e6bb7830b952bc4fb67f2f84b2cd44e134d77eaf4f8c2ba33585834`; parâmetros congelados
com SHA-256 `53009195d29dc36c456ece6dc397021b8596306d0f6a17c87c14a759b2388df6`; 15.179
casos; limiares por dataset ajustados só no DEV-A.

| Medida | C0 | C10 |
|---|---|---|
| BA macro | 75,58 | **76,55** |
| Acurácia (média dos datasets) | 77,47 | 78,32 |
| AUROC (média dos datasets) | 0,826 | 0,836 |

- **FATO.** C10 − C0 = +0,97 (IC95 de +0,19 a +1,77; limite unilateral de 95% +0,31;
  p = 0,007). A regra pré-registrada declarou a C10 **confirmada**.
- **Mudança por dataset (pontos):** TofuEval-MediaS +3,8; Wice +3,1; TofuEval-MeetB +2,9;
  AggreFact-XSum +0,8; RAGTruth +0,5; ExpertQA +0,1; ClaimVerify −0,5; os demais 0,0.
- **FATO.** O C0 reproduziu os escores oficiais do FactCG no DEV (diferença máxima
  1,4 × 10⁻⁵).

### 3. Avaliação única no TEST oficial

Run 47268204947 (workflow `phase1b-test-factcg-c10.yml`, commit `521d2b15`).

**Rastreabilidade da execução:**
- relatório: SHA-256 `cf8f60be78d5ae66445129640f9d43052f85cec0a238893a90378ad7dae7e3b1`;
- artefato `phase1b-factcg-c10-test`: SHA-256
  `f476b8a5b6ef20cdf4a000b2b510ea85b0755f8924250d1c78c47b4f45afbaac`;
- arquivo do TEST: revisão `981dfd0bd8e58e7238a9ab92b2e6ea44bce918e4`, SHA-256
  `ba6976c3da990a9d7b11670efaf4e3c93c1bd0530061ec742afd6b2d5bce698c`;
- 29.320 linhas, das quais 29.118 entradas distintas foram pontuadas.

**Garantias do protocolo:**
- limiares, código e configuração congelados antes da execução;
- nenhum ajuste depois do resultado;
- nenhuma saída por caso publicada.

| Condição | C0 | C10 | C10 − C0 (IC95) | Limite unilateral 95% | p |
|---|---|---|---|---|---|
| A. Limiar por dataset ajustado no DEV-A (primária) | **76,82** | 76,55 | −0,26 (−0,97 a +0,43) | −0,85 | 0,77 |
| B. Limiar fixo 0,5 (descritiva) | **75,62** | 75,08 | −0,54 (−1,30 a +0,20) | −1,17 | 0,92 |

- **FATO.** A regra pré-registrada **não confirmou** a C10, por dois motivos:
  - o limite inferior do ganho ficou abaixo de zero;
  - o AggreFact-CNN perdeu 3,9 pontos, acima do limite de 3.
- **FATO.** Sem limiar, a C10 também não supera o C0: AUROC média de 0,832 contra 0,836.
- **Sensibilidade (DEC-034, opção A):** uma linha por identidade e exclusão de 9 identidades
  com rótulos divergentes, totalizando 29.109 linhas. O resultado não muda: −0,25 na
  condição A e −0,53 na condição B.

**BA por dataset no TEST, condição A:**

| Dataset | Casos | C0 | C10 | Mudança |
|---|---:|---:|---:|---:|
| AggreFact-CNN | 558 | 73,83 | 69,92 | −3,91 |
| AggreFact-XSum | 558 | 74,46 | 74,31 | −0,15 |
| ClaimVerify | 1.088 | 78,03 | 76,42 | −1,60 |
| ExpertQA | 3.702 | 59,45 | 59,26 | −0,19 |
| FactCheck-GPT | 1.566 | 74,54 | 74,54 | 0,00 |
| Lfqa | 1.911 | 86,56 | 86,56 | 0,00 |
| RAGTruth | 16.371 | 82,58 | 83,09 | +0,51 |
| Reveal | 1.710 | 89,63 | 89,63 | 0,00 |
| TofuEval-MediaS | 726 | 69,95 | 72,70 | +2,76 |
| TofuEval-MeetB | 772 | 74,31 | 73,35 | −0,95 |
| Wice | 358 | 81,63 | 82,27 | +0,63 |

**Leitura (INFERÊNCIA):**
- O ganho do DEV-B não se repetiu no TEST. Só os ganhos em TofuEval-MediaS, Wice e
  RAGTruth se repetiram, em parte.
- É o padrão esperado quando a melhor de várias candidatas é escolhida numa amostra: o
  ganho observado tende a superestimar o efeito real.
- O desenho em três etapas (DEV-A, DEV-B, TEST) foi o que evitou adotar uma mudança sem
  benefício.

### 4. Comparação com o ranking publicado

Fonte: `docs/benchmarks/snapshots/LLM-AGGREFACT-LEADERBOARD-2026-11-07.md`.

- **FATO.** No limiar fixo 0,5, o C0 medido aqui coincide com a linha publicada do
  FactCG-DeBERTa-L em todos os 11 datasets, com diferença absoluta de no máximo 0,08 ponto:
  BA macro 75,62 medido contra 75,6 publicado.
- **INFERÊNCIA.** A linha do FactCG no ranking foi obtida com limiar fixo 0,5, e não com
  limiares ajustados por dataset. Isso corrige a expectativa registrada na seção 8 do
  pré-registro do TEST, que associava o número publicado ao procedimento de limiar dinâmico
  do artigo (arXiv 2501.17144, seção 6.2). O pré-registro não é alterado.
- **Consequência para a comparação:**
  - a condição B é a diretamente comparável ao ranking para o FactCG;
  - a condição A (76,82) usa uma informação a mais: limiares por dataset ajustados no DEV-A.
    Não deve ser posta lado a lado com o ranking sem essa ressalva.
  - Para os outros modelos do ranking, o procedimento de limiar não foi verificado.
- **Nenhum resultado deste estudo é uma entrada nova no ranking:** o modelo é o FactCG
  publicado, de outros autores.

### 5. Custo medido

Máquina padrão do GitHub Actions, CPU, FP32.

| Leitura | Partição | Passagens por caso | Tempo de modelo por caso | Tokens por caso | RSS de pico da leitura |
|---|---|---|---|---|---|
| C0 | DEV completo (30.365) | 1,56 | 5,77 s | — | 2.923 MB |
| C10 | DEV completo (30.365) | 1,19 | 6,31 s (+9,4%) | — | 2.925 MB |
| C0 | TEST (29.118 entradas) | 1,53 | 5,44 s | 730 | 3.197 MB |
| C10 | TEST (29.118 entradas) | 1,17 | 5,95 s (+9,4%) | 710 | 3.197 MB |

- **FATO.** A C10 faz menos passagens, porém mais longas. O tempo sobe 9,4% nas duas
  partições e a memória não muda.
- **FATO.** As duas leituras chegam ao limite de 2.048 tokens em algum caso, isto é, há
  truncamento nas duas.
- **Escalabilidade:** o custo é linear no número de casos nas duas leituras.

## Decisão

1. **A C10 é rejeitada.** Ela não passa a ser leitura oficial, candidata oficial nem
   configuração de produto.
2. **O C0 continua como baseline oficial do FactCG:**
   - protocolo `factcg-deberta-official`;
   - janelas de 550 palavras e máximo entre janelas.
3. **Relato em comparações com o ranking:**
   - os resultados do FactCG são relatados nas duas condições, A e B;
   - a comparação direta com o ranking usa a condição B.
4. **Preservação, sem alteração:**
   - o código, os workflows, os pré-registros, os artefatos e os hashes das execuções da
     C10 (v2, D1, H1 e TEST);
   - o workflow do TEST continua no repositório como pipeline de avaliação única para
     modelos futuros;
   - ele não pode ser executado de novo para a C10: o próprio workflow recusa uma segunda
     execução.
5. **O TEST conta como lido uma vez para o FactCG.** Nenhuma outra variante de leitura do
   FactCG será avaliada no TEST com base neste resultado.

## Alternativas consideradas

| Alternativa | Resultado | Por que não |
|---|---|---|
| Adotar a C10 com base no DEV-B | Confirmada no DEV-B, não confirmada no TEST | O critério de adoção exigia o TEST, e o TEST não confirmou |
| Janelas menores (300 ou 150 palavras, com sobreposição) | Piores no DEV-A, custo 1,3× a 1,6× | Menos contexto por passagem |
| Agregação LSE, max − log n ou top-2 (D1) | Nenhuma superou a C10 no DEV-A | — |
| Combinação de modelos (N7) | −0,05 no DEV-A, custo cerca de 3× | Sem ganho |
| ModernBERT-NLI com contexto longo (N8) | −1,89 no DEV-A | Pior |
| Retreinar o modelo | Fora do escopo desta ADR | Etapa 1, estudo separado |

## Consequências

- **Positivas:**
  - evita adotar uma mudança sem benefício no TEST e com 9% mais custo;
  - o pipeline mostrou que reproduz o número publicado do FactCG dataset por dataset, o que
    dá base para avaliar modelos futuros.
- **Negativas:**
  - o TEST foi lido uma vez para o FactCG; uma nova leitura exige outro modelo e outro
    pré-registro.
- **Para a Etapa 1 (INFERÊNCIA):**
  - mudar a leitura sem treinar o modelo para ela não ajudou no TEST;
  - treinar com janelas longas (T1) perde prioridade em relação à reprodução do treino
    oficial (T0) e à destilação (T2).
- **Limiares por dataset:** dependem de saber o dataset de cada caso. No produto, essa
  informação em geral não existe, e a referência realista é a condição B.

## Rastreabilidade

| Etapa | Run | Hash do relatório |
|---|---|---|
| Inferência v2 | 46274781419 | — |
| Avaliação DEV-A (v2) | 46453469680 | `49d4d468…` |
| D1 | 47222522959 | `66c69b39…` |
| H1 | 47255554852 | `a3d4ebea…` |
| TEST | 47268204947 | `cf8f60be…` (artefato `f476b8a5…`) |

Código:
- `scripts/benchmarks/phase1b/factcg_v2.py` (`window_document`);
- `scripts/benchmarks/phase1b/factcg_c10_test.py`;
- `configs/benchmarks/factcg-c10-test-frozen.json`.
