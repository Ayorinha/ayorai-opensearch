# Pré-registro — FactCG Next, estudos N7 e N8 no DEV-A

**Estado:** PROPOSTA — aguarda decisão do mantenedor. Nada deste estudo foi executado
sobre dados do LLM-AggreFact.

Linha experimental FactCG Next (`docs/benchmarks/research3/FACTCG-NEXT.md`). Não altera
o FactCG oficial, seus limiares, os pré-registros do FactCG v2 e do H1, Judge, Golden,
RGC, TEST nem resultados registrados.

## 1. Natureza e limites

- **Seleção exploratória no DEV-A.** O DEV-A já foi lido pela avaliação do FactCG v2
  (run 46453469680), então nenhum resultado deste estudo é confirmatório.
- Uma candidata que se qualificar é apenas **indicada** para uma confirmação posterior em
  dados que nenhuma análise usou.
- O DEV-B só pode ser usado **uma vez**. O H1 proposto (`PREREG-FACTCG-R3-H1-DEVB.md`)
  disputa o mesmo DEV-B, e a escolha entre os dois é do mantenedor (ver
  `docs/benchmarks/research3/DECISOES-H1-D1.md`).
- **Origem das hipóteses (declarada):** um piloto externo em DocNLI (400 pares, dados
  públicos, fora do LLM-AggreFact). Os números do piloto estão no relatório de revisão,
  não neste repositório. O piloto não usou DEV, DEV-B nem TEST.

## 2. Hipóteses

- **N7 (combinação fixa):** a candidata N7 tem BA macro maior que o C0 no DEV-A. A N7 é a
  média não ponderada dos logits de três verificadores de famílias de treino diferentes:
  - FactCG oficial;
  - MiniCheck-DeBERTa, no protocolo fixado do projeto;
  - DeBERTa-NLI (suporte).
- **N8 (contexto longo):** a candidata N8 tem BA macro maior que o C0 no DEV-A. A N8 é o
  ModernBERT-NLI, com contexto de 2.048 tokens e janelas de até 1.800 tokens por
  afirmação.

## 3. Candidatas (funções fixas, nada ajustado)

| ID | Escore | Fonte |
|---|---|---|
| C0 (controle) | FactCG oficial | Cache cifrado de escores oficiais da run 46191173647 (retenção até 2026-12-29) |
| N7 | σ((logit FactCG + logit MiniCheck + logit DeBERTa-NLI) / 3), logits com probabilidades limitadas a [1e-6, 1 − 1e-6] | FactCG e MiniCheck do mesmo cache; DeBERTa-NLI de nova inferência |
| N8 | Suporte do ModernBERT-NLI (máximo de P(entailment) entre janelas) | Nova inferência |

**Modelos:**

| Modelo | Repositório | Revisão |
|---|---|---|
| DeBERTa-NLI | `MoritzLaurer/DeBERTa-v3-large-mnli-fever-anli-ling-wanli` | `b3546ea6b0346eb6f8d5d68b13c7dc6d0376b3d7` (MIT) |
| ModernBERT-NLI | `tasksource/ModernBERT-large-nli` | `ca476cb923a8637073d4ceb0f19f7fc236e260d4` (Apache-2.0) |

**Adaptador:** `factcg_next_scorers.NliVerifier`, com as correções F1 e F2 ativas e
`trust_remote_code=False`, no commit fixado na aprovação.

**Referências não testadas:**
- A C10 (janelas de 1.000 palavras) é comparada só de forma descritiva, pelo valor do
  relatório DEV-A do v2 (mesmos casos, mesmo protocolo). Os escores por janela da C10
  expiram em 2026-12-06, então não haverá comparação pareada com ela.
- Nenhuma outra candidata é avaliada neste estudo.

## 4. Dados, partição e controles contra vazamento

1. **Somente DEV-A:** a divisão fixa do Calibration V2 (`split_dev_a_b`), com o hash da
   divisão igual ao do relatório do v2.
2. **A inferência dos novos modelos roda apenas sobre casos do DEV-A,** selecionados antes
   da inferência, então nenhum escore do DEV-B é calculado. O avaliador recusa qualquer
   caso do DEV-B na entrada (`factcg_next_dev_eval.dev_a_only`).
3. **Rótulos:** o cache cifrado de rótulos é decifrado só no job protegido. Os rótulos do
   DEV-B não influenciam o relatório (teste
   `test_dev_b_labels_cannot_influence_the_report`).
4. **Nenhum treino, ajuste de pesos ou escolha de hiperparâmetro no DEV-A.** Os pesos da
   N7 são iguais e fixos.
5. **TEST não é lido.** Nenhum dado sintético é usado.
6. **Verificação de contaminação (N0), feita antes de decifrar os rótulos:**
   - mede a sobreposição de 13-gramas entre os documentos únicos do DEV-A de cada
     dataset e as premissas do DocNLI de treino (`tasksource/doc-nli`, revisão
     `9b32389b6e21e232b8114f259f762f91fb486aff`, quatro arquivos com SHA-256 fixado), que
     está no treino do ModernBERT-NLI;
   - usa `factcg_next_contamination.overlap_by_stream`: todos os 13-gramas do DEV-A são
     indexados, e um a cada 10 do treino é consultado. Isso detecta documentos copiados,
     mas pode perder sobreposições curtas e isoladas;
   - a saída é só agregada: o percentual de documentos sinalizados é relatado por dataset;
   - nenhum caso é excluído, porque excluir casos difíceis é proibido; a sobreposição é
     apenas uma ressalva de interpretação.

## 5. Desfecho primário e regra de decisão (fixados antes de qualquer escore novo)

**Desfecho primário:** BA macro (média dos 11 datasets) com limiares por dataset da regra
da Camada 1 do Calibration V2, em validação cruzada de 5 dobras. É o mesmo protocolo do
C0 no v2.

**Comparações:** N7 contra C0 e N8 contra C0 (duas), com bootstrap pareado estratificado
por dataset, 10.000 réplicas e semente 20261204.

Uma candidata **se qualifica** se, e somente se:
1. o ganho observado de BA macro for de pelo menos 0,5 ponto;
2. o p unilateral do bootstrap, ajustado por Holm nas duas comparações, for no máximo
   0,05;
3. nenhum dataset perder mais de 3 pontos de BA.

Se as duas se qualificarem, ambas são relatadas. A escolha de uma única candidata para a
confirmação é uma decisão separada do mantenedor, tomada antes de qualquer dado novo.

## 6. Resultados relatados, sem uso na decisão

- **Limiar único para todos os datasets (cenário implantável).** Os limiares por dataset
  pressupõem que o dataset é conhecido (auditoria, item A2).
- **AUROC macro**, que não depende de limiar.
- Acurácia, precisão, recall e F1 por classe, F1 macro, matriz de erros por dataset e
  ECE, Brier e log-loss das probabilidades IVAP com validação cruzada.
- **IC95 do ganho com limiares fixos.** Ele não inclui a variância da estimação do
  limiar e, portanto, subestima a incerteza (auditoria, item A1). Por isso a decisão usa
  o p ajustado e as condições 1 e 3, e o relatório traz também o AUROC.
- Latência, memória e janelas por caso de cada modelo novo.

## 7. Poder e interpretação

- Os escores do DEV-A do C0 já são conhecidos, então o erro padrão do ganho pode ser
  estimado. Esse cálculo está no relatório de revisão, não neste documento.
- Um resultado não qualificado **não** mostra equivalência com o C0.
- Um resultado qualificado é uma hipótese para confirmação, não uma melhoria demonstrada.
- Ganhos no DEV-A tendem a superestimar o efeito real, por causa do erro de magnitude
  após a seleção.

## 8. Execução

1. **Workflow** `.github/workflows/phase1b-dev-factcg-next-n7n8.yml`, só por dispatch
   manual em `main`, atrás do Environment `international-benchmark-maintainer-approval`:
   - **plan:** a mesma construção do DEV, o mesmo manifesto e a mesma separação de rótulos
     do v2;
   - **shard (31 jobs):** `factcg_next_shard.py` pontua só os casos do DEV-A de cada
     shard. O DEV-B é excluído antes da inferência, e os shards nunca recebem a chave dos
     rótulos;
   - **evaluate:**
     - download sequencial (`run_artifacts.py`);
     - N0 antes de decifrar os rótulos;
     - `factcg_next_dev_eval.py`, que junta os escores com os escores oficiais do FactCG e
       do MiniCheck da run 46191173647, verifica a cobertura e recusa casos do DEV-B.
2. **O workflow e a avaliação recusam rodar** se a linha de estado deste documento não for
   a de aprovado.
3. **Ordem dos gates:**
   - aprovação deste pré-registro, por commit que troca a linha de estado;
   - merge;
   - dispatch com `baseline_run_id=46191173647`;
   - aprovação no Environment.
4. Nenhum resultado é publicado sem autorização do mantenedor.

## 9. O que este estudo não autoriza

- Não troca o modelo oficial.
- Não lê DEV-B nem TEST.
- Não ajusta pesos, limiares ou candidatas depois de ver resultados.
- Não permite repetir o estudo com outra candidata e apresentar só a melhor (as duas
  comparações são as únicas).
