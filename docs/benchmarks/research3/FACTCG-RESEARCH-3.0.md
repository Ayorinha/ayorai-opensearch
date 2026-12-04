# FactCG Research 3.0 — linha experimental pós-DEV-A

**Natureza:** documento de pesquisa e plano. Não muda o FactCG oficial, seus limiares, o
pré-registro do FactCG v2, Judge, Golden, RGC, TEST nem resultados registrados. Nenhum
número de DEV-A ou DEV-B é reproduzido aqui: o repositório é público e a divulgação de
resultados depende de autorização do mantenedor. Os números estão no artefato
`phase1b-factcg-v2-eval` (run 46453469680; SHA-256 do relatório
`49d4d4689f3312dc3606e13cc4eccf93ecfbde16ef06c0f9fd10eb365a501352`) e no relatório de
revisão entregue ao mantenedor.

Convenção: **FATO** (verificado no código, nas runs ou nos artefatos), **INFERÊNCIA**
(deduzido de fatos), **HIPÓTESE** (a testar), **EXPERIMENTO** (desenho proposto).

## 1. Estado de partida

- FATO: a seleção DEV-A do FactCG v2 avaliou 16 regras (C0–C15) sobre os mesmos escores
  e não indicou nenhuma candidata pela regra pré-registrada (ganho ≥ 0,5 ponto, limite
  inferior de Bonferroni > 0 com 15 comparações, nenhuma queda > 3 pontos por dataset).
  O FactCG oficial (C0) continua sendo a referência.
- FATO: o controle reproduziu os escores oficiais (diferença máxima abaixo da tolerância
  de 1e-4) e a BA macro publicada do baseline.
- FATO: o DEV-B não foi lido por nenhuma análise. A confirmação DEV-B do v2 nunca foi
  disparada.
- FATO: os escores por janela cifrados da run de inferência 46274781419 expiram em
  2026-12-06 14:51 UTC. Os rótulos cifrados e o relatório DEV-A ficam até 29/12 e 30/12.

## 2. Arquitetura atual (resumo verificado no código)

| Peça | Arquivo | Papel |
|---|---|---|
| Inferência v2 | `scripts/benchmarks/phase1b/factcg_v2.py` | Pontua cada caso com 4 janelamentos, top-2, recuperação lexical e afirmação normalizada; mede custo por leitura |
| Avaliação DEV-A | `factcg_v2_eval.py` | 16 regras, limiares por dataset (Camada 1 do Calibration V2) com validação cruzada em 5 partes, bootstrap pareado estratificado, Bonferroni, IVAP |
| Confirmação v2 | `factcg_v2_confirm.py` | Só para candidata indicada; inativa porque não houve indicação |
| Download seguro | `run_artifacts.py` | Download sequencial com verificação de digest (PR #663) |
| Workflows | `phase1b-dev-factcg-v2*.yml` | Plan, 248 shards, avaliação, confirmação; todos atrás do Environment protegido |

Componentes que esta linha **não pode** modificar: os listados no AGENTS.md §4, o
pré-registro do v2, os scripts e workflows do v2 (o DEV-B do v2 e o H1 exigem que fiquem
idênticos ao commit das runs) e o modelo e o protocolo oficiais do FactCG.

## 3. Achados técnicos e matemáticos

### 3.1 Janelas e truncamento

- FATO: o protocolo oficial usa `max_length` de 2.048 tokens com truncamento
  `only_first` (o documento é cortado, a afirmação fica).
- FATO: o custo registrado da leitura de 1.000 palavras tem `input_tokens_max` igual a
  2.048, o próprio limite.
- INFERÊNCIA: pelo menos um par janela–afirmação de 1.000 palavras foi truncado. O v2 não
  registra quantos. Como a contagem é feita depois do truncamento, não dá para saber a
  fração a partir do relatório.
- HIPÓTESE: o benefício de janelas maiores vem de manter juntas evidências que o
  janelamento oficial separa (fragmentação). O truncamento limita esse benefício nos
  documentos longos.
- EXPERIMENTO R3-E1: contar, só com o tokenizador e sem rótulos, a fração de janelas
  truncadas por janelamento e por dataset. A medida não depende de rótulos e pode rodar
  antes de qualquer novo estudo.

### 3.2 Agregação por máximo

- FATO: C0 e C10 agregam as janelas pelo máximo. É uma regra "existe alguma janela que
  sustenta". Ela é sensível ao número de janelas: com mais janelas, cresce a chance de
  um falso positivo vir de uma janela qualquer.
- INFERÊNCIA: com probabilidades por janela p_i, o máximo tende a crescer com o número de
  janelas mesmo sem evidência nova. Limiares por dataset compensam o nível médio, mas não
  a variação do número de janelas dentro de um mesmo dataset.
- EXPERIMENTO R3-E2: agregação que corrige pelo número de janelas, por exemplo o máximo
  dos logits menos log(n), uma correção do tipo Bonferroni no espaço de log-odds, ou uma
  calibração do máximo condicionada a n. É uma função fixa dos escores já gravados e tem
  custo zero de modelo.

### 3.3 Datasets difíceis

- FATO: o desempenho varia muito entre datasets. A análise por dataset está no relatório
  de revisão.
- INFERÊNCIA (do relatório de revisão): quando a capacidade de ordenar os casos (AUROC)
  de um dataset é baixa para todas as leituras, nenhuma escolha de janela ou de limiar
  consegue recuperá-lo. O problema fica no sinal do modelo para aquele tipo de
  afirmação, não na agregação.
- HIPÓTESE: afirmações que pedem conhecimento de especialista ou síntese de várias
  fontes não são cobertas por um verificador de NLI treinado em pares
  documento–afirmação curtos.
- EXPERIMENTO R3-E3: análise de erros só com agregados, sem expor casos, por comprimento
  do documento, comprimento da afirmação, número de janelas e posição da janela máxima,
  por dataset e por classe. Usa o mecanismo `error_analysis` existente, no DEV-A apenas.

### 3.4 Decisão e calibração

- FATO: a decisão usa limiares por dataset ajustados com validação cruzada. A ECE das
  probabilidades IVAP é relatada, não usada para decidir.
- INFERÊNCIA: a calibração por IVAP já é forte para dados permutáveis. O ganho possível
  está em detectar quando a evidência é insuficiente, não em recalibrar.
- EXPERIMENTO R3-E4: predição seletiva (abster-se quando o intervalo IVAP [p0, p1] for
  largo ou a probabilidade estiver perto do limiar), com a curva risco–cobertura relatada.
  Encaixa no princípio do projeto de que o modelo propõe e a governança decide.

## 4. Revisão científica

Referências citadas de memória pelo autor desta revisão. Conferir DOI e versão antes de
qualquer publicação. Nenhum resultado numérico desses trabalhos é reproduzido aqui.

| Técnica | Referência | Problema | Fundamento | Compatibilidade e custo | Experimento |
|---|---|---|---|---|---|
| Verificação por NLI em nível de documento | FactCG (NAACL 2025); MiniCheck (Tang, Laban, Durrett, EMNLP 2024); AlignScore (Zha et al., ACL 2023) | Afirmação sustentada pelo documento | Classificador treinado em pares (documento, afirmação), com agregação por janelas | É o próprio FactCG; troca de modelo exige novo protocolo | Nenhum agora |
| Agregação de janelas e frases | SummaC (Laban et al., TACL 2022) | Documento maior que o contexto do modelo | Matriz frase × frase e agregação por máximo ou aprendida | Função dos escores já gravados; custo zero | R3-E2 |
| Benchmark multidataset | LLM-AggreFact (com o MiniCheck); ExpertQA (Malaviya et al., NAACL 2024) | Generalização entre domínios | BA por dataset e média macro | Já em uso | — |
| Calibração Venn-Abers / IVAP | Vovk & Petej (2014); Vovk, Petej & Fedorova (NeurIPS 2015) | Probabilidades válidas | Regressão isotônica com garantia de validade | Já em uso | — |
| Calibração de redes | Guo et al. (ICML 2017) | Excesso de confiança | Temperature scaling, ECE | Alternativa mais simples ao IVAP | Apenas comparação |
| Predição seletiva | Geifman & El-Yaniv (NeurIPS 2017) | Abster-se com garantia de risco | Curva risco–cobertura | Alta; sem custo de modelo | R3-E4 |
| Predição conformal | Angelopoulos & Bates (2021, tutorial) | Conjuntos de predição com cobertura | Quantis de escores de não conformidade | Alta; exige partição de calibração | R3-E4 (variante) |
| Combinação de classificadores | Wolpert (1992), stacked generalization | Combinar leituras | Meta-modelo com validação cruzada | Já testado como C14 no v2 | — |
| Ensembles e incerteza | Lakshminarayanan et al. (NeurIPS 2017) | Incerteza epistêmica | Variância entre membros | Custo multiplicado pelo número de modelos | Não prioritário |
| Evidential deep learning | Sensoy, Kaplan, Kandemir (NeurIPS 2018) | Incerteza num único forward | Distribuição de Dirichlet sobre as classes | Exige retreinar o modelo | Fora do escopo de inferência |
| Destilação | Hinton, Vinyals & Dean (2015) | Modelo menor | Treino com rótulos suaves do professor | Exige dados de treino fora do DEV/TEST | Estudo futuro separado |
| LoRA / PEFT | Hu et al. (ICLR 2022) | Ajuste barato | Atualização de posto baixo | Exige dados de treino próprios; nunca DEV/TEST | Estudo futuro separado |
| Reranking de evidências | Nogueira & Cho (2019) | Escolher trechos relevantes | Cross-encoder de relevância | Custo extra por par; substituiria a recuperação lexical (C11) | Estudo futuro |
| Modelos compactos (ex.: família Qwen2.5) | Relatório técnico Qwen2.5 (2024) | Verificador geral menor | LLM ajustado por instrução | Mudaria o modelo; exige protocolo próprio e licença avaliada (AGENTS.md §6) | Não agora |
| Múltiplas comparações | Holm (1979) | Controle do erro familiar | Procedimento step-down | Implementado em `factcg_r3_stats.holm` | Estudos futuros |
| Heterogeneidade | Higgins & Thompson (2002), I² | Ganho médio que esconde efeitos opostos | Q de Cochran | Implementado em `cohort_heterogeneity` | H1 (descritivo) |
| Erros de sinal e magnitude | Gelman & Carlin (2014) | Superestimação após seleção | Type S / Type M | Fundamenta o uso só do DEV-B no H1 | H1 |

## 5. O que esta PR implementa

1. `scripts/benchmarks/phase1b/factcg_r3_stats.py`:
   - validação de probabilidades e rótulos (recusa NaN, infinito, valores fora de [0, 1]
     e rótulos não binários);
   - Holm;
   - limite inferior unilateral do bootstrap e p unilateral;
   - Q de Cochran e I²;
   - poder aproximado.
2. `scripts/benchmarks/phase1b/factcg_r3_confirm.py` e
   `.github/workflows/phase1b-dev-factcg-r3-h1.yml`: o estudo H1, com um único teste
   confirmatório de C10 contra C0 no DEV-B. Ele:
   - ajusta os parâmetros só no DEV-A;
   - antes de ler o DEV-B, verifica que reproduz o relatório DEV-A registrado;
   - usa um bootstrap pareado com semente própria;
   - roda uma única vez e recusa rodar se o DEV-B já tiver sido tocado pelo v2;
   - só roda depois que o mantenedor aprovar o pré-registro.
3. `docs/benchmarks/PREREG-FACTCG-R3-H1-DEVB.md`, com estado PROPOSTA.
4. Testes em `tests/test_phase1b_factcg_r3.py`:
   - casos extremos e entradas inválidas;
   - determinismo;
   - invariância dos parâmetros a mudanças no DEV-B;
   - recusa de relatório alterado ou de outra run;
   - recusa de entradas que não reproduzem o DEV-A;
   - contrato do workflow.

## 6. Proposto, não implementado

- R3-E1 a R3-E4 (seção 3), cada um com pré-registro próprio antes de qualquer número.
- Arquitetura de evidências compiladas (seção 7): só projeto, sem código.
- Qualquer troca de modelo, ajuste fino, destilação ou LoRA: exige dados de treino fora
  do DEV e do TEST, avaliação de licença e origem (AGENTS.md §6) e decisão do mantenedor.

## 7. Arquitetura de evidências compiladas (projeto)

Objetivo: não repetir trabalho determinístico, como segmentação em frases, janelamento,
tokenização e escores do modelo para o mesmo par, sem nunca reaproveitar evidência
incompatível.

- **Chave de conteúdo:** SHA-256 da serialização canônica de
  (texto do documento normalizado, texto da afirmação, versão da segmentação, regra de
  janelamento, nome e revisão do modelo, hash do tokenizador, template, `max_length`,
  truncamento, dtype, versões de torch e transformers).
  Qualquer componente diferente gera outra chave, e a chave antiga nunca é usada.
- **Normalização:** só a que o protocolo oficial já faz. Nenhuma normalização nova pode
  entrar na chave sem um teste de equivalência (a mesma entrada deve dar o mesmo escore
  dentro de 1e-5, como em `phase1b-inference-equivalence`).
- **Imutabilidade:** as entradas do cache são escritas uma vez e endereçadas pelo
  conteúdo. Cada entrada leva a proveniência: run, commit e hash dos lockfiles.
- **Separação:** recuperação e janelamento ficam numa etapa, os escores do modelo noutra
  e a decisão (limiares, regras) numa terceira. A decisão nunca é cacheada junto com o
  escore.
- **Riscos e controles:**
  - colisão de SHA-256: desprezível, mas a chave guarda também os tamanhos;
  - invalidação: a versão de cada dependência entra na chave;
  - proveniência: um manifesto assinado por run;
  - vazamento: o cache contém texto do benchmark, então fica cifrado como os artefatos
    atuais e nunca é publicado.
- **Primeiro passo:** medir antes de construir. O relatório v2 já mede o custo de modelo
  por leitura. Falta medir quanto das leituras se repete entre runs e entre
  janelamentos; por exemplo, uma janela de 550 palavras que coincide com uma de 1.000
  quando o documento é curto.

## 8. CI: três níveis distintos

| Nível | O que prova | Onde |
|---|---|---|
| Testes de software | O código faz o que diz, recusa entradas inválidas e é determinístico | `test (3.11/3.12/3.13)`, em todo PR |
| Avaliação experimental DEV | Medidas exploratórias ou de seleção | Workflows `phase1b-dev-*`, só por dispatch manual e com Environment protegido |
| Validação confirmatória | Uma hipótese pré-registrada, testada uma vez | H1 e futuros, com pré-registro aprovado |

CI verde significa que o software está correto. Não significa que o modelo é melhor.

## 9. Rodada 2 — auditoria, achados e estudo de desenvolvimento D1

### 9.1 Achados verificados no código (FATO, com teste)

| # | Achado | Onde | Teste |
|---|---|---|---|
| F1 | O chunker oficial cria uma **janela vazia** quando a primeira frase do documento passa do limite de palavras: o pedaço vazio é anexado antes da frase longa e depois pontuado contra a afirmação. O v2 reproduz isso de propósito (equivalência byte a byte). O efeito cresce em janelas menores. | `protocols.chunk_factcg`, `factcg_v2.window_document` | `test_official_chunker_emits_an_empty_window_when_the_first_sentence_is_too_long` |
| F2 | Uma frase maior que o limite vira uma janela inteira, sem corte, e pode passar de `max_length`. Nesse caso o documento é truncado (`only_first`) e o v2 não conta quantas vezes isso acontece. | `window_document`, `run_shard` | Medição R3-E1 pendente |
| F3 | Os limiares por dataset pressupõem que o dataset de cada afirmação é conhecido. Para afirmações nunca vistas isso não vale, então a BA com limiares por dataset é um cenário de domínio conhecido, não de implantação. | `freeze_candidate`, `crossfit_predictions` | D1 compara com um limiar único (`pooled`) |
| F4 | A recuperação lexical conta como "palavra de conteúdo" toda palavra com 3 letras ou mais, inclusive palavras funcionais ("the", "and"), sem stemming. É ruído na escolha das frases. | `factcg_v2.content_words` | Documentado |
| F5 | A correção do máximo pelo número de janelas (logit do máximo − log n), justificada pelo limite da união, **corrige demais** quando os escores não são probabilidades de cauda: numa simulação nula uniforme, o escore corrigido cai com n. Já a média LSE normalizada por n quase não se move. | `factcg_r3_aggregation` | `test_size_correction_overcorrects_under_a_uniform_null` |

Nenhum desses pontos foi alterado no caminho oficial: F1 e F2 fazem parte do protocolo
oficial do FactCG e mudar isso exige uma decisão do mantenedor.

### 9.2 Teto imposto pela ordenação (matemática, sem números do benchmark)

Para escores binormais de variância igual com separação d:

- AUROC = Φ(d/√2);
- a melhor BA com um limiar é Φ(d/2);
- logo, BA_max = Φ(Φ⁻¹(AUROC)/√2), implementado em
  `factcg_r3_stats.binormal_ba_ceiling`.

Para chegar a uma BA b é preciso ter AUROC = Φ(√2 · Φ⁻¹(b)):

| BA desejada | AUROC necessário |
|---|---|
| 82% | ≈ 0,902 |
| 90% | ≈ 0,965 |

Como a BA macro é uma média por dataset, 90% exige AUROC perto de 0,965 em **todos** os
datasets, ou valores ainda maiores nos outros para compensar um dataset difícil.

Consequência:
- trocar limiar, calibração ou agregação não muda a ordenação dentro de um janelamento,
  ou muda pouco;
- ganhos grandes exigem um sinal melhor: modelo, evidência ou formulação da tarefa.

O D1 calcula esse teto por dataset no DEV-A.

### 9.3 Estudo de desenvolvimento D1 (DEV-A, exploratório)

- **Regras fixadas no código antes de qualquer resultado do D1** (`factcg_r3_dev.RULES`):

  | Regra | Agregação | Janelas |
  |---|---|---|
  | R0 | máximo (controle oficial) | 550 palavras |
  | R1 | máximo (C10 do v2) | 1.000 palavras |
  | R2 / R3 | média LSE dos logits, τ = 1 | 550 / 1.000 |
  | R4 / R5 | logit do máximo − log n | 550 / 1.000 |
  | R6 | média dos 2 maiores | 1.000 |
  | R7 | noisy-OR (referência) | 550 |

- **Duas políticas de limiar,** ambas com validação cruzada nas dobras do Calibration V2:
  por dataset e limiar único.
- **Relatado para cada regra:**
  - BA macro com IC95;
  - comparação pareada com R0, com p unilateral do bootstrap e correção de Holm;
  - indicador de regressão (> 3 pontos em algum dataset);
  - AUROC e teto binormal por dataset.
- **Também relatado para o controle:**
  - calibração (bruta, IVAP, temperature, Platt e beta, com validação cruzada): ECE com
    bins de massa igual, Brier, log-loss e curva de confiabilidade;
  - curva risco–cobertura com abstenção pela largura do intervalo IVAP.
- **Limites:** o D1 não seleciona nem confirma nada. O DEV-A já foi visto por análises
  anteriores, então todo ganho do D1 é hipótese.
- **Execução:** `.github/workflows/phase1b-dev-factcg-r3-d1.yml`, depois do merge, com
  dispatch e aprovação no Environment. O D1 usa os mesmos escores cifrados e, portanto,
  tem o **mesmo prazo**: 2026-12-06 14:51 UTC.
- **Relação com o H1:** o D1 não lê o DEV-B. Uma regra promissora do D1 **não** pode ser
  confirmada no DEV-B se o H1 usar o DEV-B antes. O mantenedor escolhe a hipótese única
  do DEV-B.

### 9.4 Arquitetura modular proposta (projeto)

Fluxo: Claim Analyzer → Evidence Retriever → Evidence Ranker → Evidence Reasoner
(FactCG por janela) → Contradiction Detector → Probabilistic Aggregator → Calibration
Layer → Uncertainty Estimator → **AYORAI Judge**, que é a autoridade determinística.

Cada etapa expõe um contrato separado: afirmação, evidência, relevância, suporte,
contradição, confiança e decisão. Os módulos `factcg_r3_aggregation` e
`factcg_r3_calibration` são as primeiras peças, isoladas do caminho oficial.

- **Detector de contradição:** o FactCG é binário (sustentado ou não), então não
  distingue "contradito" de "sem evidência". Separar os dois exige um modelo NLI de 3
  classes, como o protocolo mDeBERTa já existente, e um pré-registro próprio.
- **LLM:** nenhum LLM substitui o Judge.

## 10. Próximas etapas

1. Decisão do mantenedor sobre o H1: aprovar, ajustar ou rejeitar o pré-registro.
   Prazo técnico: 2026-12-06 14:51 UTC.
2. R3-E1 (contagem de truncamento), que não depende de rótulos.
3. D1 no DEV-A, se autorizado, antes do prazo dos escores cifrados.
4. Pré-registro de R3-E2 e R3-E4 para uma nova rodada de inferência.
   - Com o DEV-B usado pelo H1, será preciso uma nova partição de seleção ou um conjunto
     novo, a definir antes de qualquer número.
   - O TEST continua reservado ao protocolo que o governa.

## 11. Desfecho (adendo de 2026-12-04)

Este adendo não altera as seções anteriores; registra o que aconteceu depois delas.

- **D1** (run 47222522959, DEV-A, exploratório): nenhuma das outras regras de agregação de
  janelas superou a C10.
- **H1** (run 47255554852, DEV-B, confirmatório):
  - a C10 foi confirmada pela regra pré-registrada;
  - BA macro 75,58 → 76,55, com IC95 do ganho de +0,19 a +1,77.
- **TEST** (run 47268204947, leitura única, `PREREG-FACTCG-C10-TEST.md`): a C10 **não** foi
  confirmada.
  - Com limiar por dataset: C0 76,82 e C10 76,55 (−0,26; IC95 −0,97 a +0,43); o
    AggreFact-CNN caiu 3,9 pontos.
  - Com limiar 0,5: C0 75,62 e C10 75,08.
- **Decisão:** ADR-014. A C10 é rejeitada e o C0 continua como baseline oficial.
- **Lição (INFERÊNCIA):** o ganho da melhor candidata, escolhida no DEV-A e confirmada uma
  vez no DEV-B, não se repetiu no TEST. As próximas melhorias devem vir do modelo (Etapa 1),
  não da forma de leitura. O item 4 da seção 10 (R3-E2 e R3-E4) fica sem prioridade.

