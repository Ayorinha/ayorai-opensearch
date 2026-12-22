# ADR-015: FactCG como classificador auxiliar opcional de evidências no `/v1/check` e no `/v2/audit`

- **Status:** Accepted em 2026-12-18 pelo mantenedor ([DEC-039](../DECISIONS-APPROVED.md#dec-039--factcg-como-componente-opcional-de-stance-adr-015)). A implementação foi autorizada em 2026-12-13 como componente opcional e desligado por padrão.
- **Data:** 2026-12-13
- **Decisor:** Anderson Leon Ayora
- **Relaciona-se com:**
  - ADR-002, ADR-011 (Judge por rota);
  - ADR-003 (stance em três estados);
  - ADR-005 (stance híbrido);
  - ADR-008 (padrão de integração de NLI com falha fechada);
  - ADR-014 (FactCG C0 como baseline oficial).
- **Não altera:**
  - regras do Judge 2.0 e do Judge do ADR-002 (`rules/`, `verification/judge2/`);
  - Golden, RGC, pré-registros, protocolos científicos, emendas e resultados publicados;
  - limiares protegidos, entre eles `MIN_SUPPORT_COVERAGE` e os limiares e o protocolo `factcg-deberta-official` da Phase 1b;
  - o contrato do `/v1/verify`, que recebe os stances do chamador e não detecta stance;
  - o comportamento padrão de qualquer rota.

Legenda: **FATO** (verificado no repositório ou em fonte citada), **INFERÊNCIA**, **HIPÓTESE**.

## 1. Contexto

- **FATO.** O `/v1/check` e o `/v2/audit` detectam stance com `ConservativeStanceDetector(RuleStanceDetector())` (`verification/document_check.py`). Na prática:
  - SUPPORTS só vale com pelo menos 80% de cobertura lexical (`MIN_SUPPORT_COVERAGE = 0.8`) e com todos os números da afirmação presentes no trecho;
  - CONTRADICTS vem de regras: conflito numérico, de data e outros.
- **FATO.** A linha de base por regras registrou BA de 49,2% no TEST do LLM-AggreFact (README). Está perto do acaso.
- **FATO.** O FactCG-DeBERTa-v3-Large (`yaxili96/FactCG-DeBERTa-v3-Large`, revisão `0430e3509dbd28d2dff7a117c0eae25359ff3e80`, 435M parâmetros, licença MIT no cartão do modelo, base `microsoft/deberta-v3-large`) mediu **75,62% de BA macro** no TEST oficial, com limiar 0,5 (avaliação única pré-registrada, run `47268204947`, ADR-014). O resultado reproduz a linha publicada do ranking.
- **FATO.** O `/v1/verify` não detecta stance: os stances vêm do chamador (`api/app.py`). Ele está fora do escopo desta ADR.
- **INFERÊNCIA.** Os 75,62% medem o FactCG **isolado**, sobre documento e afirmação. Não medem o caminho servido pela API, que inclui:
  - seleção de até 3 trechos de no máximo 600 caracteres;
  - as regras de contradição;
  - o Judge do ADR-002.
  
  Nada nesta ADR autoriza afirmar a acurácia do caminho servido.

## 2. Decisão

1. **Componente opcional.** Um detector de stance `FactCGStanceDetector` fica disponível para o `/v1/check` e o `/v2/audit`.
   - É escolhido por configuração (`ATTRACTOR_STANCE_BACKEND=factcg`).
   - O padrão continua `rules`. Sem essa variável, o comportamento é idêntico ao atual, byte a byte.
2. **Papel auxiliar.** O FactCG só classifica se um trecho **sustenta** a afirmação. Ele produz arestas de stance e nunca um veredito. **O Judge continua sendo a autoridade determinística final** (LLM ≠ Judge).
3. **Composição, por par afirmação–trecho:**
   - se o `RuleStanceDetector` marca **CONTRADICTS**, a aresta é mantida, como hoje. O FactCG nunca enfraquece uma contradição;
   - caso contrário, a aresta é **SUPPORTS** só se as duas condições valerem:
     - (a) a pontuação de suporte do FactCG for ≥ 0,5;
     - (b) as salvaguardas não lexicais do detector conservador passarem: nenhum texto que se dirige ao verificador (instrução embutida) e todos os números da afirmação presentes no trecho fora de aspas;
   - em qualquer outro caso, a aresta é **NEUTRAL** (a afirmação termina não verificada ou em abstenção).
   - **O FactCG nunca produz CONTRADICTS.** Ele é binário (sustentado / não sustentado), e "não sustentado" não é contradição.
4. **Limiar de 0,5:** é a condição oficial do FactCG e do ranking (C0 com limiar fixo). Nenhum limiar é ajustado, e nenhum limiar por dataset é usado.
5. **Cobertura lexical:** no modo `factcg`, a exigência de 80% de cobertura lexical (`MIN_SUPPORT_COVERAGE`) **não** é aplicada, porque o FactCG substitui a cobertura lexical como critério de suporte.
   - O valor da constante não muda, e o modo `rules` continua aplicando-a.
   - **Decidido em 2026-12-18** (§7, item 1): dispensa aceita só como opção experimental, até a medição pré-registrada no DEV.
6. **Protocolo de entrada idêntico ao oficial** (`factcg-deberta-official`, `scripts/benchmarks/phase1b/protocols.py`):
   - modelo de instrução copiado do FactCG;
   - `pad_token = eos_token`;
   - `truncation="only_first"`, `max_length=2048`;
   - classe 1 = suporte;
   - FP32 em CPU;
   - tokenizador carregado do `tokenizer.json` da revisão fixada.
   - Os trechos do `/v1/check` têm no máximo 600 caracteres, muito abaixo das janelas de 550 palavras do protocolo. Por isso cada trecho é uma janela única, e não há segmentação NLTK em tempo de execução.
7. **Falha fechada:**
   - a revisão é um SHA completo de 40 caracteres;
   - `trust_remote_code=False`;
   - o modelo precisa expor exatamente 2 rótulos;
   - nada é baixado na importação;
   - o modelo é carregado no primeiro uso;
   - valor desconhecido em `ATTRACTOR_STANCE_BACKEND` impede a inicialização;
   - falta de `torch`/`transformers` ou falha de carregamento devolve **503**, nunca um veredito obtido em silêncio pelo caminho de regras.
8. **Rastreabilidade:** o campo `engine.stance_detector` da resposta e a proveniência de cada aresta registram o componente, o repositório, a revisão, o limiar e a pontuação. O `trace_id` muda quando o detector muda.

## 3. Licença e dependências

| Item | Situação |
|---|---|
| Pesos do FactCG | MIT no cartão do modelo (verificado em 2026-12-13). Base `microsoft/deberta-v3-large`, MIT |
| Dados de treino do FactCG | **Não auditados** pelo projeto. O artigo (arXiv 2501.17144) descreve dados sintéticos gerados com LLM. Antes de uso comercial por terceiros, conferir os termos dos dados de origem |
| Código do FactCG | Só o modelo de instrução é copiado (`derenlei/FactCG@41f18541`, `factcg/utils.py:1`), como já ocorre em `protocols.py` |
| Dependências Python | Extra opcional `nli` já existente (`transformers`, `torch`, `protobuf`, `sentencepiece`). Nenhuma dependência nova no pacote base |
| Download | Hugging Face Hub, na primeira carga, para a revisão fixada. Em produção, recomenda-se o cache pré-populado e `HF_HUB_OFFLINE=1` |

Por coerência com o portão de licença do ADR-008, o backend é registrado com `license_opt_in=true`. Escolher `factcg` é o opt-in explícito do operador, e isso aparece na proveniência.

## 4. Requisitos operacionais (estimativas, a medir no ambiente)

- **FATO (ADR-014 §5, runner do GitHub, CPU, FP32):** RSS de pico de cerca de 3,2 GB e cerca de 5,4 s de modelo por caso de cerca de 730 tokens na avaliação em lote.
- **INFERÊNCIA:**
  - cada afirmação do `/v1/check` gera até 3 pares (trechos ≤ 600 caracteres);
  - o custo por requisição cresce linearmente com afirmações × trechos;
  - 4 GB de RAM é o mínimo prudente por processo;
  - a latência deve ser medida antes de definir SLOs.
- **Imagem e cache:** a imagem padrão não inclui `torch` nem os pesos (cerca de 1,7 GB). O modo `factcg` exige uma imagem ou um ambiente com o extra `nli` e o cache do modelo.
- **Concorrência:** o modelo é carregado uma vez por processo e protegido por trava. O controle de requisições pesadas existente (`load_control.py`) continua valendo.

## 5. Limitações

1. **Idioma:** o FactCG foi treinado e avaliado em inglês. O desempenho em português **não foi medido**; quem vai medi-lo é o RGC.
2. **Caminho servido não medido:** a acurácia do `/v1/check` com `factcg` é desconhecida até uma avaliação pré-registrada no DEV. **O TEST do LLM-AggreFact já foi lido uma vez para o FactCG** (STATUS, 2026-12-04). Uma nova leitura exige outro pré-registro e uma decisão do mantenedor.
3. **Contradição:** continua dependendo só das regras. O FactCG não detecta contradição.
4. **Sem cobertura lexical:** no modo `factcg`, um trecho parafraseado pode ser aceito como suporte. Essa é a intenção, mas também é um risco de suporte falso, a medir.
5. **Recursos:** precisa de vários GB de RAM e de CPU. A latência é maior que a do modo `rules`.

## 6. Alternativas consideradas

| Alternativa | Motivo da rejeição |
|---|---|
| FactCG dentro do `ConservativeStanceDetector` atual | A cobertura lexical de 80% anularia a maior parte do ganho; o resultado seria próximo da linha de base por regras |
| FactCG decide sozinho, sem as regras de contradição | Perderia contradições numéricas e de data que as regras detectam de forma determinística |
| FactCG produz CONTRADICTS quando a pontuação é baixa | "Não sustentado" não é contradição; geraria REFUTED falsos |
| Ligar por padrão | Muda o comportamento e o custo de todas as instalações sem medição do caminho servido |
| Usar no `/v1/verify` | Essa rota recebe os stances do chamador por contrato (ADR-009, ADR-011) |

## 7. Decisões do mantenedor (2026-12-18)

Respostas escritas do mantenedor às três perguntas, cada uma com a opção recomendada. Registro: [DEC-039](../DECISIONS-APPROVED.md#dec-039--factcg-como-componente-opcional-de-stance-adr-015).

1. **Cobertura lexical no modo `factcg`:** dispensa aceita **como opção experimental**. Vale só quando o operador escolhe `factcg`; o modo `rules` e o valor de `MIN_SUPPORT_COVERAGE` não mudam. A ressalva vale até a medição pré-registrada do item 3.
2. **Status desta ADR:** Proposed → **Accepted**.
3. **Medição do caminho servido:** autorizado **preparar** o pré-registro de uma medição **só no DEV** do `/v1/check` com `factcg`. A execução depende de nova aprovação do mantenedor sobre o texto do pré-registro. O TEST não é usado.

Estas decisões não autorizam afirmar acurácia do caminho servido, ligar o FactCG por padrão nem alterar limiares.

## 8. Consequências

- **Positivas:**
  - o projeto passa a oferecer, por opção, um componente de suporte com desempenho público reproduzido;
  - a autoridade do Judge, as regras, os contratos e os resultados ficam inalterados.
- **Negativas:**
  - mais uma configuração para operar;
  - dependência opcional pesada;
  - acurácia do caminho servido ainda desconhecida.
