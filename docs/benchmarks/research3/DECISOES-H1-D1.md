# Decisões pendentes — H1 (DEV-B) e D1 (DEV-A)

Data: 2026-12-01. Documento de decisão para o mantenedor. Nenhum número do DEV-A, DEV-B
ou TEST aparece aqui. As estimativas de poder, que dependem do DEV-A, estão no relatório
de revisão.

## 1. Situação

- **FATO:** a seleção DEV-A do FactCG v2 não indicou candidata. O DEV-B nunca foi lido.
- **FATO:** os escores por janela cifrados da run 46274781419, que o H1 e o D1 reutilizam,
  expiram em **2026-12-06 14:51 UTC**. Os rótulos cifrados, o cache de escores oficiais e
  o relatório DEV-A ficam disponíveis até 29 e 30 de dezembro.
- **FATO:** o código dos dois estudos está na PR #664, em rascunho, sem merge. Nada foi
  executado.
- **FATO:** o gate de aprovação do H1 tinha um defeito que aceitaria o pré-registro em
  PROPOSTA. Ele foi corrigido nesta PR (`AUDITORIA-FACTCG-NEXT-2026-12-01.md`, C1). O
  merge sem essa correção não deve ocorrer.

## 2. D1 — estudo de desenvolvimento no DEV-A

| Item | Conteúdo |
|---|---|
| O que é | 8 regras fixas de agregação de janelas, 2 políticas de limiar (por dataset e único), calibração e abstenção do controle |
| Dados | Só DEV-A; não gasta o DEV-B |
| Natureza | Exploratória; não seleciona nem confirma |
| Workflow | `.github/workflows/phase1b-dev-factcg-r3-d1.yml` |
| Custo | 1 job protegido, sem inferência; download sequencial de 251 artefatos |
| Prazo | Antes de 2026-12-06 14:51 UTC (depois disso exige refazer a inferência) |
| Pré-registro | Não é exigido (desenvolvimento). As regras estão fixadas no código (`factcg_r3_dev.RULES`) |

**Autorizações necessárias, em ordem:**
1. Merge da PR #664, ou de uma PR só com o D1, se o mantenedor preferir dividir.
2. Dispatch com `v2_run_id=46274781419` e `baseline_run_id=46191173647`.
3. Aprovação no Environment `international-benchmark-maintainer-approval`.

## 3. H1 — teste confirmatório único (C10 contra C0 no DEV-B)

| Item | Conteúdo |
|---|---|
| O que é | Um teste da C10 contra o C0 no DEV-B, com parâmetros ajustados só no DEV-A |
| Consequência | **Gasta o DEV-B.** Nenhuma outra hipótese, inclusive N7/N8, poderá ser confirmada no DEV-B depois |
| Pré-registro | `docs/benchmarks/PREREG-FACTCG-R3-H1-DEVB.md` (PROPOSTA) |
| Workflow | `.github/workflows/phase1b-dev-factcg-r3-h1.yml` |
| Prazo | Antes de 2026-12-06 14:51 UTC, ou refazendo a inferência da leitura de 1.000 palavras e da oficial no DEV inteiro (custo de uma rodada protegida completa) |

**Autorizações necessárias, em ordem:**
1. Merge do código, com a correção do gate.
2. Commit do mantenedor trocando a linha de estado do pré-registro por
   "APROVADO pelo mantenedor em AAAA-MM-DD" (com o prefixo `**Estado:**`).
3. Dispatch com `v2_run_id=46274781419`, `eval_run_id=46453469680` e
   `baseline_run_id=46191173647`.
4. Aprovação no Environment.

## 4. A decisão estratégica: qual hipótese recebe o DEV-B

O DEV-B confirma **uma** hipótese. Hoje há três candidatas:

| Opção | A favor | Contra |
|---|---|---|
| H1 agora (C10) | Infraestrutura pronta; custo baixo antes de 6/12 | Ganho esperado pequeno e poder moderado (ver relatório de revisão); gasta o DEV-B antes de o N7/N8 existir |
| Guardar o DEV-B para o N7 ou N8 | Hipóteses com mais sinal no piloto externo (combinação de verificadores, contexto longo) | Exige primeiro o workflow de inferência protegida e a seleção no DEV-A; a confirmação no DEV-B exige inferência nova no DEV-B (possível depois de 6/12, porque os dados continuam no Hugging Face fixado) |
| Não usar o DEV-B agora | Preserva a opção | Nenhuma confirmação no curto prazo |

**Recomendação técnica (opinião, não decisão):**
1. Rodar o **D1** antes de 6/12. É barato, só usa o DEV-A, não gasta o DEV-B e informa
   as próximas hipóteses.
2. **Adiar o H1** e decidir o uso do DEV-B depois do N7/N8 no DEV-A.
   - O prazo de 6/12 afeta só o custo do H1, não a possibilidade de fazê-lo depois.
   - O DEV-B continua intocado, e a inferência pode ser refeita.

## 5. Pendências que não dependem de decisão científica

- Remover o rodapé de ferramenta da descrição da PR #664 (só o mantenedor consegue).
- Decidir se a PR #664 deve ser dividida.
- Preservar fora do contêiner o pacote do piloto externo
  (`factcg-next-benchmarks-2026-11-30.tar.gz`, SHA-256
  `02304a51f14e7196ffd514e1baa9f8773e525cf4699dcc3dff207e7ca658a1bc`).
