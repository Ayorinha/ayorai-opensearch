# Pré-registro — caminho servido do `/v1/check` com FactCG, no DEV-A

**Estado:** PROPOSTO, aguardando aprovação do mantenedor. Nada foi executado.

Preparação autorizada pelo mantenedor em 2026-12-18 (ADR-015 §7, item 3; DEC-039). A
execução depende de nova aprovação deste texto. Não altera o FactCG oficial, seus
limiares, o protocolo `factcg-deberta-official`, os pré-registros anteriores, Judge,
Golden, RGC, TEST nem resultados registrados.

Legenda: **FATO** (verificado no repositório), **INFERÊNCIA**, **HIPÓTESE**.

## 1. Pergunta e natureza

- **Pergunta:** qual é o desempenho do caminho que a API realmente serve — seleção de
  trechos, regras de contradição, FactCG como classificador auxiliar e Judge do ADR-002 —
  e quanto ele difere do caminho por regras e do FactCG isolado?
- **FATO.** Os 75,62% de BA macro do FactCG no TEST (ADR-014) medem o modelo **isolado**,
  sobre o documento inteiro em janelas de 550 palavras. O `/v1/check` usa no máximo 3
  trechos de até 600 caracteres, escolhidos por sobreposição lexical (ADR-015 §1).
- **Natureza: estimativa descritiva no DEV-A, não confirmatória.**
  - O DEV-A já foi lido por estudos anteriores do FactCG (v2, N7/N8). Este estudo não
    escolhe candidata, não ajusta limiar nem parâmetro; por isso a reutilização não
    introduz viés de seleção, mas o resultado continua sendo de DEV.
  - O DEV-B não é lido (já usado pelo H1). O TEST não é lido.
  - Nenhum resultado deste estudo pode ser apresentado como resultado no TEST nem como
    acurácia geral do produto.

## 2. Braços (todos fixos antes da execução)

| Braço | O que é | Como é obtido |
|---|---|---|
| **R** (controle) | Caminho servido com `ATTRACTOR_STANCE_BACKEND=rules` (padrão) | Chamada em processo ao `/v1/check` do código no SHA congelado |
| **F** (tratamento) | Caminho servido com `ATTRACTOR_STANCE_BACKEND=factcg` | Mesma chamada; modelo na revisão `0430e3509dbd28d2dff7a117c0eae25359ff3e80`, arquivos conferidos pelo SHA-256 fixado |
| **C0** (referência) | FactCG isolado, protocolo oficial, limiar fixo 0,5 | Cache cifrado de escores oficiais da run `46191173647` (sem nova inferência; retenção até 2026-12-29) |

- Nenhum limiar, número de trechos, tamanho de trecho ou regra é alterado. Valem os
  valores do código congelado: `TOP_K_PASSAGES = 3`, `MAX_PASSAGE_CHARS = 600`,
  `MIN_SUPPORT_COVERAGE = 0.8` (só no braço R), limiar FactCG 0,5.
- **Entrada por caso:** `claims = [afirmação]`, `documents = [{id, text}]`, sem `url`
  (proveniência `client_supplied`). Com um único documento, o teto do veredito é
  `partially_supported` (ADR-002 §3), igual para R e F.
- A chamada passa pela aplicação ASGI em processo (validação, composição e Judge), sem
  rede e sem autenticação externa. O código e a configuração são os da imagem
  `docker/Dockerfile.factcg` no SHA congelado.

## 3. Dados

- LLM-AggreFact, DEV fixado da Phase 1b (revisão do dataset e manifesto
  `phase1b-dev-manifest-v3`, com a resolução de identidades da DEC-034).
- Partição: DEV-A da divisão fixa `split_dev_a_b` (Calibration V2). O hash da divisão
  deve ser igual ao registrado nos relatórios anteriores do DEV-A; se não for, a execução
  para sem ler rótulos.
- **FATO.** O DEV-A tem 15.186 casos em 11 datasets (relatório `error-analysis-v1`).
- Rótulos e textos ficam cifrados durante toda a execução, como nas runs anteriores da
  Phase 1b. Nenhum texto, rótulo ou resultado por caso sai do runner.

## 4. Mapeamento do veredito para a classe binária (fixado agora)

| Saída do `/v1/check` | Classe prevista |
|---|---|
| `verified`, `supported`, `partially_supported` | 1 (sustentada) |
| `refuted`, `conflicting`, abstenção (`verdict = null`) | 0 (não sustentada) |
| Requisição recusada pela API (422, 413, outra) | 0, contada à parte |

O C0 usa a regra oficial: escore ≥ 0,5 → 1.

## 5. Métricas e análise

- **Métrica primária:** acurácia balanceada (BA) macro, média simples dos 11 datasets,
  com o mapeamento da seção 4.
- **Comparação primária (única):** Δ = BA(F) − BA(R), no mesmo conjunto de casos.
- **Intervalos:** bootstrap pareado, estratificado por dataset, 10.000 réplicas, semente
  `20261218`.
- **Regra de leitura (fixada antes da execução):**
  - **F superior a R** se o limite inferior unilateral de 95% de Δ for maior que zero;
  - **sem evidência de superioridade** em qualquer outro caso.

  Há uma única comparação primária, sem correção de multiplicidade.
- **Resultados relatados, sem uso na regra:**
  - BA, sensibilidade (recall da classe 1) e especificidade de R, F e C0, com IC95;
  - diferença F − C0 (o custo do caminho servido em relação ao modelo isolado), com IC95;
  - BA por dataset de R, F e C0 e as diferenças F − R por dataset;
  - taxa de abstenção de R e F;
  - taxa de `refuted` em casos de classe 1 (falso refutado) e de classe 1 prevista em
    casos de classe 0 (falso suporte), em R e F;
  - número de requisições recusadas pela API, por dataset;
  - latência por caso (mediana e p95) e memória de pico do braço F no runner.

## 6. Salvaguarda da dispensa lexical (ADR-015 §7, item 1)

A dispensa da cobertura lexical no modo `factcg` foi aceita como experimental. O estudo
relata a **especificidade de F menos a de R**, com IC95. Se o limite inferior dessa queda
for maior que 10 pontos, o relatório marca **alerta de falso suporte** para revisão do
mantenedor. O alerta não muda nenhuma regra automaticamente; qualquer mudança exige nova
decisão e novo pré-registro.

## 7. Execução e restrições

- **Implementação:** script e workflow próprios, entregues em PR separada depois da
  aprovação deste texto, com testes que provam: leitura só do DEV-A; recusa sem a linha
  de aprovação; nenhum texto, rótulo ou resultado por caso nos artefatos.
- **Workflow:** só por dispatch manual em `main`, atrás do Environment
  `international-benchmark-maintainer-approval`. Recusa rodar:
  - sem a linha de aprovação do mantenedor neste documento;
  - se o código do caminho servido (`verification/`, `api/`) ou os arquivos do modelo
    tiverem mudado desde o SHA congelado;
  - se o estudo já tiver sido concluído com sucesso.
- **Uma execução.** Uma falha técnica antes de qualquer agregação pode ser repetida; depois
  de produzir o relatório, não.
- **Prazo:** o braço C0 depende do cache da run `46191173647`, que expira em 2026-12-29.
  Depois disso, o C0 exige nova inferência pelo protocolo oficial (estimativa: dezenas de
  horas de CPU, divididas em partes).
- **Custo do braço F (INFERÊNCIA):** até 3 pares afirmação–trecho por caso, cerca de 45 mil
  pares curtos; algumas horas de CPU, divididas em partes.
- **Saída:** só agregados (`served-path-factcg-deva`, retenção de 90 dias). Nada é
  publicado sem autorização do mantenedor.

## 8. O que este estudo não autoriza

- Não liga o FactCG por padrão nem muda limiares, número ou tamanho de trechos.
- Não permite ajustar nada com base no resultado e repetir no DEV-A como se fosse novo.
  Qualquer ajuste é outra hipótese, para dados ainda não usados.
- Não autoriza leitura do DEV-B ou do TEST.
- Não autoriza afirmar acurácia em português: o LLM-AggreFact é em inglês.

## 9. Aprovação

A aprovação é feita pelo mantenedor, trocando a linha de estado por
`**Estado:** APROVADO pelo mantenedor em AAAA-MM-DD.` em um commit próprio, antes de
qualquer execução.
