# Revisão metodológica de continuidade — benchmark RGC PT-BR (2026-11-25)

Revisão por ferramenta automatizada, publicada pelo mantenedor.

**Data do retrato:** 2026-11-25  
**Base Git:** `main` @ `3932d171fa5b4554684ec247555d3eaa8081e568`  
**Natureza:** revisão documental e estática de consistência entre decisões, pré-registro, protocolo, estatísticas, especificação do executor, implementação e testes sintéticos. Não é revisão humana independente, parecer jurídico, validação institucional, resultado experimental nem aprovação de congelamento.

## 1. Escopo e salvaguardas

Esta revisão retoma a linhagem já concluída da PR #269; não reinicia seus trabalhos. O objetivo é registrar o estado posterior às decisões DEC-021 a DEC-027 e às implementações integradas até `rgc-eval/0.14.0`.

Foram consultados metadados GitHub, documentos normativos e de apoio, especificação do executor, código e testes automatizados. A ficha consultada do Piloto 02 é o template público em branco. Não foram abertos arquivos de casos reais, anotações humanas, partições DEV/oculta ou conteúdo do corpus capturado.

Não foram executados testes locais, workflows de avaliação/benchmark, o Judge, o ATTRACTOR ou qualquer comando do executor. A CI padrão da PR é acionada automaticamente e seus checks são acompanhados separadamente. Nenhum caso foi criado, visto, completado ou rotulado; nenhuma anotação foi processada; nenhum K, kappa, intervalo, p-valor ou métrica real foi calculado.

Permanecem fora do escopo: alterações em Judge, Golden, manifests, hashes, fontes capturadas, pré-registro, protocolo normativo, decisões aprovadas e dados científicos; execução do sistema sobre o piloto ou benchmark; aprovação ou congelamento do protocolo.

## 2. Estado Git confirmado e linhagem

### `main`

- `main` está protegida e aponta para `3932d171fa5b4554684ec247555d3eaa8081e568`, commit de 2026-11-22 que integrou a PR #634 (P2).
- O ruleset `Protecao-main-ATTRACTOR` (ID `24996139`) foi consultado diretamente e está `active` no branch padrão. Exige PR, bloqueia deleção e non-fast-forward e exige os checks `test (3.11)`, `test (3.12)`, `test (3.13)`, `golden-regression`, `judge-regression` e `security`. A regra registra zero aprovações obrigatórias (configuração deliberada para o mantenedor único) e `current_user_can_bypass=never`, sem atores de bypass.
- Os 18 check runs associados a esse SHA estão concluídos: **18 success, 0 skipped, 0 falhas**. Isso é evidência de CI de engenharia, não validação científica RGC.
- A página atual de `docs/STATUS.md` ainda identifica a base anterior `a91da0f`. A PR #642, em Draft, atualiza o status para P3/A1 e não é uma continuação da revisão metodológica RGC; este documento não altera aquele arquivo.

### PR #269 e substituições

- [PR #269](https://github.com/Ayorinha/ayorai-opensearch/pull/269): fechada em 2026-10-19, **sem merge**, ainda registrada como Draft. Head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`; base histórica `71e682c97bb12788ef95e799d889a2454bfdd0eb`.
- O diff da #269 tinha dois arquivos: `docs/ARCHITECTURE.md` (alteração incidental) e `docs/eval/METHODOLOGY-REVIEW-RGC-PTBR-2026-10-18.md`. A conversa tem três comentários do mantenedor; não há reviews submetidas nem threads inline.
- No head da #269, os 20 check runs terminaram: **19 success e 1 skipped** (`rgc-design-simulation`); nenhum falhou. O endpoint legado de commit statuses não tinha registros, o que não invalida os check runs.
- A #269 foi substituída pela [#272](https://github.com/Ayorinha/ayorai-opensearch/pull/272), também fechada sem merge, e depois pela [#273](https://github.com/Ayorinha/ayorai-opensearch/pull/273). A #273 foi mesclada em 2026-10-20; o merge commit [`5719db4`](https://github.com/Ayorinha/ayorai-opensearch/commit/5719db48fc82c726671af7c9c7f7ef386d161edb) alterou somente `docs/eval/METHODOLOGY-REVIEW-RGC-PTBR-2026-10-18.md`. Seus checks foram 19 success e 1 skipped. A revisão inicial está, portanto, preservada e concluída.

### Continuidade metodológica já integrada

- [#491](https://github.com/Ayorinha/ayorai-opensearch/pull/491), merge commit [`f8d4648`](https://github.com/Ayorinha/ayorai-opensearch/commit/f8d464841fc75dee68bb39217379a5d8550d1f71): adicionou a revisão de continuidade de 2026-11-07 e atualizou `STATISTICS.md`. O head teve 20/20 checks success. A review registrada foi COMMENTED, não APPROVED; não substitui F-01 nem revisão humana independente.
- [#598](https://github.com/Ayorinha/ayorai-opensearch/pull/598), merge commit `8b24ae8`: corrigiu o changelog da linha RGC e removeu de `STATISTICS.md` uma nota de estado já superada.
- [#600](https://github.com/Ayorinha/ayorai-opensearch/pull/600), merge commit `870ad5f`: implementou o IC de Cohen's kappa por componente (DEC-022), preservando o bootstrap por caso como sensibilidade.
- [#605](https://github.com/Ayorinha/ayorai-opensearch/pull/605), merge commit `221f82e`: tratou os dois comentários não bloqueantes da revisão da #600, ampliou o arquivo não normativo `AMENDMENT-PROPOSAL-2026-11-21-DEC-022.md` com o texto integral proposto para a Emenda 12 e acrescentou um teste para componente composto inteiramente por pares `RULE_GAP`. **Não alterou** `PROTOCOL-GOLDEN-V1.md` nem `PREREGISTRATION-RGC-v1.md`; a definição de K na proposta continua sendo redação nova que requer confirmação explícita do mantenedor.
- [#609](https://github.com/Ayorinha/ayorai-opensearch/pull/609), merge commit `50ed1ce`: avançou o executor para `rgc-eval/0.14.0` e exclui da adjudicação trechos que o corpus marcar explicitamente como superados por retificação.
- [#610](https://github.com/Ayorinha/ayorai-opensearch/pull/610), merge commit `7ab841d`: alinhou o guia de anotação à Emenda 4 e saneou caminhos internos nos relatórios F1.2.

As alterações acima já estão na linhagem de `main`; não devem ser repetidas. As PRs abertas #635 e #636 são do trabalho P3/A1 de isolamento/integridade de artefatos DEV, não da avaliação RGC PT-BR.

## 3. Coerência entre decisões, documentos e implementação

| Tema | Regra vigente | Evidência estática encontrada | Avaliação |
|---|---|---|---|
| Baseline | DEC-014: B deriva somente dos rótulos humanos da partição pública de desenvolvimento; A é descritiva/oráculo na partição avaliada. | `rgc_eval.py` deriva B dos rótulos de desenvolvimento e não usa A para H1. | Coerente no código e na Emenda 6; a redação original do pré-registro permanece como histórico e deve ser lida com as emendas. |
| Partição confirmatória | DEC-018: H1 somente na partição oculta; desenvolvimento é descritivo/exploratório. | Runner exige declaração de partição e não apresenta H1 como testada em `development`; o protocolo exige isolamento real. | Controle implementado, mas a declaração do CLI não prova por si só que o arquivo é realmente a partição oculta. |
| Teste de H1 | DEC-021/DEC-027: sign-flip bilateral por componente; enumeração para K ≤ 20 e Monte Carlo com 10.000 sorteios para K > 20. McNemar e Obuchowski são sensibilidades. | `rgc_components.py` implementa o sign-flip; os testes sintéticos cobrem enumeração, Monte Carlo, simetria, ordenação e resolução por componentes informativos. | Coerente com DEC-027 e Emenda 11 do pré-registro. A Emenda 11 ainda falta no protocolo. |
| Resolução de H1 | D7 exige K ≥ 6 no inventário antes dos vereditos; K′ conta componentes com diferença não nula e determina a resolução efetiva. | `rgc_gate.py` calcula K a partir de `case_id` e `cited_article_ids`; testes cobrem K′ < 6. | K ≥ 6 é necessário, não suficiente. Sem inventário real não se conhece K, K′, a distribuição dos tamanhos nem a precisão possível. |
| IC de acurácia | DEC-027 D5: bootstrap primário por componente; cluster de artigo e caso são sensibilidades. | `bootstrap_metrics_by_component` usa RGC-PRNG-1, 10.000 réplicas e preserva a multiplicidade dos componentes sorteados. | Coerente na implementação e em `STATISTICS.md`; o protocolo ainda não recebeu a Emenda 11. |
| Concordância | DEC-020/022: Cohen's kappa não ponderado; gate pontual κ ≥ 0,6; IC por componente primário; caso como sensibilidade; pares RULE_GAP excluídos. | `rgc_agreement.py` vincula o arquivo de casos por SHA-256, deriva componentes por citações e publica ICs por componente e por caso. Testes sintéticos cobrem exclusões e réplicas indefinidas. | Cálculo implementado. A definição operacional de K após excluir componentes inteiramente RULE_GAP está no texto proposto da Emenda 12 e ainda requer decisão do mantenedor. |
| Componentes e IDs | DEC-023/DEC-027: conexão transitiva por qualquer artigo citado; IDs canônicos com gramática D1 e formato reversível `component:`. | `rgc_components.py` e `rgc_ids.py` implementam união transitiva e validação; testes cobrem transitividade, ordem de entrada e entradas inválidas. | Coerente em código e estatísticas; a completude das citações continua sendo responsabilidade de curadoria humana. |
| Reprodutibilidade | DEC-027 D2/D3: RGC-PRNG-1, seed 20261003, fluxos separados e quantil tipo 7 definido por fórmula. | `rgc_random.py` é usado pelo executor e pela concordância; os testes de referência cobrem vetores e rejeição. | Especificação e testes sintéticos coerentes. O PRNG é para reprodutibilidade estatística, não para segurança criptográfica. |
| Entrada e saída inválida | DEC-017: registro/label ausente, duplicado ou inconsistente interrompe; predição presente inválida vira `INVALID_PREDICTION`, permanece no denominador e conta como erro. | Runner separa falha de integridade de entrada de saída inválida por caso. | Coerente com a emenda e com `STATISTICS.md`. |
| Retificações | DEC-011/Emenda 4: texto superado não é evidência. | Desde #609, `superseded_spans` pode excluir trechos superados antes da adjudicação; o schema valida intervalos e referência ao texto vigente. | A capacidade está implementada. A PR #609 declara que o corpus existente não foi alterado para marcar esses intervalos; cobertura real depende de curadoria humana e não foi auditada aqui. |
| Gate de execução | Protocolo congelado, manifesto hash-bound, aprovação humana das anotações e adjudicação são pré-condições. | `rgc_eval.py` exige `PROTOCOL-FREEZE.json`, hashes e evidência de aprovação; o arquivo não existe em `main`. | Falha fechada: nenhuma execução confirmatória está habilitada no estado atual. |

### Evidência sintética consultada

Os arquivos de teste identificam explicitamente dados sintéticos: `tests/test_rgc_components.py`, `tests/test_rgc_agreement.py`, `tests/test_rgc_eval_runner.py` e `tests/test_rgc_rectification_properties.py`. Eles cobrem contratos algorítmicos, integridade, casos-limite e regressões. Não são amostras do RGC, não demonstram validade dos rótulos, independência entre anotadores, representatividade da amostra nem desempenho do sistema.

## 4. Lacuna normativa ainda aberta

O estado documental é o principal bloqueio remanescente de consistência:

1. `PREREGISTRATION-RGC-v1.md` contém a Emenda 11 (DEC-027 D4/D5), que substitui o McNemar primário pelo sign-flip por componente. O §5 original continua visível como histórico e precisa ser lido com a Emenda 11. A Emenda 12 de IC de kappa por componente ainda não foi inserida no pré-registro.
2. `PROTOCOL-GOLDEN-V1.md` termina na Emenda 10. Portanto, ainda descreve o bootstrap por caso para kappa e não contém as Emendas 11 e 12 que alinham o protocolo às decisões e à implementação atuais.
3. `STATISTICS.md`, `ANNOTATOR-AGREEMENT.md`, `RUNNER-RGC-v1.md` e o código já descrevem os métodos atualizados. O arquivo `AMENDMENT-PROPOSAL-2026-11-21-DEC-022.md` contém as redações propostas para Emenda 12 no pré-registro e Emendas 11/12 no protocolo.
4. A Emenda 12 proposta define K para o bootstrap de kappa como o número de componentes com pelo menos um par elegível após excluir pares RULE_GAP. O teste correspondente já fixa o comportamento. Contudo, essa definição é uma clarificação metodológica nova, não uma transcrição literal de DEC-022; a própria proposta a marca como dependente de confirmação explícita do mantenedor.
5. Os campos de data `AAAA-MM-DD` são placeholders. Nenhuma emenda foi inserida nesta tarefa.

**Não editar os dois documentos protegidos nem tratar a proposta como aprovada.** A inserção das emendas exige decisão explícita do mantenedor sobre a redação nova de K e autorização específica para editar os arquivos protegidos.

## 5. Gates humanos e limitações científicas

- **Piloto 02:** permanece trabalho humano, privado e sem IA. O guia operacional exige cópia local privada da ficha em branco, proíbe assistentes/modelos e execução do ATTRACTOR/Judge, determina descarte dos casos após a revisão e preservação apenas dos achados metodológicos agregados.
- **Segunda anotação:** deve ser produzida por outra pessoa, sem acesso aos rótulos da primeira. O cálculo de kappa só ocorre depois que os dois arquivos humanos independentes existirem. Integridade de hashes não prova a identidade nem a independência real das pessoas; isso requer atestação humana preservada fora do repositório público.
- **Adjudicação:** divergências devem ser justificadas contra fonte primária e registradas caso a caso em material privado, sem enviar conteúdo dos casos a chats, issues ou PRs.
- **F-01:** revisão humana independente continua pendente. Reviews COMMENTED por ferramenta e checks verdes não a substituem.
- **Proveniência e vigência:** cada dispositivo e retificação precisa de fonte primária e trilha verificável. O executor não pode provar que a lista de citações está completa nem que o inventário de casos é o universo elegível.
- **Inventário prévio:** D7 exige K ≥ 6 antes da anotação de veredito. O script verifica a estrutura recebida, mas a completude do inventário precisa de atestação humana contra a fonte de cadastro/proveniência. Nenhum K real foi calculado.
- **Dependência estatística:** o sign-flip pressupõe permutabilidade entre sistema e Baseline B dentro de cada componente sob H0; a construção do grafo não prova essa hipótese nem independência entre componentes. Tamanhos de todos os componentes e do maior componente devem ser reportados. Um componente grande pode dominar a soma de diferenças.
- **Amostra:** 300 casos é meta, não quota. Aproximadamente 90 casos ocultos não garantem K suficiente, cobertura por classe ou precisão dos intervalos. Não fabricar casos para preencher categorias.
- **IC da acurácia balanceada (métrica secundária):** `STATISTICS.md` define que, em cada réplica bootstrap, a média de recall considera apenas os rótulos de referência presentes naquela réplica; classes ausentes são omitidas. Assim, o conjunto de classes que compõe a acurácia balanceada pode variar entre réplicas, especialmente se houver classes raras na partição oculta (~90 casos). A regra está documentada e não é, por si só, um defeito confirmado; é uma ressalva de interpretação. Diagnóstico documental sugerido (não aprovado como novo gate): reportar suportes por classe na amostra completa e, se o relatório permitir sem alterar o estimador, a frequência com que cada classe fica ausente nas réplicas. Isso qualifica a métrica secundária e não altera o teste primário de H1, baseado em acurácia.
- **Retificação:** o suporte a `superseded_spans` não substitui a identificação humana dos trechos e atos vigentes. A cobertura do corpus não foi examinada nesta revisão.

A ausência de artefatos humanos no repositório não prova que nenhuma atividade tenha ocorrido fora dele; significa apenas que não há evidência pública suficiente para declarar esses gates concluídos.

## 6. Sequência segura recomendada

1. Manter pré-registro e protocolo **[PROPOSTO]**, sem congelamento e sem execução.
2. O mantenedor decide explicitamente se aprova a definição de K da Emenda 12 (componentes com pelo menos um par elegível após exclusões RULE_GAP) ou fornece outra redação.
3. Após essa decisão, o mantenedor autoriza separadamente a inserção das Emendas 11/12 no protocolo e da Emenda 12 no pré-registro, com datas efetivas e sem reescrever o histórico.
4. Pessoas realizam o piloto 02 em ambiente privado, sem IA e sem executar o sistema; descartam os casos e registram apenas achados metodológicos agregados.
5. Duas pessoas distintas produzem anotações independentes do conjunto definitivo somente depois dos gates de protocolo; divergências e adjudicação são documentadas em ambiente privado. A revisão F-01 deve ser humana e independente.
6. Responsáveis humanos atestam proveniência, vigência, completude do inventário, isolamento da partição oculta e identidade independente dos anotadores. O gate D7 é verificado antes de qualquer rótulo de veredito.
7. Só então o mantenedor decide, em atos separados, congelamento do protocolo e eventual autorização de execução única. Checks verdes não substituem nenhuma dessas decisões.

## 7. Ações não realizadas

- Nenhum arquivo protegido foi alterado.
- Nenhuma branch, PR, issue, aprovação ou merge foi usado para alterar o estado científico.
- Nenhum workflow ou teste foi disparado nesta revisão.
- Nenhum caso, anotação, fonte capturada, partição ou rótulo real foi aberto ou modificado.
- Nenhuma execução do ATTRACTOR/Judge ocorreu sobre o piloto ou benchmark.
- Nenhum resultado RGC, validação externa, parceria, certificação ou endosso é reivindicado.

## Conclusão

A linhagem iniciada pela #269 está concluída e não deve ser reiniciada. A engenharia posterior implementou os métodos DEC-021 a DEC-027 e elevou o runner a `rgc-eval/0.14.0`, com testes sintéticos e gates de falha fechada. O bloqueio atual não é falta de reiniciar a implementação: é alinhar os documentos normativos protegidos às decisões já aprovadas, resolver a clarificação nova de K para a Emenda 12 e concluir os gates humanos de anotação, proveniência, revisão independente e isolamento.

**Estado final desta revisão:** documentação de continuidade preparada; protocolo RGC permanece **[PROPOSTO]**, não congelado; nenhuma execução ou validação científica foi realizada.


## 8. Revalidação operacional — 2026-11-27

Esta seção atualiza o estado observado no GitHub em 2026-11-27. É um registro de engenharia e documentação; não altera decisões metodológicas, não aprova o protocolo e não constitui validação científica.

### Estado da main e da linhagem histórica

- `main` permanece em `3932d171fa5b4554684ec247555d3eaa8081e568` (merge da #634). A consulta direta a `check-runs` retornou 18/18 concluídos com `success`, sem `skipped` ou falhas.
- A #269 permanece fechada sem merge, head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`. Seu head tem 20 check runs: 19 `success`, 1 `skipped` (`rgc-design-simulation`) e nenhuma falha. A conversa contém três comentários; não há review submetida nem thread inline.
- A #643 continua aberta em Draft, base `main`, head `af4ae8a7a4e4b8dd18bf4b98bf20718ed9dfb598`. Seus 20 check runs terminaram com 19 `success` e uma falha (`Schemathesis all contract checks`). Os seis contextos exigidos pelo ruleset — `test (3.11)`, `test (3.12)`, `test (3.13)`, `golden-regression`, `judge-regression` e `security` — passaram. A falha restante é a resposta HTTP 413 documentada em `POST /v1/check), que o `negative_data_rejection` da configuração padrão do Schemathesis não aceitava. Evidência: [job 140263779351](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/45924883355/job/140263779351).
- A correção isolada da #645 continua aberta em Draft, head `fd32df561d3579d71fbe8492ab2752d52201ea9a`, e agora tem 20/20 check runs concluídos com `success`, inclusive `Schemathesis all contract checks`. A PR adiciona somente `schemathesis.toml`, mantém o check negativo habilitado e aceita 413 como resposta de rejeição documentada. **A CI verde da #645 não altera retroativamente a CI da #643 nem integra a correção à main.** Nenhuma das duas PRs foi mesclada.
- A #644 é uma trilha separada (P3/A1 de isolamento de artefatos DEV), não parte do benchmark RGC PT-BR. No head `9321fdc20e586ef6dcbf184e2385fc7f0b639e2f), seus 38 check runs estão `success`. A conversa contém um achado de revisão ainda não resolvido: o workflow DEV minimal gera e retém um cache cifrado de rótulos gold sem consumidor identificado, embora o job de agregação minimal não o consuma. Isso requer decisão/correção própria nessa trilha; não foi alterado nem executado nesta revisão.

### Correção factual da linhagem #605

A descrição da #605 na seção 2 foi corrigida nesta revisão. A consulta ao PR e ao diff confirma que a #605 alterou exatamente `docs/eval/AMENDMENT-PROPOSAL-2026-11-21-DEC-022.md` e `tests/test_rgc_agreement.py`; **não** alterou o protocolo nem o pré-registro. O protocolo em `main` (blob `574c3f92c55c09e4cb93bbd93448b258898a5d7b`, 159 linhas) termina na Emenda 10. O pré-registro (blob `af2c16f2bc0c12583fa5ff50f4135ad5a8bbaa86`) contém a Emenda 11, mas não a Emenda 12. `STATISTICS.md` também registra que a proposta de emendas ao protocolo aguarda inserção pelo mantenedor.

Portanto, a lacuna normativa continua sendo:
1. Emenda 11 ainda não inserida no protocolo;
2. Emenda 12 ainda não inserida no pré-registro nem no protocolo;
3. definição de K da Emenda 12 ainda depende de confirmação explícita do mantenedor;
4. placeholders de data da proposta continuam sem data efetiva.

### Limites e próximos gates

- O ruleset `Protecao-main-ATTRACTOR` (ID `24996139`) permanece ativo: PR obrigatória, sem atores de bypass, `current_user_can_bypass=never`, e os seis checks obrigatórios listados acima.
- Permanecem pendentes: decisão do mantenedor sobre K; autorização específica para inserir as emendas nos documentos protegidos; Piloto 02 realizado por humanos; anotação independente, adjudicação e revisão humana F-01; atestação de proveniência, completude do inventário D7 e isolamento da partição oculta.
- Nenhum caso foi criado, visto, rotulado ou executado; nenhum dado DEV/oculto, anotação humana ou corpus capturado foi aberto. Nenhum teste local, executor RGC, Judge, ATTRACTOR ou workflow DEV/TEST foi disparado por esta revisão.
- Nenhum arquivo de Judge, Golden, manifest, hash, pré-registro, protocolo ou decisão aprovada foi alterado. A única alteração deste commit é este documento em `docs/audit/`.
- Checks verdes são evidência de engenharia, não evidência de validade dos rótulos, independência de anotadores, representatividade ou desempenho do sistema.


## 9. Revalidação operacional — 2026-11-28

Esta seção atualiza o retrato de engenharia e a revisão estática após os merges de P3/A1 e P4. Não altera o desenho científico RGC, não autoriza execução e não substitui revisão humana independente.

### Estado confirmado do GitHub

- `main` aponta para `53fbf4ed145a3eac04806331f4c0b98ff4de754d` (2026-11-28 21:12:36Z), merge da PR #655. O commit ajusta o workflow Phase 1b DEV completo às contagens da DEC-034 opção A: 30.365 identidades em 31 shards, último shard com 365; 30.420 linhas de origem, 46 identidades repetidas, 45 cópias removidas e 5 identidades conflitantes (10 linhas) excluídas.
- O ruleset `Protecao-main-ATTRACTOR` (ID `24996139`) continua `active`, exige PR e os seis checks `test (3.11)`, `test (3.12)`, `test (3.13)`, `golden-regression`, `judge-regression` e `security`; não há atores de bypass e `current_user_can_bypass=never`.
- No SHA atual da main, o endpoint de check-runs retornou 108 registros em duas páginas: **87 success, 20 in_progress, 1 queued, 0 failures**. Os checks obrigatórios terminaram com sucesso. A execução CI do push (#46190405851) teve 12/12 jobs success; Security (#46190405873), 1/1 success; CodeQL (#46190405867), análise success.
- Há uma execução distinta já disparada na main: [Phase 1b DEV — full Calibration V2, run 46191173647](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46191173647), evento `workflow_dispatch`, iniciada por `Ayorinha` em 2026-11-28 21:21:29Z. Na consulta, seus 94 jobs estavam em **73 success, 20 in_progress, 1 queued, 0 failures**. É a trilha Phase 1b DEV/Calibration, não o benchmark RGC PT-BR nem o Piloto 02. Esta revisão não disparou, cancelou ou inspecionou artefatos dessa execução; registra apenas metadados públicos do workflow. Não inferir resultado final enquanto o run não terminar.
- A PR #644 (P3/A1) foi integrada em `ef5679c063ffbb325f8fa119d74553c3f8ee1ac0`; o registro operacional da execução minimal protegida `46153767025` permanece na documentação de P3. A PR #654 integrou o relatório de encerramento da P4 e o plano de acurácia como proposta documental (`d98a8a9d35f65d58a4899205aeeeb171863c1282`). A PR #655 integrou a correção do workflow completo (`53fbf4ed...`). A rota de acurácia do plano P4 não deve ser confundida com o RGC e não foi executada por esta revisão.

### PRs da trilha RGC e correção de CI

- [PR #269](https://github.com/Ayorinha/ayorai-opensearch/pull/269) permanece fechada sem merge, head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`, ainda marcada historicamente como Draft. O diff tem dois arquivos: a revisão metodológica de 18/10 e uma alteração incidental em `docs/ARCHITECTURE.md`. No head: 20 check runs (19 success, 1 skipped: `rgc-design-simulation`, 0 failures), três comentários do mantenedor, nenhuma review submetida e nenhuma thread inline. A substituição #272 → #273 permanece a linhagem válida; a #273 foi integrada anteriormente e não deve ser refeita.
- [PR #643](https://github.com/Ayorinha/ayorai-opensearch/pull/643) permanece aberta em Draft, com um único arquivo em `docs/audit/`. O head anterior `73db1d97ce99cb644e0b348dc963938f63fb604a` teve 20/20 check runs success. O adendo foi registrado em commits documentais sucessivos `5705402b` e `7e69cb8d`; na última consulta de 2026-11-29 01:47:49Z, os 20 check runs do head `7e69cb8d` estavam `queued`, sem conclusão disponível. A conversa tem três comentários, sem review submetida ou thread inline. A base registrada é `3932d171`; comparando com a main atual (`53fbf4ed`), a branch está 8 commits à frente e 11 atrás, com `mergeable=true` e estado `behind` informado pelo GitHub. Não foi rebaseada nem mesclada.
- [PR #645](https://github.com/Ayorinha/ayorai-opensearch/pull/645) foi integrada em `d3197a162c9d39fc3d85d005c3c4182263c9ed0b`. A configuração Schemathesis que aceita o HTTP 413 documentado está agora na main; portanto, a falha observada no head antigo da #643 foi corrigida na trilha de engenharia. A CI verde da #645 não é validação científica RGC.
- A #643 continua Draft apesar dos checks verdes; nenhum merge, aprovação ou mudança de estado foi solicitado ou realizado.

### Rechecagem metodológica estática — sem executar código

1. **Resolução de H1 por componentes:** a implementação de `sign_flip_by_component` calcula `K′` como o número de diferenças não nulas, `minimum_attainable_p = 2/2^K′` e `significance_below_005_possible`. `compute_metrics` exige essa última condição além do p-valor para permitir `h1_supported`. Os testes sintéticos cobrem `K=25, K′=5` e o bloqueio de H1 mesmo quando um p Monte Carlo simulado fica abaixo de 0,05; também cobrem componentes empatados. A leitura estática não encontrou divergência nova nessa guarda. Nenhum teste foi executado nesta revisão.
2. **D7 e completude:** `rgc_gate.py` recebe somente `case_id` e `cited_article_ids`, calcula K e tamanhos antes de rótulos/predições. O contrato valida o inventário fornecido, mas não prova que ele contém todos os casos elegíveis da fonte de cadastro. Atestação humana de completude e proveniência continua necessária.
3. **K do bootstrap de kappa:** `rgc_agreement.py` exclui pares em que qualquer anotador usa `RULE_GAP` antes de agrupar os casos elegíveis por componente; assim, o número de componentes usados no bootstrap corresponde aos componentes com ao menos um par elegível. Isso coincide com a clarificação descrita na proposta de Emenda 12, mas não transforma a redação proposta em decisão aprovada.
4. **Acurácia balanceada:** permanece a regra documentada de omitir, em cada réplica, classes de referência ausentes daquela réplica. A recomendação de reportar suporte completo por classe e frequência de ausência continua apenas uma ressalva interpretativa, não novo gate nem alteração do estimador.
5. **Documentos normativos:** o pré-registro em main contém a Emenda 11 e não a Emenda 12; `PROTOCOL-GOLDEN-V1.md` termina na Emenda 10. `STATISTICS.md`, `ANNOTATOR-AGREEMENT.md`, runner e código descrevem as implementações posteriores. A proposta de emendas segue não normativa. A decisão sobre a definição de K da Emenda 12 e a autorização para editar os documentos protegidos continuam pendentes.

### Gates e limites mantidos

- Piloto 02 humano e privado, segunda anotação independente, adjudicação, revisão humana independente F-01, atestação de proveniência/vigência, completude do inventário D7 e isolamento da partição oculta permanecem sem evidência pública suficiente para serem declarados concluídos.
- Nenhum caso ou rótulo do Piloto 02/RGC foi criado, acessado ou alterado por esta revisão. Nenhuma anotação humana ou partição RGC foi processada; nenhuma métrica RGC real foi calculada.
- Nenhum teste local, executor RGC, Judge, ATTRACTOR ou workflow RGC foi disparado. A execução Phase 1b DEV citada acima é uma trilha separada, disparada pelo mantenedor antes desta revisão.
- Nenhum arquivo de Judge, Golden, manifest, hash, fonte capturada, corpus, pré-registro, protocolo ou decisão aprovada foi alterado. A única alteração desta atualização é este documento em `docs/audit/`.
- Checks verdes representam evidência de engenharia, não validade de rótulos, independência de anotadores, representatividade, desempenho RGC ou validação externa.

**Estado em 2026-11-28:** revisão documental atualizada na branch da #643; RGC permanece **[PROPOSTO]**, sem congelamento e sem autorização de execução confirmatória.

## 9. Revalidação operacional e metodológica — 2026-11-30

Esta atualização é uma revisão documental/estática. Não é revisão humana independente, validação científica, parecer jurídico nem autorização de execução.

### 9.1 Estado GitHub confirmado

- **main:** `194e1ef26a5d800949d527a18edb1b454b675bba` (merge da PR #663). Os 17 check-runs desse SHA terminaram em `success`; nenhum `skipped` ou `failure`. O ruleset `Protecao-main-ATTRACTOR` está ativo, sem bypass, e exige Python 3.11/3.12/3.13, Golden regression, Judge regression e Security.
- **PR #269:** fechada em 2026-10-19, sem merge; head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`; 5 commits, 2 arquivos; 20 check-runs (19 success, 1 skipped em `rgc-design-simulation`), 3 comentários, 0 reviews e 0 threads inline. A linhagem #272 → #273 está concluída; a revisão de outubro não foi reiniciada.
- **PR #643 antes desta atualização:** Draft, head `638ed754ef88ee795d04df36d4d71bd1cd75cc47`; 21/21 checks success nesse SHA; 5 comentários, 0 reviews e 0 threads inline. A comparação com a main atual indicava 9 commits à frente e 17 atrás. Esses checks não se transferem ao novo head.
- **PR #656:** Draft, head `3e3691b1448cfa4837fe390b9c6c893d73617a5f`; 21/21 checks success nesse SHA; 1 comentário, 0 reviews e 0 threads inline; 1 commit à frente e 6 atrás da main. A atualização de STATUS nesta PR #643 passa a cobrir o retrato atual; #656 permanece aberta e não foi alterada ou fechada.
- **Outras PRs abertas:** #664 (FactCG v2 Research 3.0 D1; 11 commits, 24 arquivos, 21/21 checks success), #662 (escrita atômica de artefatos cifrados; 4 commits, 2 arquivos, 21/21 success) e #646 (cobertura dos CLIs Phase 1b; 14 commits, 2 arquivos, 21/21 success). Não foram modificadas.
- **PR #663 / recuperação FactCG v2:** run `46274781419` terminou failure; o commit #663 registra que o job de avaliação falhou duas vezes antes de calcular métricas porque o download paralelo das 248 partes cifradas recebeu secondary rate limit do GitHub. O workflow de avaliação isolada `46453469680` terminou success. Nenhum artefato ou resultado numérico foi examinado; isso não é resultado RGC.

### 9.2 Rechecagem estática do método RGC PT-BR

- **Baseline/partição:** DEC-014 mantém Baseline B como comparação primária, derivada da partição pública de desenvolvimento; Baseline A é descritiva. DEC-018 mantém H1 exclusivamente na partição oculta.
- **H1:** `rgc_eval.py` usa sign-flip bilateral por componente como teste primário; enumera para K ≤ 20 e usa 10.000 sorteios RGC-PRNG-1 para K > 20. McNemar e Obuchowski permanecem sensibilidades. O código calcula K′ como componentes com d_k ≠ 0, informa `minimum_attainable_p = 2/2^K′` (limitado a 1) e impede suporte a H1 quando p < 0,05 é impossível (K′ < 6).
- **D7:** `rgc_gate.py` calcula componentes do inventário completo antes dos vereditos, lendo somente `case_id` e `cited_article_ids`, e exige K ≥ 6. Valida o arquivo recebido, mas não prova a completude do universo; isso exige atestação humana.
- **Kappa/RULE_GAP:** `bootstrap_cohen_kappa_by_component` exclui o par quando qualquer anotador usa RULE_GAP, forma grupos somente com casos elegíveis e não reamostra componentes sem pares elegíveis. O teste real é `tests/test_rgc_components.py::test_component_kappa_bootstrap_excludes_rule_gap_and_is_reproducible` (linha 367 no SHA consultado): o caso excluído é o único membro de `component:c`, e `component_count == 2` confirma que o componente não entra na reamostragem. O bootstrap de 10.000 réplicas usa RGC-PRNG-1 e quantil tipo 7; réplicas indefinidas são contadas e fração acima de 5% marca o intervalo como instável. O gate continua sendo κ ≥ 0,6; bootstrap por caso é sensibilidade.
- **Componentes:** DEC-023/DEC-027 mantêm conexão transitiva por artigos citados e IDs canônicos D1. A leitura estática não encontrou divergência nova na construção.
- **Acurácia balanceada:** cada réplica usa as classes presentes nela. A composição pode variar; recomenda-se reportar suporte por classe na amostra completa e, se possível sem alterar o estimador, frequência de ausência por classe. É diagnóstico, não novo gate.
- **Permutabilidade:** `STATISTICS.md` explicita que o sign-flip pressupõe permutabilidade sistema/Baseline B dentro de cada componente sob H0. Conexão por artigo não prova independência entre componentes.
- **Identidade dos anotadores:** o formato usa apenas `case_id` e `label`; hashes vinculam bytes, mas não provam que A e B são pessoas distintas. Isso requer atestação humana privada.

### 9.3 Clarificações documentais e normativas

- **Notação K:** os documentos usam K em estágios distintos: K_D7 (componentes do inventário completo pré-anotação), K_H1 (componentes dos casos elegíveis avaliados no sign-flip), K_kappa (componentes com ao menos um par após excluir RULE_GAP) e K′_H1 (componentes H1 com diferença não nula). Recomenda-se explicitar esses subíndices em material explicativo futuro. É sugestão editorial não normativa; não altera DEC-021/022/023/027, fórmulas ou limiares.
- **Pré-registro:** permanece [PROPOSTO], contém Emenda 11 e não contém Emenda 12.
- **Protocolo:** termina na Emenda 10 e informa “em revisão pós-piloto; ainda não congelado”. A expressão pode ser lida como se o Piloto 02 tivesse ocorrido, mas o corpo do plano mantém o Piloto 02 como gate humano pendente. A redação é ambígua e não foi alterada.
- **Proposta:** contém a Emenda 12 para o pré-registro e as Emendas 11/12 para o protocolo. A clarificação de K após RULE_GAP é texto novo, não transcrição literal da DEC-022 aprovada; depende de confirmação explícita do mantenedor.
- **Decisões:** DEC-021, DEC-022, DEC-023 e DEC-027 constam como aprovadas. Isso não equivale à inserção das emendas nos documentos protegidos nem ao congelamento.
- **Freeze:** `docs/eval/PROTOCOL-FREEZE.json` não existe na main consultada; o executor continua documentado como fail-closed sem os documentos/manifestos e evidências humanas exigidos.

### 9.4 Gates humanos ainda pendentes

- Piloto 02 humano, privado e sem IA; nenhuma execução do sistema sobre esses casos.
- Segunda anotação independente; revisão das divergências e adjudicação humanas.
- Revisão independente F-01.
- Proveniência, vigência e retificações das fontes.
- Atestação humana de completude D7 e evidência de isolamento da partição oculta.
- Decisão do mantenedor sobre a clarificação de K da Emenda 12 e autorização específica para inserir as emendas nos documentos protegidos.
- Decisão separada sobre eventual congelamento e, depois, autorização de execução única.

### 9.5 Limites e ações desta atualização

- Revisão estática: nenhum teste local, workflow RGC, executor, Judge ou ATTRACTOR foi executado.
- Nenhum arquivo de caso, rótulo, anotação humana, partição DEV/oculta ou artefato privado do piloto foi aberto, criado, completado ou alterado.
- Nenhum Judge, Golden, manifest, hash, corpus capturado, pré-registro ou protocolo foi alterado.
- A atualização limita-se a este relatório, ao retrato de STATUS e à correção de um nome de teste na proposta não normativa. Nenhuma decisão científica foi criada ou aprovada.
- A CI do novo head da PR #643 deve ser consultada no SHA final; os 21/21 anteriores não são evidência para esse novo head.


## 10. Revalidação operacional e metodológica — 2026-12-01

Esta seção é uma atualização documental/estática do estado observado no GitHub e dos documentos RGC em `main`. Não é revisão humana independente, validação científica, parecer jurídico, aprovação de emenda, decisão de congelamento ou autorização de execução.

### 10.1 Estado GitHub confirmado

- **`main`:** `caabaa0499e70571bc7c77481d6659a0d7f99ec2`, commit de 2026-12-01 10:35:38Z que integrou a PR [#668](https://github.com/Ayorinha/ayorai-opensearch/pull/668). A PR #664 também foi integrada em 2026-12-01; ambas pertencem à linha FactCG Research/FactCG Next, não ao protocolo RGC.
- **Proteção:** o ruleset `Protecao-main-ATTRACTOR` (ID `24996139`) continua `active` no branch padrão, com PR obrigatória, bloqueio de deleção e non-fast-forward e política estrita para os seis contextos `test (3.11)`, `test (3.12)`, `test (3.13)`, `golden-regression`, `judge-regression` e `security`. Não há atores de bypass. A configuração registra zero aprovações obrigatórias, conforme a configuração deliberada do mantenedor único; isso não remove a exigência de PR.
- **Checks de push no SHA da main:** CI [run 46628141975](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46628141975), Security [run 46628141875](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46628141875) e CodeQL [run 46628141823](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46628141823) terminaram com `success`.
- **PR #269:** continua fechada em 2026-10-19, sem merge, head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`. Seu head tem 20 check-runs: 19 `success`, 1 `skipped` (`rgc-design-simulation`), zero falhas; a conversa tem três comentários do mantenedor, nenhuma review submetida e nenhuma thread inline. O último comentário da #269 registra que ela foi substituída pela #272.
- **Linhagem da revisão de outubro:** #272 foi fechada sem merge; [#273](https://github.com/Ayorinha/ayorai-opensearch/pull/273) foi integrada em 2026-10-20 no merge commit [`5719db48`](https://github.com/Ayorinha/ayorai-opensearch/commit/5719db48fc82c726671af7c9c7f7ef386d161edb), com 19 checks `success` e 1 `skipped` no head; [#275](https://github.com/Ayorinha/ayorai-opensearch/pull/275) foi integrada em 2026-10-20 no merge commit [`9610d24e`](https://github.com/Ayorinha/ayorai-opensearch/commit/9610d24e81fa9639462b610b8915ee5162a26d2a), também com 19 `success` e 1 `skipped` no head. A #275 restringiu `RULE_GAP` ao piloto. A #403 foi fechada sem merge; não é a linha atual.
- **PR #643:** permanece aberta em Draft. Antes desta atualização documental, o head era `16f5e45d713da08b45d6a2322e3185f4558bd3bf`, com 21/21 check-runs `success`; havia seis comentários de conversa, zero reviews submetidas e zero threads inline. A base registrada era `194e1ef26a5d800949d527a18edb1b454b675bba`; a comparação com a main `caabaa0` indicava 10 commits à frente e 2 atrás, com `mergeable=true`. Os 21 checks pertencem ao head anterior e não são transferidos para os commits documentais desta atualização.
- **PR #670:** criada como Draft para corrigir, em trilha separada, a invocação do N0 do estudo FactCG Next. Head inicial `b720adc77b39312d216a770ed0bbeea093a49201`; sem merge e sem nova execução do benchmark. A CI dessa PR deve ser lida no head exato.

### 10.2 Falha operacional FactCG Next — separada do RGC

A execução [Phase 1b DEV — FactCG Next N7/N8, run #46628170648](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/46628170648), disparada pelo mantenedor em `main`, terminou com `failure`. O job `evaluate` falhou no passo **N0 contamination check** antes da avaliação N7/N8. O log identifica:

```
ModuleNotFoundError: No module named 'scripts'
File: scripts/benchmarks/phase1b/factcg_next_contamination.py, line 156
from scripts.benchmarks.phase1b.common import ...
```

O workflow chamava o arquivo diretamente por caminho (`python scripts/benchmarks/phase1b/factcg_next_contamination.py`). Nesse modo, o diretório do script é o primeiro elemento de `sys.path`, e a raiz do repositório não fica garantida para resolver o pacote `scripts`. O passo seguinte de avaliação N7/N8 foi `skipped`; portanto, esse run **não produziu resultado nem métrica N7/N8** e não informa se houve ou não contaminação.

A correção proposta na [PR #670](https://github.com/Ayorinha/ayorai-opensearch/pull/670) muda a chamada para `python -m scripts.benchmarks.phase1b.factcg_next_contamination` e fortalece o teste de contrato para rejeitar a invocação direta. A PR não altera a lógica de contaminação, os dados ou o pré-registro. Nenhum novo dispatch foi feito; qualquer nova execução depende de autorização explícita do mantenedor. Esta falha é da trilha FactCG Next, não do benchmark RGC PT-BR.

### 10.3 Rechecagem documental RGC PT-BR

- **Pré-registro:** blob `af2c16f2bc0c12583fa5ff50f4135ad5a8bbaa86`; continua **[PROPOSTO]**, contém a Emenda 11 (DEC-027 D4/D5) e não contém a Emenda 12.
- **Protocolo:** blob `574c3f92c55c09e4cb93bbd93448b258898a5d7b`; termina na Emenda 10. A Emenda 11 ainda não foi inserida no protocolo, e a Emenda 12 não foi inserida em nenhum dos dois documentos normativos.
- **Estatísticas:** blob `68c16530e68c1190645ac45f86a323ff657fd463`; descreve sign-flip por componente, RGC-PRNG-1, IC de acurácia por componente e IC de kappa por componente. A implementação está na linha `rgc-eval/0.14.0`; esta revalidação não executou o runner nem os testes.
- **Decisões:** DEC-021, DEC-022, DEC-023 e DEC-027 continuam registradas como aprovadas. A redação proposta que define (K_{kappa}) como o número de componentes com ao menos um par elegível após excluir `RULE_GAP` continua sendo uma clarificação nova na proposta de Emenda 12; não foi encontrada como decisão aprovada separada. Ela permanece pendente de decisão explícita do mantenedor.
- **Freeze:** `docs/eval/PROTOCOL-FREEZE.json` não existe em `main); o executor continua sem o artefato de congelamento exigido e falha fechado.
- **Interpretação estatística:** D7 exige (K \ge 6) no inventário completo antes dos vereditos; H1 usa o sign-flip bilateral por componente e depende da hipótese de permutabilidade dentro dos componentes. O bootstrap de kappa exclui pares com `RULE_GAP` antes de formar os componentes elegíveis. A observação anterior sobre a variação do suporte de classes entre réplicas do IC de acurácia balanceada permanece uma ressalva interpretativa, não um novo gate ou mudança do estimador.
- **Amostra e limites:** 300 casos permanece meta orientativa, não quota. O gate de completude do inventário D7 não pode ser provado apenas pelo validador; requer atestação humana de proveniência e completude.

### 10.4 Gates humanos e salvaguardas

Permanecem pendentes: Piloto 02 humano, privado e sem IA; segunda anotação por pessoa distinta; revisão e adjudicação humanas das divergências; revisão independente F-01; proveniência, vigência e retificações das fontes; atestação de completude D7; evidência de isolamento da partição oculta; decisão sobre a clarificação de (K_{kappa}); autorização específica para inserir as emendas nos documentos protegidos; e decisão separada de eventual congelamento.

Nenhum caso RGC/Piloto 02 foi criado, aberto, rotulado ou executado nesta atualização. Nenhuma anotação humana, partição oculta ou fonte capturada foi acessada. Nenhum Judge, Golden, manifest, hash, pré-registro ou protocolo foi alterado. Não executei testes locais nem disparei o executor RGC, Judge/ATTRACTOR sobre casos reais ou workflow de avaliação RGC. A CI automática da PR executa a suíte padrão, incluindo testes unitários sintéticos e regressões Judge/Golden; isso não acessa casos reais do piloto nem produz métricas RGC. Não há resultado confirmatório RGC nem alegação de validação externa.

**Estado desta atualização:** revisão documental/estática; PR #643 permanece Draft; protocolo RGC permanece **[PROPOSTO]**, sem congelamento e sem autorização de execução.
