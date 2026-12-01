# FactCG Next — investigação de um verificador com mais capacidade de discriminação

**Natureza:** pesquisa e protótipos experimentais. Não altera o FactCG oficial, seus
limiares, Judge, Golden, RGC, TEST nem resultados registrados. Nenhum número de DEV-A,
DEV-B ou TEST está neste documento. Nenhum modelo foi treinado.

Convenção: **FATO** (verificado), **INFERÊNCIA**, **HIPÓTESE**, **EXPERIMENTO**.

## 1. Pergunta e limite honesto

A Research 3.0 mostrou que limiar, calibração e agregação não mudam a ordenação dos casos
(seção 9.2 de `FACTCG-RESEARCH-3.0.md`). Para chegar a 80, 85 ou 90% de BA macro é
preciso um verificador com AUROC maior em todos os datasets.

**FATO (verificado no card do Hugging Face `bespokelabs/Bespoke-MiniCheck-7B`, imagem
`performance.png`, leaderboard LLM-AggreFact, split *test*):** BA média dos sistemas
publicados nos 11 datasets.

| Sistema | Tamanho | BA média |
|---|---|---|
| Bespoke-MiniCheck-7B | 7B | 77,4 |
| Claude-3.5 Sonnet | — | 77,2 |
| Mistral-Large 2 | 123B | 76,5 |
| gpt-4o-2024-05-13 | — | 75,9 |
| Qwen2.5-72B-Instruct | 72B | 75,6 |
| MiniCheck-Flan-T5-L | 0,8B | 75,0 |
| Llama-3.3-70B-Instruct | 70B | 74,5 |
| Llama-3.1-405B-Instruct | 405B | 74,4 |

**INFERÊNCIA:**
- O melhor sistema publicado está em torno de 77% no split *test* (o TEST deste projeto
  é esse split; o DEV é o split *dev* do mesmo benchmark).
- 80% seria um avanço sobre o estado da arte publicado.
- 85% e 90% ficariam muito acima de qualquer sistema listado, incluindo LLMs de 70B a
  405B.
- A meta de 90% deve ser tratada como hipótese de longo prazo. É provável que exija
  mudar a formulação da tarefa (evidência adicional, decomposição da afirmação), e não
  apenas trocar o modelo.

## 2. Modelos candidatos (FATO: metadados lidos do Hugging Face em 2026-11-30)

| Modelo | Base | Parâmetros | Licença | Classes | Observação |
|---|---|---|---|---|---|
| `yaxili96/FactCG-DeBERTa-v3-Large` (oficial, C0) | DeBERTa-v3-large | 435M | MIT | 2 | arXiv 2501.17144 (NAACL 2025) |
| `lytang/MiniCheck-DeBERTa-v3-Large` | DeBERTa-v3-large | ~0,4B | MIT | 2 | arXiv 2404.10774 (EMNLP 2024); já fixado no projeto |
| `lytang/MiniCheck-Flan-T5-Large` | Flan-T5-large | 0,8B | MIT | 2 | seq2seq |
| `bespokelabs/Bespoke-MiniCheck-7B` | InternLM2.5-7B | 7,7B | **sem licença no card** | 2 | `custom_code`; avaliar a licença da base antes de qualquer uso |
| `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` | DeBERTa-v3-large | 435M | MIT | 3 (entailment / neutral / contradiction) | treinado em MNLI, ANLI, FEVER, LingNLI, WANLI |
| `tasksource/ModernBERT-large-nli` | ModernBERT-large | 396M | Apache-2.0 | 3 | contexto de 2.048 posições no config; treinado também em DocNLI |
| `vectara/hallucination_evaluation_model` (HHEM-2.1-open) | Flan-T5-base | 110M | Apache-2.0 | 2 | exige `custom_code`, por isso foi **excluído** dos protótipos (código remoto) |

Família Qwen:
- O Qwen2.5-72B-Instruct aparece no leaderboard acima (75,6), abaixo do Bespoke 7B
  especializado.
- **INFERÊNCIA:** um Qwen pequeno sem ajuste não deve superar verificadores
  especializados. Um Qwen pequeno ajustado com LoRA é um experimento possível (seção 6),
  mas exige GPU e dados de treino autorizados.

## 3. Dados de treino (FATO: licenças lidas do Hugging Face)

| Dataset | Licença | Uso possível | Risco |
|---|---|---|---|
| `facebook/anli` | CC-BY-NC-4.0 | Treino em pesquisa | **Não comercial**: um modelo treinado nele não pode ser distribuído junto com o projeto (Apache-2.0) sem análise jurídica |
| `nyu-mll/multi_nli` | CC-BY-3.0 / CC-BY-SA-3.0 / MIT / outras | Treino | Licenças mistas por gênero |
| `fever/fever` | CC-BY-SA-3.0 / GPL-3.0 | Treino | Copyleft |
| `tasksource/doc-nli` | BSD | Treino e avaliação externa | Premissas de corpora de notícias e sumarização; possível sobreposição de documentos com AggreFact-CNN |
| `lytang/C2D-and-D2C-MiniCheck` | MIT | Treino | Sintético, gerado por LLM. O protótipo não o usa. A regra "sem dados sintéticos" vale para o benchmark oficial, e o treino com ele exige decisão do mantenedor |
| `osunlp/AttributionBench` | Apache-2.0 | Treino in-domain para atribuição | **Contém ExpertQA** (arXiv 2309.07852): é a fonte mais relevante para o dataset difícil e também o maior risco de contaminação |
| `lytang/LLM-AggreFact` | CC-BY-ND-4.0, acesso restrito | **Somente avaliação** (DEV/TEST) | Nunca usar para treino; a cláusula ND reforça isso |

- **FATO:** o LLM-AggreFact traz a coluna `contamination_identifier`.
- **EXPERIMENTO N0 (obrigatório antes de qualquer treino):** verificar a sobreposição de
  13-gramas entre cada fonte de treino e os documentos e afirmações do DEV, dentro do job
  protegido, só com contagens agregadas (`factcg_next_contamination.py`).

## 4. ExpertQA

- **FATO (relatório DEV-A, sem números aqui):** o ExpertQA tem a menor capacidade de
  ordenação em todas as leituras, e nenhuma janela ou agregação muda isso.
- **FATO:** o AttributionBench, cujo título é "How Hard is Automatic Attribution
  Evaluation?" (arXiv 2402.15089), reúne ExpertQA e outras fontes de atribuição com
  splits de treino, in-domain e out-of-domain.
- **HIPÓTESES**, em ordem de custo:
  1. **H-EQ1:** uma parte das afirmações exige conhecimento externo ao documento. Os
     rótulos medem a atribuição a fontes citadas, e o documento visto pelo verificador
     não as contém por inteiro. Se isso for verdade, nenhum verificador
     documento–afirmação consegue resolver esses casos.
     - Teste: análise agregada por comprimento do documento e por número de fontes,
       mais uma amostra anotada por humanos (AGENTS.md §5 se aplica a dados em PT-BR).
  2. **H-EQ2:** ajuste fino in-domain com o treino do ExpertQA via AttributionBench
     melhora o ExpertQA sem piorar os outros datasets.
     - Exige N0, porque o ExpertQA do LLM-AggreFact pode compartilhar itens com o treino
       do AttributionBench.
  3. **H-EQ3:** um verificador de 3 classes separa "não sustentado" de "contradito" e
     ajuda nos falsos positivos.
  4. **H-EQ4:** um verificador baseado em LLM (Bespoke 7B) ordena melhor o ExpertQA.
     - Custo alto; a licença precisa ser resolvida antes.

## 5. Técnicas

| Técnica | Referência | Fundamento | Custo | Compatível com | Experimento |
|---|---|---|---|---|---|
| Ajuste fino completo | DeBERTaV3 (arXiv 2111.09543, verificado nas tags) | Gradiente sobre todos os pesos | GPU, horas | Qualquer modelo base de ~0,4B | N3 |
| LoRA | Hu et al., arXiv 2106.09685 (de memória) | Atualização de posto baixo ΔW = BA | Pouca memória | DeBERTa, ModernBERT, Qwen | N3/N4 |
| QLoRA | Dettmers et al., arXiv 2305.14314 (de memória) | LoRA sobre pesos de 4 bits | GPU pequena | LLMs de 7B | N4 |
| Destilação | Hinton, Vinyals & Dean, arXiv 1503.02531 (de memória) | Imitar as probabilidades de um professor | Inferência do professor e treino do aluno | Professor: Bespoke 7B → aluno: DeBERTa | N5 |
| Treino contrastivo | SimCSE, arXiv 2104.08821 (de memória) | Aproximar os pares (afirmação, evidência que a sustenta) e afastar os demais | GPU | Reranker de evidências | N6 |
| Reranker cross-encoder | Nogueira & Cho, arXiv 1901.04085 (de memória) | Relevância (consulta, passagem) | +1 forward por candidato | Substitui a recuperação lexical (C11) | N6 |
| Decomposição da afirmação | MiniCheck (arXiv 2404.10774, verificado): o card do 7B exige uma frase por afirmação | Verificar frase a frase e combinar pelo mínimo | Poucos forwards extras | Todos | N2 |
| NLI de 3 classes | Modelos da seção 2 | Separar contradição de falta de evidência | O mesmo de um modelo de 0,4B | Contradiction Detector | N1 |

## 6. Matriz de experimentos

Todos em DEV-A ou em conjuntos externos. DEV-B e TEST não são usados em nenhuma etapa.
Cada experimento precisa de pré-registro próprio antes de olhar resultados no DEV-A.

| ID | Hipótese | Dados | Custo | Benefício potencial (hipótese) | Risco principal |
|---|---|---|---|---|---|
| N0 | O treino candidato não contém documentos ou afirmações do DEV/TEST | Treino × DEV (no job protegido) | Baixo, CPU | Condição para N3–N5 | Falso negativo de sobreposição parafraseada |
| N1 | Verificadores de 3 classes, ou a combinação deles com o FactCG, ordenam melhor | DEV-A, inferência sem treino | Médio: 1 rodada de 248 shards por modelo | Maior AUROC macro; contradição explícita | Teto parecido com o do FactCG, porque todos são DeBERTa-large com dados parecidos |
| N2 | Decompor a afirmação em frases (mínimo entre elas) melhora os datasets de afirmações longas | DEV-A | Baixo; o v2 já tem a leitura C7 | Ganho em afirmações com várias frases | O resultado da C7 do v2 está no relatório de revisão; com outros modelos, é preciso medir de novo |
| N3 | DeBERTa ou ModernBERT ajustado (completo ou LoRA) com dados autorizados e sem contaminação supera o C0 fora do treino | Treino autorizado; avaliação no DEV-A | GPU, horas | +AUROC em todos os datasets | Sobreajuste ao domínio do treino; licenças (ANLI é NC) |
| N4 | Um LLM pequeno (Qwen 0,5–7B) com LoRA como verificador | Igual ao N3 | GPU; inferência lenta em CPU | Melhor raciocínio com várias evidências | Custo de inferência de 248 shards em CPU inviável sem GPU |
| N5 | Destilar o Bespoke 7B em DeBERTa mantém parte do ganho com custo de 0,4B | Professor rotulando dados de treino autorizados | GPU para o professor | Mais AUROC com o custo atual | Licença do professor; ruído do professor |
| N6 | Um reranker escolhe evidências melhores que a recuperação lexical | DEV-A | Médio | Ganho em documentos longos | A recuperação já mostrou limite no ExpertQA |
| N7 | Combinação fixa de verificadores diferentes (média de logits) | DEV-A, sem ajuste | O custo somado dos membros | Ganho se os erros forem pouco correlacionados | Custo; multiplicidade de comparações |

## 7. Arquitetura FactCG Next (independente do modelo oficial)

1. **Claim Analyzer:** divide a afirmação em frases (`factcg_v2.split_claim`).
2. **Evidence Retriever:** janelas ou recuperação.
3. **Evidence Ranker:** reranker (N6).
4. **Evidence Reasoner:** verificadores com uma interface comum (`factcg_next_scorers.Verdict`):
   suporte, contradição e número de janelas lidas.
5. **Contradiction Detector:** modelos de 3 classes (N1).
6. **Probabilistic Aggregator:** `factcg_r3_aggregation`.
7. **Calibration Layer:** `factcg_r3_calibration`, com IVAP.
8. **Uncertainty Estimator:** largura do intervalo IVAP, divergência entre verificadores
   e abstenção.
9. **AYORAI Judge:** a autoridade determinística, sem alteração.

## 8. O que foi implementado nesta rodada

- `factcg_next_scorers.py`: adaptador de modelos NLI de 3 classes com revisões fixadas,
  `trust_remote_code=False`, empacotamento de frases em janelas e o par suporte /
  contradição.
- `factcg_next_contamination.py`: verificação de sobreposição por 13-gramas com hash,
  saída só agregada.
- `factcg_next_pilot.py`: piloto reprodutível em CPU sobre um conjunto **externo**
  (DocNLI, BSD, parquet fixado por SHA-256, amostra estratificada com semente).
  - Compara FactCG, MiniCheck, DeBERTa-NLI, ModernBERT-NLI e duas combinações fixas.
  - Relata AUROC com intervalo pareado e BA com limiar por validação cruzada.
  - Não estima o desempenho no LLM-AggreFact.
- Testes em `tests/test_phase1b_factcg_next.py`.

## 9. O que falta para medir no DEV-A (depende de autorização)

1. Workflow de inferência dos candidatos só no DEV-A, no mesmo molde dos 248 shards
   protegidos do v2, com o DEV-B excluído antes da inferência para que nenhum escore do
   DEV-B seja calculado.
2. Pré-registro do N1/N7, com regras, Holm e critério de não regressão por dataset,
   antes de qualquer resultado.
3. Para N3–N5: GPU, dados de treino autorizados, N0 aprovado e decisão sobre licenças.

## 10. Auditoria do piloto externo: correções e lição metodológica

Os números do piloto (DocNLI, 400 pares) estão no relatório de revisão entregue ao
mantenedor e não neste repositório público. Aqui ficam os defeitos e as correções, que
são fatos sobre o código.

| # | Problema | Causa raiz | Onde | Correção | Teste |
|---|---|---|---|---|---|
| F1 | O tokenizer do DeBERTa-NLI muda a codificação de 10 dos 800 textos do piloto e gera 12 tokens [UNK], contra 1 no tokenizer fixado | `AutoTokenizer` reconstrói o DeBERTa-v3 a partir do `spm.model` no transformers 5 (problema já conhecido no caminho oficial, P4-01) | `factcg_next_scorers.NliVerifier.__init__` | `run_shard.load_pinned_tokenizer` (o `tokenizer.json` da revisão) | `test_f1_nli_tokenizer_is_loaded_from_the_pinned_tokenizer_json` |
| F2 | Em 33 de 400 afirmações, o fim da janela de evidência era cortado sem aviso | Orçamento fixo de 400 tokens com afirmações de mais de 109 tokens e `max_length` 512 | `NliVerifier.score` | `window_budget` por afirmação, contagem de janelas truncadas e truncamento explícito da afirmação longa | `test_f2_window_budget_*`, `test_f2_score_uses_the_per_claim_budget_and_counts_truncation` |
| F3 | Janelas com várias frases podiam passar do orçamento depois de juntas, e o fim da evidência voltava a ser cortado sem aviso | O tamanho da janela era a soma das contagens de cada frase, mas a tokenização em subpalavras não é aditiva. Achado pelo smoke com modelos reais na CI, depois do piloto | `factcg_next_scorers.pack_sentences` | O orçamento é verificado no texto da janela já montada | `test_f3_*` e `factcg_next_smoke.py` |
| M1 | A primeira comparação antes/depois atribuía às correções mudanças de previsão que vinham do reajuste de limiar (14 das 15 mudanças ocorreram em pares cujo escore não mudou) | Limiar recalculado por validação cruzada em cada execução, com amostra pequena | `factcg_next_compare` | Três políticas: `refit`, `frozen_before` e `fixed_0_5`, mais a lista de pares cujo escore mudou | `test_frozen_thresholds_attribute_every_flip_to_a_score_change` |

**Lição (M1):** para medir o efeito de uma mudança de código sobre as previsões, a
comparação precisa manter o limiar fixo. Reajustar o limiar em cada execução mede o
efeito somado do código e da instabilidade do limiar. Em 400 pares, essa instabilidade
basta para mover a BA em mais de um ponto sem nenhuma mudança real nos escores.

O F3 foi encontrado **depois** do piloto. As execuções congeladas do piloto (original e
corrigida) usam o empacotamento anterior, e o efeito do F3 nas previsões não foi medido.

As chaves `pinned_tokenizer` e `per_claim_budget` do `NliVerifier` existem só para a
ablação fatorial (nenhuma correção, só F1, só F2, as duas). As duas vêm ligadas por
padrão.
