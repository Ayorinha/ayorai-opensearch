# Resultado — caminho servido do `/v1/check` com FactCG, no DEV-A

Data: 2026-12-20. Pré-registro: `docs/benchmarks/PREREG-SERVED-PATH-FACTCG-DEVA.md`
(aprovado em 2026-12-18). Registro autorizado pelo mantenedor em 2026-12-20.

Legenda: **FATO** (verificado no relatório ou no repositório), **INFERÊNCIA**, **HIPÓTESE**.

> **Natureza: estimativa descritiva no DEV-A, não confirmatória.** Não é resultado no
> TEST, não é acurácia geral do produto e não mede desempenho em português (o
> LLM-AggreFact é em inglês). Nada foi selecionado nem ajustado com estes dados.

## 1. Execução

| Item | Valor |
|---|---|
| Workflow | `phase1b-dev-served-path-factcg.yml`, run `50525928892`, disparo manual na `main` (`2dd02707`) |
| Aprovação | Environment `international-benchmark-maintainer-approval`, pelo mantenedor |
| Jobs | 33 de 33 com sucesso (plano, 31 partes, avaliação); nenhuma repetição |
| Código servido | árvore `src/ayorai_attractor` = `6b5cfdd19526bfb4a76ca9c804ad3118a0c335a2` (congelada) |
| Divisão DEV-A/DEV-B | `split_mapping_sha256` = `dedfaf3dde07720b8f88692668c8c14bedf02a48e9ad6e614a9fdbce48939f69` |
| Casos | 15.186 do DEV-A (11.512 da classe 1); 15.179 do DEV-B excluídos antes de qualquer requisição |
| Artefato | `served-path-factcg-deva` (só agregados; `instance_level_output_published = false`) |
| Integridade | `report_sha256` = `7013cfcc6a0fc3b6dc1555a590d6e796ada1ee7f9098223b318291eab38914ed`, conferido contra o JSON canônico |
| Braço F | `stance_detector.factcg/1(threshold=0.5;backend=0430e3509dbd28d2dff7a117c0eae25359ff3e80\|…)` |
| Braço R | `stance_detector.conservative/2(min_coverage=0.8;inner=stance_detector.rule/16)` |
| Braço C0 | cache oficial da run `46191173647`, limiar 0,5 |

**FATO.** Nenhuma requisição foi recusada pela API em nenhum braço ou dataset.

## 2. Comparação primária (regra fixada no pré-registro, §5)

| | BA macro | IC95 bilateral |
|---|---|---|
| R (regras) | 56,88% | 56,15 – 57,62 |
| F (FactCG servido) | 64,75% | 63,68 – 65,82 |
| **Δ = F − R** | **+7,87 pp** | **+6,70 – +9,03**; limite inferior unilateral de 95% = +6,91 |

**FATO.** O limite inferior unilateral de 95% de Δ é maior que zero: pela regra
pré-registrada, **F é superior a R** neste DEV-A.

Bootstrap pareado, estratificado por dataset, 10.000 réplicas, semente `20261218`.

## 3. Salvaguarda da dispensa lexical (§6)

| | R | F |
|---|---|---|
| Especificidade macro | 97,55% | 90,93% |
| Queda R − F | | 6,62 pp (IC95 5,29 – 8,02; limite inferior unilateral 5,51) |

**FATO.** O limite inferior da queda (5,51 pp) não passa de 10 pp: **não há alerta de
falso suporte** pela regra pré-registrada.

## 4. Resultados relatados, sem uso na regra

| Métrica (macro) | R | F | C0 |
|---|---|---|---|
| BA | 56,88% | 64,75% | 74,14% (IC95 72,76 – 75,57) |
| Sensibilidade | 16,22% | 38,57% | 73,94% |
| Especificidade | 97,55% | 90,93% | 74,35% |
| Abstenção | 77,66% | 53,42% | — |
| Falso suporte | 2,45% | 9,07% | 25,65% |
| Falso refutado (classe 1) | 11,10% | 9,23% | — |

**Custo do caminho servido em relação ao modelo isolado:** F − C0 = **−9,39 pp**
(IC95 −10,77 – −8,00).

**Vereditos emitidos** (15.186 casos):

| Veredito | R | F |
|---|---|---|
| `partially_supported` | 1.575 | 5.256 |
| `refuted` | 1.685 | 1.458 |
| `conflicting` | 132 | 359 |
| abstenção (`null`) | 11.794 | 8.113 |

**BA por dataset:**

| Dataset | n | R | F | C0 | F − R (pp) |
|---|---|---|---|---|---|
| AggreFact-CNN | 230 | 57,25 | 55,67 | 62,67 | −1,58 |
| AggreFact-XSum | 389 | 50,24 | 58,71 | 71,78 | +8,46 |
| ClaimVerify | 547 | 63,13 | 68,21 | 76,19 | +5,08 |
| ExpertQA | 1.887 | 50,31 | 53,81 | 56,11 | +3,50 |
| FactCheck-GPT | 765 | 57,41 | 69,81 | 71,56 | +12,40 |
| Lfqa | 1.015 | 66,24 | 74,19 | 86,05 | +7,95 |
| RAGTruth | 7.649 | 55,77 | 67,60 | 79,65 | +11,83 |
| Reveal | 827 | 66,12 | 86,58 | 90,51 | +20,47 |
| TofuEval-MediaS | 900 | 51,95 | 58,96 | 69,68 | +7,01 |
| TofuEval-MeetB | 802 | 53,41 | 61,80 | 76,32 | +8,40 |
| Wice | 175 | 53,88 | 56,90 | 75,05 | +3,02 |

As diferenças por dataset não têm intervalo e não sustentam conclusão por dataset.

**Custos no runner (CPU do GitHub Actions):**

| | R | F |
|---|---|---|
| Latência média por caso | 7,4 ms | 2,00 s |
| Maior mediana entre as partes | 9,4 ms | 3,01 s |
| Maior p95 entre as partes | 14,8 ms | 4,75 s |
| Carga do modelo (maior) | — | 6,4 s |

Memória de pico da maior parte: 2.984 MB (RSS do job, que executa os dois braços).

## 5. Desvios em relação ao pré-registro

- **FATO.** O §5 pede IC95 para BA, sensibilidade e especificidade dos três braços. O
  relatório traz IC95 só para a BA (R, F, C0), para Δ, para F − C0 e para a queda de
  especificidade. Sensibilidade e especificidade estão sem intervalo. A omissão não afeta
  a regra primária nem a salvaguarda, que têm intervalo.
- **FATO.** O §5 pede latência mediana e p95 por caso. O relatório traz a média por caso e
  o maior p50 e p95 entre as 31 partes, não os percentis do conjunto inteiro.
- Os dois desvios são de relato, não de análise. Não serão corrigidos com nova execução:
  o pré-registro permite uma única execução depois de produzido o relatório (§7).

## 6. Leitura

- **FATO.** No DEV-A, o FactCG servido reconhece mais afirmações sustentadas que as regras
  (sensibilidade de 16% para 39%) e abstém menos (de 78% para 53%), com BA maior em 10 dos
  11 datasets.
- **FATO.** O preço é mais falso suporte (de 2,5% para 9,1%) e menos especificidade (−6,6
  pp), dentro do limite pré-registrado.
- **FATO.** O caminho servido perde 9,4 pp de BA em relação ao FactCG isolado.
- **INFERÊNCIA.** Parte relevante da perda vem da forma como a API seleciona e agrega a
  evidência (no máximo 3 trechos de 600 caracteres escolhidos por sobreposição lexical,
  teto `partially_supported`, abstenção quando nenhum trecho decide), e não do modelo.
- **HIPÓTESE.** Trechos maiores, mais trechos ou outra seleção recuperariam parte da
  diferença para o C0. Testar isso é outra hipótese (§8 do pré-registro): exige
  pré-registro próprio e dados ainda não usados nessa comparação. Não pode ser medida de
  novo no DEV-A como se fosse nova.
- **INFERÊNCIA.** A latência de cerca de 2 s por afirmação em CPU torna o modo `factcg`
  adequado para auditoria em lote, não para resposta interativa sem GPU.

## 7. O que este resultado não muda

- O padrão continua `ATTRACTOR_STANCE_BACKEND=rules`. Ligar o FactCG por padrão exige
  decisão do mantenedor.
- Nenhum limiar, número ou tamanho de trecho, regra, Judge, Golden, RGC ou TEST foi
  alterado.
- O DEV-B e o TEST não foram lidos.
