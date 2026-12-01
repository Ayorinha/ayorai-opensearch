# Auditoria independente — critérios estatísticos, vazamento e implementação (FactCG Next)

Data: 2026-12-01. Escopo:
- código e documentos da PR #664 (`factcg_r3_*`, `factcg_next_*`, workflows H1 e D1,
  pré-registros H1 e N7/N8);
- leitura (sem alteração) dos módulos do v2 que essa PR reutiliza.

Nenhum número do DEV-A, DEV-B ou TEST aparece aqui.

Convenção: **FATO** (verificado no código ou em execução), **INFERÊNCIA**, **RISCO**,
**AÇÃO** (já feita nesta PR) e **RECOMENDAÇÃO** (depende de decisão).

## A. Critérios estatísticos

**A1. Os intervalos de bootstrap no DEV-A não incluem a variância da estimação do limiar.**
- **FATO:** `factcg_v2_eval.stratified_bootstrap` reamostra previsões já binarizadas; os
  limiares da validação cruzada não são reajustados em cada réplica. O mesmo vale para o
  D1 e para o N7/N8, que reutilizam a função.
- **FATO (piloto externo):** com 400 pares, só o reajuste do limiar moveu a BA em mais de
  um ponto sem nenhuma mudança de escore (M1 em `FACTCG-NEXT.md` §10).
- **INFERÊNCIA:** os IC95 de ΔBA no DEV-A são otimistas (mais estreitos que a incerteza
  real). O efeito deve ser menor com cerca de 15 mil casos, mas não é nulo.
- **AÇÃO:** o pré-registro do N7/N8 relata o AUROC macro, que não depende de limiar, e
  declara a limitação.
- **RECOMENDAÇÃO:** em estudos futuros, usar bootstrap aninhado (reajustar os limiares em
  cada réplica, mais caro) ou um desfecho primário que não dependa de limiar.
- Os protocolos congelados do v2 e do H1 **não** foram alterados.
- No H1 a questão não se aplica da mesma forma: os limiares vêm do DEV-A e ficam fixos no
  DEV-B. A inferência é condicional aos parâmetros do DEV-A, o que é legítimo e deve ser
  declarado.

**A2. Os limiares por dataset são um "oráculo de domínio".**
- **FATO:** a regra da Camada 1 do Calibration V2 usa o dataset do caso para escolher o
  limiar.
- Para afirmações novas, de origem desconhecida, isso não existe.
- **AÇÃO:** o D1 e o N7/N8 relatam também o limiar único (`pooled`).

**A3. Multiplicidade entre estudos.**
- **FATO:** o DEV-A já foi usado pelo v2 (16 regras) e seria usado pelo D1 (8 regras em 2
  políticas) e pelo N7/N8 (2 comparações).
- Cada estudo controla o próprio erro familiar, mas o conjunto de análises no mesmo DEV-A
  aumenta a chance de um "vencedor" por acaso.
- **RECOMENDAÇÃO:** tratar todo resultado do DEV-A como seleção e confirmar só em dados
  intocados. O DEV-B é único; ver `DECISOES-H1-D1.md`.

**A4. Bonferroni contra Holm.**
- O v2 usou Bonferroni com 15 comparações, que é válido mas conservador.
- O N7/N8 usa Holm, que tem o mesmo controle do erro familiar e é sempre pelo menos tão
  poderoso (`factcg_r3_stats.holm`, testado).
- Nada foi aplicado retroativamente.

**A5. Intervalos percentis e convenção de índice.**
- **FATO:** o mesmo índice (`int(α/2·B)`, `int((1−α/2)·B)−1`) é usado em todos os
  módulos.
- O p unilateral `(1 + #{Δ ≤ 0}) / (1 + B)` é conservador.
- Sem defeito encontrado.

**A6. Estratificação do bootstrap.**
- O bootstrap estratifica por dataset, mas não por classe dentro do dataset.
- Em datasets pequenos e desbalanceados, uma réplica pode ter poucos negativos, o que
  aumenta a variância da BA por dataset.
- **RISCO baixo**, já refletido nos intervalos por dataset.

**A7. A média macro dá peso igual aos 11 datasets.**
- Os datasets pequenos dominam a variância da BA macro.
- **RECOMENDAÇÃO:** sempre relatar a BA por dataset com IC; isso já é feito.

**A8. Significância e relevância.**
- O N7/N8 exige ganho mínimo de 0,5 ponto, além da significância.
- O H1 separa "confirmada" de "relevante na prática".
- **FATO:** a regra está no código e nos testes.

## B. Controles contra vazamento

| Controle | Onde | Teste |
|---|---|---|
| A avaliação do v2 não lê o DEV-B | `factcg_v2_eval.evaluate` | `test_evaluate_never_reads_dev_b` (v2) |
| O D1 não lê o DEV-B | `factcg_r3_dev.develop` | `test_d1_never_reads_dev_b` |
| No H1, os parâmetros vêm só do DEV-A e o relatório DEV-A precisa ser reproduzido antes de ler o DEV-B | `factcg_r3_confirm` | `test_dev_b_never_changes_the_parameters`, `test_h1_refuses_dev_a_inputs_that_do_not_reproduce_the_report` |
| O N7/N8 recusa casos do DEV-B, e os rótulos do DEV-B não influenciam | `factcg_next_dev_eval.dev_a_only` | `test_leakage_guard_refuses_any_dev_b_record`, `test_dev_b_labels_cannot_influence_the_report` |
| O N7 tem pesos fixos, sem ajuste | `candidate_scores` | `test_candidates_are_the_preregistered_fixed_functions` |
| Nenhum dado de treino do LLM-AggreFact | Cards dos modelos (FactCG, MiniCheck, DeBERTa-NLI, ModernBERT-NLI) | Contaminação N0 pendente para o DocNLI no ModernBERT-NLI |

- **RISCO de contaminação indireta:** o ModernBERT-NLI foi treinado com DocNLI, que tem
  premissas de corpora de notícias. Pode haver documentos em comum com o AggreFact-CNN.
- O N0 mede essa sobreposição antes de qualquer rótulo e não exclui casos.

## C. Implementação

**C1. Gate de aprovação aceitava o texto de instrução.** Defeito real, corrigido.
- **FATO:** o gate do H1 (`factcg_r3_confirm.require_approved_preregistration`) e o do
  N7/N8 procuravam a frase de aprovação em **qualquer lugar** do documento.
- Os dois pré-registros citam essa frase nas instruções de aprovação. Por isso, o gate do
  H1 **aceitaria rodar com o pré-registro ainda em PROPOSTA**.
- O teste anterior não pegou isso, porque pulava a verificação quando a frase existia.
- **AÇÃO:**
  - `factcg_r3_stats.preregistration_approved` passou a ler só a linha de estado (a
    primeira que começa com `**Estado:**`);
  - os testes ficaram estritos e incluem
    `test_preregistration_gate_reads_the_status_line_only`.
- **FATO:** o gate do v2 (`factcg_v2_eval._require_approved_preregistration`) tem a mesma
  forma de busca. Não foi alterado: é código congelado, e o pré-registro do v2 já está
  aprovado, então não há bypass hoje.
- **RECOMENDAÇÃO:** corrigir o gate do v2 numa PR própria e autorizada, se o mantenedor
  quiser.

**C2. Erros silenciosos do adaptador NLI (F1, F2), corrigidos.** Ver `FACTCG-NEXT.md` §10.
Efeito medido no piloto externo: nenhum ganho de acurácia; são correções de corretude.

**C2b. F3: empacotamento não aditivo, corrigido.**
- **FATO:** o smoke com modelos reais na CI (`factcg-next-inference-smoke`) falhou com "a multi-sentence window exceeds the budget".
- O empacotamento somava as contagens de cada frase, mas, depois de juntas, as janelas podiam passar do orçamento.
- **AÇÃO:** o orçamento passa a ser verificado no texto da janela montada, com testes de regressão (`test_f3_*`).
- Isso confirma a recomendação C4: o caminho com modelos reais precisa rodar na CI.

**C3. Comparação antes/depois instável (M1), corrigida.** O limiar agora fica congelado
ou fixo.

**C4. Código que depende de modelos reais não roda na CI.**
- **FATO:** a CI de testes não instala torch.
- `NliVerifier.score`, `CrossEncoderReranker` e `factcg_next_pilot score` são cobertos
  pelos testes só nas partes puras: orçamento, empacotamento, rótulos e decisão.
- O caminho real foi exercitado só nas execuções locais do piloto.
- **RECOMENDAÇÃO:** um job de fumaça com modelos reais sobre texto sintético, no molde de
  `phase1b-inference-equivalence`, antes de qualquer inferência protegida.

**C5. Commit intermediário sem a dependência que o teste importa.**
- **FATO:** em `9d82ab6a`, o teste importa `factcg_r3_confirm`, que só chega em
  `aebcf6c2`.
- Isso afeta o `git bisect`, mas não a PR (merge por squash). **RISCO baixo.**

**C6. Latência medida em CPU compartilhada e não intercalada.** Os valores são
indicativos.

**C7. Os escores por janela do v2 expiram em 2026-12-06 14:51 UTC.**
- O H1 e o D1 dependem deles.
- Depois disso, os dois exigem refazer a inferência das leituras necessárias.

## D. Auditoria da PR #664 (sem merge)

| Item | Estado |
|---|---|
| Commits | 9 até `3c75a4ca`, mais os desta auditoria; todos em nome de ANDERSON AYORA, sem coautoria |
| Arquivos | Todos novos; nenhum arquivo protegido (AGENTS.md §4) nem código ou workflow congelado do v2 alterado |
| CI | Verde no commit `3c75a4ca` (21 de 21) |
| Números do benchmark | Nenhum número do DEV-A, DEV-B ou TEST; a única cifra é a do leaderboard público do LLM-AggreFact |
| Descrição | Contém um rodapé de ferramenta acrescentado pela integração, a ser removido manualmente pelo mantenedor (AGENTS.md §2) |
| Escopo | Reúne Research 3.0 (H1, D1, estatística) e FactCG Next. **RECOMENDAÇÃO:** decidir se a PR deve ser dividida antes do merge, porque o AGENTS.md pede uma PR por tarefa coerente |
| Gate | A correção do C1 é condição para qualquer merge que inclua o H1 |

## E. Oportunidades de melhoria do FactCG Next

1. Documentos longos são o principal ponto fraco no piloto externo. Verificadores de
   contexto longo (N8) e decomposição da afirmação merecem prioridade.
2. Combinações fixas de verificadores de famílias diferentes (N7) não têm custo de ajuste
   nem risco de vazamento.
3. Separar contradição de falta de evidência com um verificador de 3 classes, com
   abstenção medida pela curva risco–cobertura.
4. Um selecionador de evidência treinado para NLI em vez de um reranker de busca: o
   reranker MS MARCO piorou o resultado no piloto externo.
5. Para chegar a 85–90%, é preciso mais capacidade de ordenação.
   - Opções: ajuste fino ou destilação com dados autorizados, após o N0.
   - Não há caminho sem treino no horizonte atual.
