# Protocolo de anotação do Golden v1 (português)
Status: em revisão pós-piloto; ainda não congelado. Alterações só por emenda datada no fim deste arquivo.

## Objetivo
Conjunto de avaliação em português brasileiro, com meta de 300 casos, para medir o desempenho do AYORAI ATTRACTOR em português.

## Rótulos
O benchmark RGC usa os cinco vereditos de `rules/judge-2.0.0.json` (`SUPPORTED`, `REFUTED`, `UNVERIFIED`, `PARTIALLY_SUPPORTED`, `CONFLICTING`), conforme a Emenda 2 e a semântica da ADR-009 (K1–K5). Não reutilizar automaticamente os rótulos do Golden v0/v0.1; esses conjuntos históricos permanecem inalterados.

## Fontes
Somente documentos com licença conhecida que permita uso, ou textos oficiais sem proteção autoral (Lei 9.610/98, art. 8º, IV: textos de leis e atos oficiais). A licença de cada documento é registrada. Licença desconhecida = documento excluído.
Domínios: legislação e regulação (incluindo LGPD), finanças e dados públicos, comunicados institucionais.

## Tipos de dificuldade
Cada caso é marcado com pelo menos um tipo: número, data, negação, paráfrase, apoio parcial, entidade trocada.

## Fases
1. **Piloto exploratório 01 — concluído e descartado:** 20 casos redigidos com auxílio de IA e rotulados por um único anotador. O sistema não foi executado; os casos não são evidência de desempenho.
2. **Piloto exploratório 02 — pendente:** aproximadamente 10 casos novos, anotação humana sem consulta a assistentes/modelos de IA, fontes oficiais conferidas e rastreabilidade por caso. Após revisão, descartar os casos e registrar os achados; não executar o sistema sobre eles nem incorporá-los ao conjunto definitivo. A composição proposta na Emenda 4 é uma meta condicionada à existência de casos elegíveis, não uma quota que justifique fabricar exemplos.
3. **Gate de congelamento:** após revisar o segundo piloto, registrar explicitamente a aprovação e o congelamento do protocolo. Até esse gate, não iniciar os 300 casos definitivos.
4. **Anotação definitiva:** somente após o congelamento, o mantenedor redige casos novos com afirmação, trecho da fonte, rótulo e justificativa curta. O conjunto permanece `v1-draft` enquanto houver um único anotador; resultados de anotador único não são resultado principal.
5. **Anotação independente:** uma segunda pessoa rotula os mesmos casos sem ver os rótulos da primeira. Calcular Cohen's kappa; só com kappa >= 0,6 o conjunto pode ser promovido a v1. Divergências são resolvidas em conjunto e registradas caso a caso.

Relatório histórico do piloto exploratório concluído em 2026-10-16: [PILOT-RGC-01-REPORT.md](PILOT-RGC-01-REPORT.md). O piloto foi descartado e o sistema não foi executado sobre seus casos; não constitui resultado de benchmark.

## Separação oculta
Antes de qualquer modelo ser rodado, 30% dos casos são sorteados (seed 20261003) para um conjunto oculto. Esse arquivo nunca entra no repositório; só o seu SHA-256 é publicado.

## Regras de isolamento
- Durante a anotação, o anotador não roda o sistema nos casos nem vê saídas de modelos sobre eles.
- Nenhum caso do Golden v1 é usado para treinar ou ajustar limiares.
- Os resultados seguem as regras da F1: accuracy, balanced accuracy, macro-F1, IC95% por bootstrap (10.000, seed 20261003) e publicação de resultados negativos.

## Emenda 1 (2026-10-04)
As fontes ficam em um arquivo separado, uma linha por documento, com os campos source_id, source_url, source_license, retrieved_at e text (texto completo). O sistema avaliado recebe o documento completo, nunca o trecho, o rótulo ou a justificativa do caso. Todo source_excerpt deve aparecer literalmente no texto da sua fonte; caso contrário, o caso é inválido.

## Emenda 2 (2026-10-15)

1. O benchmark RGC usa os cinco vereditos de `rules/judge-2.0.0.json` (`enums.verdict`), com a semântica da ADR-009 (K1–K5), não a da ADR-002. Esta emenda substitui, somente para o RGC, a regra “os mesmos rótulos do v0.1”; o Golden v0/v0.1 não é alterado.
2. `PARTIALLY_SUPPORTED` significa uma afirmação com mais de uma parte, com pelo menos uma parte confirmada, nenhuma contradita e alguma sem confirmação. Não significa “fonte única” (sentido da ADR-002, linha S=1).
3. `VERIFIED` não é rótulo de referência. Corroboração (R0–R3) é um eixo separado e não é anotada no v1.
4. Golden v0, v0.1 e derivados r2 permanecem intocados; nenhum rótulo histórico é convertido.
5. `RULE_GAP` (“regra insuficiente”) só pode ser usado no piloto, como marcador de ambiguidade das regras, nunca como veredito. No conjunto definitivo, é proibido no campo `label`: caso indecidível deve ser reescrito ou excluído antes do congelamento, com o motivo registrado no log de exclusões. A taxa de `RULE_GAP` é reportada separadamente; não entra no kappa nem nas métricas do sistema.
6. `ABSTAINED` do Judge é avaliado como `UNVERIFIED` (DEC-009).

## Emenda 3 (2026-10-16) — Afirmações compostas (DEC-010, opção A)

1. **Afirmação simples:** contém um único fato verificável e não leva o campo `atoms`.
2. **Afirmação composta:** contém dois ou mais fatos verificáveis na mesma frase. O anotador marca cada fato como um átomo no campo `atoms`, com `start_offset` e `end_offset` relativos ao texto da afirmação. O campo `text` do átomo é opcional; quando presente, deve ser idêntico ao trecho correspondente da afirmação. Os átomos devem estar em ordem, sem sobreposição e sem trechos vazios.
3. Todo caso rotulado `PARTIALLY_SUPPORTED` deve ser composto e trazer `atoms`. Um caso composto pode receber qualquer um dos cinco rótulos do RGC.
4. Os átomos são marcados **antes** do rótulo e não podem ser ajustados para alterar o resultado do sistema. O sistema nunca é executado sobre casos sem rótulo.
5. **Meta de composição:** cerca de um terço dos casos definitivos será composto. A proporção final será declarada no relatório.
6. Anotação de átomos inválida interrompe a execução, conforme o executor `rgc-eval/0.2.0`, mesclado na [PR #203](https://github.com/Ayorinha/ayorai-opensearch/pull/203) em 2026-10-16. A mesclagem não equivale à validação do executor no benchmark definitivo.

A presente emenda documenta a decisão DEC-010, opção A. **Nota histórica:** à data desta emenda, o protocolo e o pré-registro ainda aguardavam aprovação e congelamento formais; a Emenda 4 (2026-10-17) registra a aprovação da DEC-011. O protocolo continua sem congelamento formal até a conclusão e revisão do segundo piloto.


## Emenda 4 (2026-10-17) — Regras de anotação após o piloto (DEC-011, aprovada)

Esta emenda registra a aprovação explícita do mantenedor. O segundo piloto continua exploratório e seus casos serão descartados; esta emenda não declara o protocolo congelado nem constitui resultado de benchmark.

1. **Ausência não é contradição.** Atribuir `UNVERIFIED` quando as evidências não abordam a afirmação. Atribuir `REFUTED` somente quando uma frase da evidência for explicitamente incompatível com a afirmação. A justificativa de todo `REFUTED` deve citar a frase incompatível. Pergunta de controle: “Consigo apontar a frase do trecho que diz o contrário?” Se não, não usar `REFUTED`.
2. **Texto retificado — opção A.** Para o rótulo de referência, considerar o texto vigente após aplicar as retificações oficiais. Texto superado reproduzido em “Onde se lê” ou em redação original retificada não conta como evidência de apoio. Marcar casos que envolvam dispositivo retificado com `rectified: true` e reportar esse estrato separadamente, com a limitação explícita. Não alterar o Judge nem suas regras nesta versão.
3. **Valores, quantificadores e modalidade.** Valores diferentes para o mesmo prazo, período, percentual ou data são `REFUTED` quando o texto fornece um valor incompatível. Afirmações “exclusivamente/somente X” são `REFUTED` quando a fonte admite ou prefere meio/condição incompatível; se a fonte não tratar do ponto, usar `UNVERIFIED`. Afirmações de integralidade são `REFUTED` quando o texto delimita expressamente um alcance menor. Trocas entre dever e faculdade, ou entre permissão e proibição, são `REFUTED` quando o texto é explicitamente incompatível.
4. **Limite de interpretação.** Excluir do v1 afirmações que transformem “preferencialmente” em obrigação sem suporte textual explícito. Não inferir obrigação nem contradição apenas por interpretação jurídica do anotador.
5. **Isolamento e proveniência.** O segundo piloto deve usar casos novos, trechos conferidos literalmente contra fontes oficiais registradas e anotação humana sem consulta a assistentes/modelos de IA. Registrar a fonte, o trecho exato, o rótulo e uma justificativa rastreável. Os casos do piloto são descartados e não integram o conjunto definitivo.
6. **Composição do segundo piloto.** Alvo aproximado de 10 casos: incluir pelo menos 3 casos compostos com uma parte confirmada e outra sem confirmação (`PARTIALLY_SUPPORTED`), 1 caso com fontes divergentes (`CONFLICTING`), 1 caso envolvendo dispositivo retificado e 2 casos de ausência de evidência (`UNVERIFIED`). A seleção final depende de fontes elegíveis e de conferência humana; não fabricar casos para satisfazer cotas.
7. **Gate posterior.** Após o piloto, revisar ambiguidades e documentar o resultado. Congelar o protocolo somente por registro explícito do mantenedor depois dessa revisão. Só então iniciar a redação dos 300 casos definitivos. Não alterar código, regras do Judge, Golden históricos, manifestos ou hashes congelados nesta emenda.

A decisão foi aprovada por Anderson Leon Ayora em 2026-10-17 e a Emenda 4 foi incorporada pela PR #227, mesclada pelo mantenedor. O protocolo continua sem congelamento formal: depende da revisão do segundo piloto exploratório e de registro explícito de congelamento. O benchmark PT-BR não tem resultado validado neste estágio.


## Emenda 5 (2026-10-18) — Baseline primário e descritivo do RGC (DEC-014)

Aprovada explicitamente por Anderson Leon Ayora, mantenedor, na ordem final de execução de 2026-10-18. Para o teste primário H1, o baseline B é a classe majoritária determinada exclusivamente pelos rótulos da partição pública de desenvolvimento (70%), registrada antes de qualquer execução no conjunto oculto e aplicada sem alteração à avaliação confirmatória. O baseline A, calculado pela classe majoritária da própria partição avaliada, é reportado apenas como “baseline-oráculo descritivo da prevalência observada”; nunca é classificador operacional nem base do teste H1. Esta emenda registra somente a definição de baseline aprovada na [DEC-014](../DECISIONS-PENDING.md#dec-014--baseline-primário-e-descritivo-do-rgc). Não congela o protocolo e não altera outras regras, o pré-registro, o Judge ou artefatos Golden.



## Emenda 6 (2026-10-21) — baseline primária e descritiva do RGC (DEC-014)

Esta emenda foi aprovada explicitamente por Anderson Leon Ayora, mantenedor, em 2026-10-21. Ela complementa a Emenda 5 e registra a interpretação correspondente no pré-registro, sem congelar o protocolo.

1. **Baseline B primária:** determinar a classe majoritária exclusivamente a partir dos rótulos humanos de referência da partição pública de desenvolvimento (70%). Registrar rótulos, contagens e classe escolhida antes de qualquer execução na partição oculta; aplicar B sem alteração à avaliação confirmatória e comparar H1 contra essa baseline.
2. **Baseline A descritiva:** calcular a classe majoritária a partir dos rótulos da própria partição avaliada e reportá-la somente como referência descritiva/oráculo da prevalência observada. A não é um classificador operacional e não é usada para H1.
3. **Desempate determinístico:** se houver empate de frequência em B, usar a ordem fixa do vocabulário `judge2`, conforme `VOCABULARIES["judge2"]` em `evals/ptbr/rgc_eval.py` e a função `majority_label`. Essa regra é parte da reprodutibilidade, não uma decisão manual após observar resultados.
4. **Preservação histórica e limites:** a redação original do pré-registro permanece visível como histórico, acompanhada de nota datada. A Emenda 6 supera a restrição anterior de que a decisão de baseline não alteraria o pré-registro, mas não modifica regras do Judge, Golden, manifestos, hashes congelados ou fontes capturadas. O estado geral continua **[PROPOSTO]** até a revisão do piloto 02 humano e decisão explícita separada de congelamento. Nenhum caso será criado, rotulado ou executado por esta emenda; nenhum resultado de benchmark é produzido.


## Emenda 7 (2026-10-21) — registros ausentes e predições inválidas (DEC-017, opção A aprovada)

A decisão do mantenedor registrada na DEC-017 aprova a Opção A. O contrato distingue integridade da entrada e qualidade da saída por caso:

1. O arquivo de rótulos humanos deve conter exatamente um rótulo para cada caso elegível. Caso sem rótulo, rótulo para caso inexistente, caso duplicado, registro ausente ou estrutura inconsistente interrompe a execução. Não descartar, imputar nem remover silenciosamente esses registros.
2. Quando existe uma predição para o caso, mas seu estado/valor não pode ser mapeado para o vocabulário RGC `judge2`, registrar `INVALID_PREDICTION`, manter o caso no denominador e contar a predição como incorreta.
3. O relatório deve informar a contagem de `INVALID_PREDICTION`. A baseline e o denominador não podem ser ajustados após observar resultados confirmatórios.
4. Esta emenda prevalece sobre a interpretação da redação histórica do §4. A decisão não congela o protocolo, não autoriza criar/rotular casos nem executar o sistema e não produz resultados de benchmark.

## Proposta de Emenda 7 (2026-10-21) — registros ausentes e predições inválidas (DEC-017, opção A; PENDENTE)

**Nota corretiva datada (2026-10-21):** a PR #323 registrou a Opção A como aprovada, mas o Prompt Mestre vigente exige manter DEC-017 pendente até decisão científica explícita do mantenedor. O conteúdo abaixo é preservado como proposta não normativa, não como regra aprovada.

**Nota (2026-10-21):** superada pela Emenda 7 aprovada (DEC-017); mantida apenas como histórico.

Texto proposto, sujeito à decisão explícita do mantenedor:

1. **Falha de integridade — interromper:** arquivo sem exatamente um registro por caso elegível, registro duplicado, ID desconhecido, rótulo humano ausente ou estrutura inconsistente invalida a execução. Não preencher, excluir ou imputar silenciosamente registros.
2. **Saída presente inválida — contar como erro:** quando há uma predição para o caso, mas o estado não pode ser mapeado para o vocabulário RGC `judge2`, atribuir `INVALID_PREDICTION`, mantê-la no denominador e contabilizá-la como incorreta.
3. O relatório deve publicar a contagem de predições inválidas. Essa regra não permite alterar denominador ou método depois de observar resultados confirmatórios.
4. Esta emenda esclarece o contrato de avaliação e não altera o Judge, as fixtures Golden, os manifestos ou os hashes congelados. O protocolo continua **[PROPOSTO]**; não há congelamento, coleta definitiva ou execução autorizada por esta emenda.

**Nota (2026-10-21):** superada pela Emenda 7 aprovada (DEC-017); mantida apenas como histórico.

## Proposta de Emenda 8 (2026-10-21) — escopo confirmatório de H1 (DEC-018, opção A; PENDENTE)

**Nota corretiva datada (2026-10-21):** a PR #326 registrou a Opção A como aprovada, mas o Prompt Mestre vigente exige manter DEC-018 pendente até decisão científica explícita do mantenedor. O conteúdo abaixo é preservado como proposta não normativa, não como regra aprovada.

**Nota (2026-10-21):** superada pela Emenda 8 aprovada (DEC-018); mantida apenas como histórico.

Texto proposto, sujeito à decisão explícita do mantenedor:

1. A análise confirmatória de H1 utiliza exclusivamente a partição oculta (~90 casos), definida antes da execução e mantida isolada do desenvolvimento.
2. Os aproximadamente 210 casos públicos servem apenas para desenvolvimento e estatísticas descritivas/exploratórias. Não entram no teste H1, não podem ser combinados com a partição oculta para aumentar o denominador confirmatório e devem ser reportados separadamente.
3. O executor registra a partição declarada no relatório; em `development`, não apresenta H1 como testada. A declaração de partição é metadado operacional e não substitui evidência de isolamento ou proveniência.
4. Os critérios numéricos de sucesso/falha de H1 permanecem inalterados. Esta emenda não congela o protocolo, não autoriza criar/rotular casos nem executar ATTRACTOR sobre casos RGC, e não altera Judge, Golden, fixtures, manifestos ou hashes congelados.

**Nota (2026-10-21):** superada pela Emenda 8 aprovada (DEC-018); mantida apenas como histórico.

## Emenda 8 (2026-10-21) — escopo confirmatório de H1 (DEC-018, opção A aprovada)

Pela decisão do mantenedor registrada na DEC-018, opção A, aprovada em 2026-10-21:

1. A análise confirmatória de H1 utiliza exclusivamente a partição oculta (~90 casos), definida antes da execução e mantida isolada do desenvolvimento.
2. Os aproximadamente 210 casos públicos servem apenas para desenvolvimento e estatísticas descritivas/exploratórias. Não entram no teste H1, não podem ser combinados com a partição oculta para aumentar o denominador confirmatório e devem ser reportados separadamente.
3. O executor registra a partição declarada no relatório; em `development`, não apresenta H1 como testada. A declaração de partição é metadado operacional e não substitui evidência de isolamento ou proveniência.
4. Os critérios numéricos de sucesso/falha de H1 permanecem inalterados. Esta emenda não congela o protocolo, não autoriza criar/rotular casos nem executar ATTRACTOR sobre casos RGC, e não altera Judge, Golden, fixtures, manifestos ou hashes congelados.


## Emenda 9 (2026-10-21) — bootstrap por cluster de artigo (DEC-019, opção A aprovada)

Pela decisão do mantenedor registrada na DEC-019, opção A, aprovada em 2026-10-21:

1. O intervalo primário será o bootstrap percentil de 95% por cluster de artigo, com 10.000 reamostragens e seed `20261003`. Cada réplica sorteia com reposição o mesmo número de clusters únicos da amostra e inclui todos os casos dos clusters sorteados, preservando multiplicidade de sorteios.
2. O bootstrap por caso permanece como análise de sensibilidade separada. Ambos devem ser publicados, com método/unidade claramente identificados; apenas o intervalo por artigo alimenta o critério primário de H1.
3. Cada caso elegível na partição oculta deve fornecer `bootstrap_cluster_id`. Caso com artigo principal usa o ID canônico desse artigo. Caso cuja afirmação dependa conjuntamente de vários artigos sem um principal único recebe `bundle:` + IDs canônicos únicos em ordem lexical, separados por `+`; `cited_article_ids` conserva a lista completa de artigos citados. Casos com a mesma chave de cluster são reamostrados juntos; bundles são clusters próprios e devem ser contabilizados separadamente.
4. O executor interrompe a execução confirmatória se o campo estiver ausente, vazio ou não for string. A regra de agrupamento é definida antes de qualquer caso definitivo e não pode ser ajustada após observar resultados.
5. Esta emenda não congela o protocolo, não cria/rotula casos, não autoriza execução do ATTRACTOR sobre casos RGC e não altera Judge, Golden, fixtures, manifestos ou hashes congelados.


## Emenda 10 (2026-10-21) — concordância entre anotadores (DEC-020, opção A aprovada)

Pela decisão do mantenedor registrada na DEC-020, opção A, aprovada em 2026-10-21:

1. Calcular Cohen's kappa não ponderado sobre os cinco rótulos nominais definitivos.
2. Aprovação do gate quando a estimativa pontual for `κ ≥ 0,6`. Reportar IC95% percentil por bootstrap de casos (10.000 reamostragens, seed `20261003`), sem exigir que o limite inferior seja ≥ 0,6.
3. Reportar concordância observada, matriz de confusão e marginais por classe para cada anotador. Kappa indefinido por ausência de variação não satisfaz o gate.
4. `RULE_GAP` fica fora do kappa: excluir um par quando qualquer anotador usar esse marcador e reportar separadamente total excluído e discordâncias entre esses pares.
5. Os arquivos devem conter exatamente os mesmos IDs, sem duplicatas ou rótulos ausentes/desconhecidos. Falhas de integridade interrompem o cálculo, não são descartadas silenciosamente.
6. Esta emenda não altera casos, não autoriza a segunda anotação (que deve ser humana e independente), não congela o protocolo e não produz métricas de benchmark.

## Emenda 11 (2026-12-13) — teste de H1 e IC por componente (DEC-027, D4 e D5)

Registro neste protocolo da Emenda 11 do pré-registro (`docs/eval/PREREGISTRATION-RGC-v1.md`, 2026-11-14), que é a fonte e cujo texto é reproduzido literalmente abaixo, com as referências ao §5 entendidas como o §5 do pré-registro. Pela decisão do mantenedor registrada na DEC-027 (aprovada em 2026-11-14), que aplica DEC-021 e DEC-023:

1. **Teste primário de H1.** A terceira condição do §5 ("teste exato de McNemar bilateral contra a baseline com p < 0,05") passa a ser o teste sign-flip bilateral por componente da DEC-021, com p < 0,05.
   - A estatística é T = Σ_k d_k, com d_k = a_k − b_k: a_k são os casos do componente k (DEC-023) em que o sistema acerta e a baseline B erra, b_k o inverso.
   - Para K ≤ 20, enumeração completa. Para K > 20, 10.000 vetores de sinais do RGC-PRNG-1 (fluxo `dec021-sign-flip`), em ordem lexical dos IDs de componente, com p = (1 + extremos)/(1 + 10.000).
2. **IC95% primário.** O limite inferior exigido pelo §5 vem do bootstrap percentil por componente conectado da DEC-023 (fluxo `dec023-accuracy-bootstrap`, quantil tipo 7, 10.000 reamostragens, seed `20261003`). O bootstrap por cluster de artigo da Emenda 9 (DEC-019) e o bootstrap por caso passam a ser análises de sensibilidade.
3. **Sensibilidade do teste.** O McNemar exato bilateral e o teste de Obuchowski (1998) por componente são sempre reportados, apenas como sensibilidade. Nunca substituem o teste primário nem são escolhidos pelo resultado.
4. **Resolução.** Componentes com d_k = 0 não alteram nenhuma estatística permutada; o p mínimo exato atingível é 2/2^K′, com K′ = número de componentes com d_k ≠ 0 (K′ ≤ K). Com K′ < 6, esse mínimo é > 0,05 e H1 não pode receber suporte. O relatório informa `informative_component_count`, `minimum_attainable_p` e `significance_below_005_possible` (calculado com K′). O gate prévio da DEC-027, D7 (K ≥ 6 pelo inventário de citações, antes da anotação de veredito), continua obrigatório.
5. **Preservação.** A condição de margem (≥ 10 p.p. sobre a baseline B) não muda. A redação original do §5 continua no pré-registro, como registro histórico.
6. **Limites.** Esta emenda não congela o protocolo, não cria nem rotula casos, não executa o ATTRACTOR sobre casos RGC e não produz métricas. O executor que a implementa é `rgc-eval/0.9.0`.

## Emenda 12 (2026-12-13) — IC de kappa por componente (DEC-022)

Pela decisão do mantenedor registrada na DEC-022, opção A, aprovada em 2026-11-07, e especificada pela DEC-027 (D2 e D3, aprovada em 2026-11-14):

1. **IC95% de kappa.** O intervalo do item 2 da Emenda 10 passa a ser o percentil por bootstrap de componente conectado (DEC-023): 10.000 reamostragens, seed `20261003`, RGC-PRNG-1 com o fluxo `dec022-kappa-bootstrap` e quantil tipo 7 de Hyndman–Fan. K é o número de componentes que têm pelo menos um par elegível depois da exclusão dos pares `RULE_GAP`; um componente cujos pares foram todos excluídos não entra na reamostragem. Cada réplica sorteia K componentes com reposição e leva todos os casos elegíveis do componente sorteado, preservando a multiplicidade.
2. **Réplicas indefinidas.** Réplicas em que kappa é indefinido são excluídas do intervalo, contadas e reportadas com a proporção. Se a proporção passar de 5%, o intervalo é marcado como **instável**.
3. **Componentes.** Os componentes são construídos só com `case_id` e `cited_article_ids` do arquivo de casos aprovado, sem ler rótulos, previsões ou resultados. O relatório de concordância registra o SHA-256 desse arquivo. ID fora da gramática D1 ou lista de citações vazia interrompe o cálculo.
4. **Sensibilidade.** O IC por bootstrap de casos da Emenda 10 continua reportado, apenas como sensibilidade.
5. **Preservação.** O gate continua sendo a estimativa pontual `κ ≥ 0,6`; nenhum limite de intervalo é gate. Os demais itens da Emenda 10 não mudam. A redação original da Emenda 10 continua acima, como registro histórico.
6. **Clarificações aprovadas.** Três regras desta emenda não estavam escritas na DEC-022 nem na DEC-027 e foram aprovadas pelo mantenedor em 2026-12-13, junto com esta emenda, como transcrição do comportamento já implementado e testado: (a) a definição de K do item 1; (b) o registro do SHA-256 do arquivo de casos (item 3); (c) a interrupção do cálculo quando `cited_article_ids` está vazio (item 3). Nenhuma delas altera resultados já especificados.
7. **Limites.** Esta emenda não congela o protocolo, não cria nem rotula casos, não calcula concordância real e não autoriza execução do ATTRACTOR sobre casos RGC. A ferramenta que a implementa é `evals/ptbr/rgc_agreement.py`, verificada pelo executor `rgc-eval/0.13.0` ou posterior.
