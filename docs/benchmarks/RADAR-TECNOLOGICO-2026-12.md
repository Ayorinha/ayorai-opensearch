# Radar tecnológico — AYORAI ATTRACTOR (atualização de dezembro de 2026)

**Data da verificação:** 2026-12-19.
**Responsável:** ANDERSON AYORA.
**Base documental:** `main` em `da3498cf` (após a #697).
**Atualiza:** [`RADAR-TECNOLOGICO-2026-11.md`](RADAR-TECNOLOGICO-2026-11.md), que continua válido no que não for dito aqui.
**Natureza:** pesquisa documental e recomendações. Não autoriza inferência, execução de benchmark, treinamento, calibração, alteração de código, troca de modelo nem uso de dados TEST. Toda recomendação abaixo depende de decisão do mantenedor e, quando envolver medição, de pré-registro próprio.

Convenção: **[F]** é fato verificado na fonte indicada; **[I]** é inferência nossa a partir dos fatos; **[H]** é hipótese ainda não testada.

## 1. Método e limites desta verificação

- Fontes consultadas diretamente:
  - o artigo do GauntletScore, pelo espelho de artigos do Hugging Face (texto do arXiv 2611.22027);
  - os cartões de modelo no Hugging Face Hub: licença, base, parâmetros, requisitos e idiomas.
- Não foram acessíveis desta sessão:
  - a página do leaderboard (`llm-aggrefact.github.io`);
  - a página de resumo do arXiv;
  - o blog da Oumi.
  - Por isso, nenhuma posição do leaderboard é afirmada aqui por leitura direta: os números vêm do artigo citado ou estão marcados como alegação de fornecedor.
- Sobre o EU AI Act: as datas vêm de fontes secundárias e não foram conferidas no EUR-Lex. Ficam como **a verificar** antes de qualquer uso em material público.

## 2. Conclusão executiva

1. **[F]** O estado da arte do LLM-AggreFact subiu para cerca de 79,5 de BA macro no TEST: GauntletScore 79,51, IC95 78,47 a 80,53, e nimble-v4-max 79,45, segundo o artigo do GauntletScore, com dados até 15/11/2026. A referência do projeto, o FactCG com protocolo oficial (C0), mediu 76,82 no TEST, com limiar por dataset, na run 47268204947.
2. **[F]** A novidade de 2026 é a classe dos **modelos de decisão**: Jev, Clef, Decider, d1-ultra e Nimble. Eles respondem perguntas tipadas com probabilidades, sem gerar texto, e, segundo o mesmo artigo, ocupam as cinco primeiras posições do leaderboard.
3. **[F]** O sistema no topo **não é um modelo único**. O GauntletScore é um motor de evidências:
   - decompõe a afirmação;
   - consulta leitores independentes de provedores diferentes;
   - grava cada resposta num livro-razão de evidências;
   - aplica uma regra bayesiana fixa, em que evidência com a mesma origem conta uma vez e uma contradição só vale quando dois leitores concordam.
4. **[I]** Isso converge com a arquitetura do ATTRACTOR:
   - o Judge do ADR-002 decide com regras fixas;
   - a independência de fontes é tratada pelo ADR-002 §3;
   - o FactCG nunca produz contradição, conforme o ADR-015;
   - cada veredito tem trilha auditável.
   - A direção "motor auditável com regra fixa" está em linha com o que hoje obtém os melhores resultados públicos. A diferença decisiva é que os leitores do GauntletScore são serviços comerciais externos, enquanto o ATTRACTOR roda localmente, sem enviar o documento do usuário a terceiros, o que serve à soberania tecnológica (§6 do AGENTS.md).
5. **[I]** Os ganhos no topo são pequenos diante da incerteza: o próprio artigo diz que o IC95 tem cerca de 2 pontos de largura. Uma diferença de 1 ponto entre sistemas pode não ser informativa. Isso reforça a prática do projeto: um pré-registro, uma comparação primária e um intervalo.
6. **[F]** Português: não foi encontrado um benchmark de 2026 dedicado à detecção de alucinação por verificação de documentos em português. O RGC continua sendo a lacuna que o projeto se propõe a cobrir, sob anotação humana (§5 do AGENTS.md).

## 3. O que mudou desde 2026-11-07

### 3.1 GauntletScore (arXiv 2611.22027, publicado em 18/11/2026)

- **[F]** 79,51 de BA macro no TEST completo: 29.320 afirmações, 11 datasets, seguindo o protocolo do leaderboard.
- **[F]** Comparação com cada leitor usado sozinho: venceu os leitores A e B por 1,66 e 2,17 pontos, IC95 de 0,80 a 2,53 e de 1,29 a 3,06.
- **[F]** No AggreFact-CNN, com artigos completos contra resumos de várias frases, marcou 76,45. O próximo colocado tinha 70,1, e os seis sistemas de maior média ficaram entre 63,9 e 67,8.
- **[F]** As poucas regras e limiares do motor foram definidos no split de desenvolvimento. O motor foi congelado antes da primeira afirmação de TEST, com plano de parada registrado antes, e cada afirmação de TEST rodou uma vez. Os autores publicam as predições por afirmação e o script de pontuação.
- **[F]** Duas regras pós-pontuação decidiram 189 das 29.320 afirmações: comparação dos números da afirmação com os da fonte, e veto à confirmação quando as duas leituras da afirmação inteira duvidam.
- **[I]** Três lições aplicáveis sem copiar o sistema:
  - decompor a afirmação antes de verificar;
  - exigir concordância para contradizer;
  - publicar a taxa de verdadeiros positivos e negativos ao lado da BA.
  - A terceira já está no pré-registro do caminho servido (#697), que reporta sensibilidade e especificidade por braço.
- **[I]** O resultado no AggreFact-CNN é a evidência mais forte de que documentos longos pedem decomposição da afirmação, e não apenas janelas maiores de documento. A leitura C10 (janelas de 1.000 palavras) foi rejeitada no TEST (ADR-014).

### 3.2 Modelos de decisão com pesos abertos (Hugging Face Hub)

| Modelo | Tamanho e base | Licença | Requisitos | Treino divulgado no cartão | Classificação para o projeto |
|---|---|---|---|---|---|
| `bespokelabs/Bespoke-Nimble-9B` | adaptador LoRA de cerca de 165 MiB sobre Qwen3.5-9B | Apache-2.0 | GPU CUDA com BF16; contexto de até 8.192 tokens, com rejeição em vez de truncamento; inglês | não informado | **[I] candidato a leitor local**, sujeito ao gate de contaminação e licença do radar de novembro; requer GPU |
| `bespokelabs/Nimble-v4-max` | 27,4B, base Qwen3.8-27B | CC BY-NC 4.0 | GPU | não verificado | **[I] somente pesquisa não comercial**, como o Bespoke-MiniCheck-7B |
| `LiquidAI/d1-2B` | 1,92B, base LFM3-VL-2B | "LFM Open License v1.0" (licença própria) | `trust_remote_code`; o guia de uso prevê CPU em float32; contexto de 128K, com confiabilidade menor acima de cerca de 64K | não informado no trecho lido; o cartão não reporta LLM-AggreFact | **[I] candidato a leitor pequeno com português declarado**; a licença própria e o código remoto exigem revisão antes de qualquer uso |

- **[F]** O cartão do Bespoke-Nimble-9B e o do d1-2B não informam os dados de treino no trecho lido. Pela regra do radar de novembro (§2), sem essa informação **nenhum dos dois pode entrar em painel confirmatório**: a exposição ao LLM-AggreFact e às fontes das suas coortes (CNN/DailyMail, XSum, WiCE, RAGTruth etc.) é desconhecida.
- **[F]** A Oumi anunciou o modelo Iris com 79,6 de BA média, segundo o resumo da busca. **Não verificado:** a página do anúncio não foi acessível, e não foram encontrados pesos do Iris na organização `oumi-ai` do Hub. Fica como alegação de fornecedor.

### 3.3 Regulação e normas (a verificar no texto oficial)

- **[F, fonte secundária]** O pacote "Digital Omnibus" (Regulamento (UE) 2026/1744, segundo as fontes secundárias) adiou as obrigações de alto risco do AI Act para 2/12/2027 (Anexo III) e 2/8/2028 (Anexo I).
  - As obrigações de transparência do Art. 50 valem desde 2/8/2026 e não foram adiadas.
  - O código de prática sobre conteúdo gerado por IA foi finalizado em 10/6/2026, com adesão voluntária.
- **[I]** O ATTRACTOR verifica afirmações; não gera conteúdo. O Art. 50 não se aplica a ele como gerador. Para quem o usa como salvaguarda, porém, a trilha auditável (rastro, HMAC, digest de replay) é o tipo de evidência que esses regimes pedem.
- **[H]** Um mapeamento documental entre a trilha do ATTRACTOR e o AI Act (Art. 12, registro de eventos, para sistemas de alto risco) e a ISO/IEC 42001 pode ajudar adotantes.
  - O mapeamento não afirma conformidade nem certificação (§5 do AGENTS.md).
  - Antes, as datas e artigos precisam ser conferidos no EUR-Lex.

### 3.4 Português

- **[F]** O PublicHearingBR (2024) traz 4.238 amostras anotadas manualmente de transcrições de audiências públicas, utilizáveis para avaliar NLI em português no contexto de resumos.
- **[F]** O FactNews oferece afirmações políticas curtas com decomposições ancoradas em evidência.
- **[F]** O CLARIN-PT-LDB (2026) inclui ASSIN2 RTE e FaQuAD-NLI, que são NLI genérico, não alucinação.
- **[I]** Esses conjuntos podem servir de **validação externa exploratória em português**, depois de verificadas a licença e a sobreposição com qualquer dado de treino. Não substituem o RGC, cuja criação e rotulagem são humanas e seguem o protocolo.

## 4. Consequências para o ATTRACTOR

1. **Prioridade imediata (prazo 2026-12-29).** Executar a medição única do caminho servido com FactCG no DEV-A (#701, pré-registro aprovado na #697) antes de expirar o cache do braço C0. Sem essa medição, a integração do FactCG (ADR-015) não tem evidência de acurácia no caminho servido.
2. **[I] Próximo componente de modelo.** O maior retorno provável está no método (decompor, exigir concordância, separar origens), mais do que em trocar o FactCG por um modelo maior. A arquitetura já tem as peças de origem e de regra fixa.
3. **[H] Estudo candidato (exige pré-registro novo, somente DEV-A, sem TEST).** "Segundo leitor local": um modelo de decisão de pesos abertos que passe no gate (o Bespoke-Nimble-9B, se o treino for divulgado e limpo) confirmaria suporte junto com o FactCG.
   - Mantém-se a regra atual: só as regras do Judge contradizem.
   - O estudo mediria o ganho marginal, a correlação de erros e o custo. Exigiria GPU, que hoje o projeto não usa nas medições.
4. **[H] Estudo candidato (exige pré-registro novo).** Decomposição da afirmação em partes atômicas antes da adjudicação, avaliada por coorte, com atenção especial ao AggreFact-CNN.
5. **Disciplina estatística (já adotada).** Uma comparação primária, intervalo bootstrap pareado e taxas de verdadeiros positivos e negativos ao lado da BA. Nenhuma diferença menor que a incerteza é apresentada como ganho.
6. **Soberania (objetivo, não declaração).** A vantagem do ATTRACTOR frente a sistemas como o GauntletScore é não depender de provedores externos. Todo componente novo deve preservar isso, conforme o §6 do AGENTS.md: origem, licença e cadeia de suprimentos registradas.

## 5. Decisões que dependem do mantenedor

1. Disparar a medição da #701 depois do merge, com `baseline_run_id` 46191173647, antes de 2026-12-29.
2. Autorizar ou não o dossiê de gate (licença, treino, exposição ao benchmark) para o `Bespoke-Nimble-9B` e o `LiquidAI/d1-2B`. É só pesquisa documental, sem inferência.
3. Autorizar ou não a preparação dos pré-registros dos estudos 4.3 e 4.4.
4. Autorizar ou não o mapeamento documental da trilha com o AI Act e a ISO/IEC 42001, depois da conferência no texto oficial.

## 6. Fontes consultadas

- GauntletScore, "Auditable Fact-Checking That Matches the Best Published Checkers on LLM-AggreFact", arXiv 2611.22027 (texto lido via `hf://papers/2611.22027`).
- Cartões do Hugging Face Hub:
  - `bespokelabs/Bespoke-Nimble-9B`
  - `bespokelabs/Nimble-v4-max`
  - `LiquidAI/d1-2B`
- Leaderboard LLM-AggreFact: <https://llm-aggrefact.github.io/>. Não acessado diretamente nesta verificação.
- Anúncio do Iris (Oumi): <https://oumi.ai/blog/iris-decision-model>. Não acessado; alegação de fornecedor.
- AI Act, Digital Omnibus e Art. 50: fontes secundárias, a conferir no EUR-Lex.
  - <https://usercentrics.com/knowledge-hub/eu-ai-act-high-risk-delay-article-50-transparency-consent/>
  - <https://www.aiacto.eu/en/blog/digital-omnibus-ai-act-report-2027>
  - <https://elevateconsult.com/insights/eu-ai-act-article-50-icp-impact/>
- Português:
  - PublicHearingBR: <https://arxiv.org/html/2410.07495v1>
  - "Automated Fact-Checking in Brazilian Portuguese: Resources and Baselines" (STIL): <https://sol.sbc.org.br/index.php/stil/article/download/37820/37598/>
  - CLARIN-PT-LDB: <https://arxiv.org/pdf/2603.12872>
