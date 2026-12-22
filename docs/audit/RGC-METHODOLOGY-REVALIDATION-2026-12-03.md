# Revalidação metodológica e operacional — RGC PT-BR

Revisão por ferramenta automatizada, publicada pelo mantenedor.

**Data da consulta:** 2026-12-03  
**Base observada:** `main` @ `463d551d8bfb937ab5e27c68878bb3275edd783e`  
**Natureza:** revisão documental/estática e registro de estado GitHub. Não é revisão humana independente, validação científica, validação externa, aprovação de emenda ou autorização de execução.

## 1. Escopo e preservação

Esta revalidação continua a linhagem documental da PR #643 e não reinicia a revisão histórica da #269. Foram consultados os refs do repositório, PRs, comentários/reviews, workflows associados aos SHAs e documentos normativos RGC em `main`.

Não foram abertos casos, rótulos, anotações humanas, partições DEV/oculta ou corpus privado. Não foram executados o piloto, o ATTRACTOR/Judge sobre casos do piloto, o runner RGC ou qualquer workflow RGC. Não foram alterados Judge, Golden, manifests, hashes, corpus, pré-registro, protocolo ou decisões aprovadas.

## 2. Estado GitHub confirmado

### Main

- `main`: `463d551d8bfb937ab5e27c68878bb3275edd783e`.
- Commit: integração da PR #677, em 2026-12-03.
- Workflows de push consultados nesse SHA: CI [47220136175](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/47220136175), Security [47220136147](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/47220136147) e CodeQL [47220136073](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/47220136073): os três concluíram com `success`.
- O commit #677 tem como pai `caabaa0499e70571bc7c77481d6659a0d7f99ec2`. Seu escopo é a correção operacional FactCG Next/N0 e o workflow de recuperação de uma execução DEV-A existente; não altera documentos RGC.

### PR #269

- [PR #269](https://github.com/Ayorinha/ayorai-opensearch/pull/269): fechada sem merge; head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`.
- Três comentários de conversa; nenhum review submetido; nenhuma thread inline.
- Os sete workflows associados ao head consultados nesta revalidação concluíram com `success`: CI, Golden r2 Migration, Dependency Review, Security, CodeQL, API Contract Guard e Schemathesis Full API Contract.
- O histórico de check-runs do head continua registrado como 19 `success`, 1 `skipped` (`rgc-design-simulation`) e zero falhas.
- O comentário final confirma que a #269 foi substituída pela #272; a linhagem #272 → #273 foi concluída. A revisão de outubro não deve ser reiniciada.

### PR #643 — continuidade documental

- [PR #643](https://github.com/Ayorinha/ayorai-opensearch/pull/643): aberta, Draft, sem merge.
- Head atual: `aa988cea5d6aa5103622517ef225d1c25f61835e`; branch `docs/rgc-methodology-recheck-2026-11-25`.
- Comparação com a main atual: 14 commits à frente e 3 atrás; merge-base `194e1ef26a5d800949d527a18edb1b454b675bba`. O diff da PR continua limitado a documentação: STATUS, relatório de auditoria e proposta não normativa.
- Sete workflows associados ao head atual concluíram com `success`: CI [46794014087](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794014087), Golden r2 Migration [46794013892](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794013892), Dependency Review [46794013992](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794013992), CodeQL [46794013976](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794013976), Security [46794013910](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794013910), API Contract Guard [46794013952](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794013952) e Schemathesis [46794014082](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46794014082).
- Nenhuma review submetida e nenhuma thread inline. Os checks são evidência de engenharia no SHA exato, não validação metodológica ou científica.

### PRs FactCG Next

- [PR #670](https://github.com/Ayorinha/ayorai-opensearch/pull/670) permanece aberta em Draft, head `7d8ca5c1e40679a675c678692fe2bfce0813369c`. Os sete workflows associados a esse head também concluíram com `success`. Há uma review `COMMENTED`, não `APPROVED`.
- [PR #677](https://github.com/Ayorinha/ayorai-opensearch/pull/677) foi integrada em `main`, commit `463d551d8bfb937ab5e27c68878bb3275edd783e`. A alteração corrige a execução de N0 como script, fortalece testes de CLI e adiciona um workflow manual de avaliação de uma execução N7/N8 DEV-A já concluída.
- A PR #677 adiciona uma rota de recuperação para o run [46628170648](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46628170648), cujo plano e 31 shards DEV-A concluíram, mas cujo job de avaliação falhou antes das métricas. O novo workflow exige pré-registro aprovado, verifica a identidade do código e usa o Environment `international-benchmark-maintainer-approval`; avalia uma execução uma única vez, sem nova inferência, DEV-B ou TEST.
- O workflow de recuperação não foi disparado nesta revisão. A #670 permanece aberta; sua eventual manutenção/fechamento é decisão separada do mantenedor, pois a #677 já integrou a correção operacional em main.

## 3. Rechecagem estática dos documentos RGC em main

Foram lidos os documentos diretamente no SHA atual da main:

| Documento | Blob SHA | Estado observado |
|---|---|---|
| `PREREGISTRATION-RGC-v1.md` | `af2c16f2bc0c12583fa5ff50f4135ad5a8bbaa86` | [PROPOSTO], Emendas 1–11; sem Emenda 12 |
| `PROTOCOL-GOLDEN-V1.md` | `574c3f92c55c09e4cb93bbd93448b258898a5d7b` | Emenda 10; ainda não congelado |
| `AMENDMENT-PROPOSAL-2026-11-21-DEC-022.md` | `b7d0c9c5532839a649318e333424c412787c05f8` | Proposta não normativa das Emendas 11/12 no protocolo e Emenda 12 no pré-registro |
| `PROTOCOL-FREEZE.json` | — | Não existe na main consultada (404) |

### Consistência metodológica

1. **Baseline:** DEC-014 mantém Baseline B como primária, derivada exclusivamente dos rótulos humanos da partição pública de desenvolvimento; Baseline A é descritiva. A Emenda 6 no pré-registro registra a interpretação vigente sem apagar a redação histórica.
2. **H1:** DEC-021/DEC-027 e a Emenda 11 do pré-registro definem sign-flip bilateral por componente como teste primário; enumeração para K ≤ 20 e Monte Carlo RGC-PRNG-1 para K > 20. McNemar e Obuchowski permanecem análises de sensibilidade. H1 pertence exclusivamente à partição oculta.
3. **D7:** o inventário deve atingir K ≥ 6 antes dos vereditos. A validação do arquivo recebido não demonstra que o universo de casos elegíveis está completo; isso depende de proveniência e atestação humana.
4. **Kappa:** DEC-022 define IC por bootstrap de componente; pares em que qualquer anotador usa RULE_GAP são excluídos antes do agrupamento elegível. A proposta de Emenda 12 explicita K_kappa como o número de componentes com pelo menos um par elegível após a exclusão.
5. **Limite normativo de K_kappa:** a definição explícita de K_kappa não aparece na redação original da DEC-022. A proposta reconhece que se trata de clarificação nova, embora coincida com o comportamento implementado e coberto por teste. Continua dependente de decisão explícita do mantenedor; não deve ser tratada como já aprovada.
6. **Notação:** K_D7, K_H1, K_kappa e K′_H1 representam quantidades de estágios diferentes e não devem ser intercambiadas. Essa distinção pode ser usada em material explicativo não normativo.
7. **Estado do piloto:** o protocolo traz a expressão “em revisão pós-piloto”, mas o próprio pré-registro mantém o Piloto 02 como gate humano pendente. A expressão merece esclarecimento editorial futuro; não a alterei nem inferi que o piloto ocorreu.
8. **Amostra:** 300 casos é meta orientativa, não quota. Não se deve criar casos para preencher classes, componentes ou tamanho de amostra.
9. **IC da balanced accuracy:** a regra documentada considera as classes presentes em cada réplica. A variação do suporte por classe é uma ressalva interpretativa; não é autorização para mudar estimador ou gate.

A leitura estática não identificou uma nova divergência de implementação que justificasse alteração automática. Isso não equivale a auditoria independente do método ou da implementação.

## 4. Bloqueios humanos preservados

Continuam pendentes e não foram supridos por CI:

- Piloto 02 humano, privado, sem IA e sem execução do sistema.
- Segunda anotação independente por outra pessoa.
- Revisão e adjudicação humanas das divergências.
- Revisão independente F-01.
- Proveniência, vigência e retificações das fontes.
- Atestação de completude do inventário D7.
- Evidência de isolamento da partição oculta.
- Decisão explícita sobre a definição de K_kappa na Emenda 12.
- Autorização específica para inserir as emendas nos documentos protegidos.
- Decisão separada de congelamento e eventual autorização de execução confirmatória.

## 5. Ações desta revalidação

- Registrado o estado atual da main, PR #269, PR #643, PR #670 e PR #677.
- Reconfirmados os estados dos documentos RGC e a ausência do manifesto de congelamento.
- Nenhum código, documento normativo protegido, decisão aprovada, Judge, Golden, manifest, hash, caso, rótulo, anotação ou corpus foi alterado.
- Nenhum teste local, runner RGC, Judge/ATTRACTOR sobre casos reais, piloto ou workflow RGC foi executado.
- Nenhuma avaliação N7/N8 foi disparada.
- Nenhuma PR foi aprovada, mesclada ou retirada de Draft nesta revisão.

**Conclusão:** a revisão documental pode continuar sem reiniciar a #269. O RGC permanece **[PROPOSTO]**, não congelado e sem autorização de execução confirmatória. Checks verdes confirmam apenas os workflows de engenharia nos SHAs consultados; não demonstram validade dos rótulos, independência de anotadores, desempenho RGC ou validação externa.
