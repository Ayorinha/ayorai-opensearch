# Pré-registro — decomposição da perda do caminho servido com FactCG, no DEV-A

**Estado:** PROPOSTO. Não aprovado. Nenhuma execução autorizada.

Redação autorizada pelo mantenedor em 2026-12-21. A execução depende da aprovação deste
texto (seção 10). Não altera o FactCG oficial, seus limiares, o protocolo
`factcg-deberta-official`, o código servido, os pré-registros anteriores, Judge, Golden,
RGC, TEST nem resultados registrados.

Legenda: **FATO** (verificado no repositório ou em relatório), **INFERÊNCIA**, **HIPÓTESE**.

## 1. Pergunta e natureza

- **FATO.** Na medição pré-registrada do caminho servido (run `50525928892`,
  `docs/benchmarks/RESULTADO-SERVED-PATH-FACTCG-DEVA.md`), o FactCG servido (F) teve BA
  macro de 64,75% e o FactCG isolado (C0) de 74,14%: o caminho servido perde 9,39 pp
  (IC95 8,00 a 10,77).
- **Pergunta:** quanto dessa perda vem de cada componente que o caminho servido acrescenta
  ao modelo isolado?
- **HIPÓTESES** (diagnóstico estrutural, não medido):
  1. **Leitura do documento:** o `/v1/check` passa ao FactCG no máximo 3 trechos de até
     600 caracteres, escolhidos por sobreposição lexical; o C0 lê o documento inteiro em
     janelas de até 550 palavras.
  2. **Precedência das regras:** uma contradição das regras prevalece sobre o FactCG, e um
     trecho que sustenta junto com outro que contradiz vira `conflicting`, que conta como
     classe 0.
  3. **Guarda numérica:** todo número da afirmação precisa aparecer no trecho, fora de
     aspas, para haver suporte.
- **Natureza: decomposição descritiva no DEV-A, não confirmatória.**
  - Nenhum braço é "escolhido" por este estudo. O resultado orienta qual hipótese de
    arquitetura vale testar, e esse teste exige dados ainda não usados (seção 9).
  - O DEV-A já foi lido por estudos anteriores, inclusive o do caminho servido. Como este
    estudo não seleciona candidata nem ajusta limiar ou parâmetro, a reutilização não
    introduz viés de seleção, mas o resultado continua sendo de DEV.
  - O DEV-B e o TEST não são lidos.

## 2. Braços (todos fixos antes da execução)

Todos usam o mesmo modelo (revisão `0430e3509dbd28d2dff7a117c0eae25359ff3e80`, arquivos
conferidos pelo SHA-256 fixado), o mesmo modelo de instrução, `max_length` 2048, limiar
0,5 e o Judge do ADR-002 do código congelado. Cada braço muda **um** componente em
relação a F, exceto o A4, que muda os três.

| Braço | Leitura do documento | Precedência das regras | Guarda numérica |
|---|---|---|---|
| **F** (referência) | servida: até 3 trechos de 600 caracteres, seleção lexical | sim | sim |
| **A1** | servida | **não** | sim |
| **A2** | servida | sim | **não** |
| **A3** | **janelas oficiais** (`chunk_factcg`, 550 palavras, documento inteiro) | sim | sim |
| **A4** (controle de implementação) | janelas oficiais | não | não |

- **A guarda de instrução fica ligada em todos os braços.** É salvaguarda de segurança
  contra texto que se dirige ao verificador e não entra na decomposição; o relatório conta
  quantas vezes ela atuou.
- **A3 e A4:** cada janela é uma evidência do mesmo documento; o Judge recebe todas as
  janelas como evidências, como recebe os trechos servidos.
- **A4 deve reproduzir o C0.** Sem regras e sem guarda numérica, sobre as janelas oficiais,
  A4 equivale ao C0 com o mapeamento da seção 4. É um **teste da implementação**, não uma
  métrica: se a decisão binária de A4 diferir da do C0 em mais de 0,5% dos casos de
  algum dataset, o estudo para antes de publicar qualquer decomposição e relata só a
  divergência.
- O código servido não muda. Os braços A1 a A4 são variantes do detector definidas só no
  script do estudo, com testes que provam que F é idêntico ao detector servido.

## 3. Dados

- LLM-AggreFact, DEV fixado da Phase 1b (manifesto `phase1b-dev-manifest-v3`, resolução
  de identidades da DEC-034).
- Partição: DEV-A da divisão `split_dev_a_b`. O `split_mapping_sha256` deve ser
  `dedfaf3dde07720b8f88692668c8c14bedf02a48e9ad6e614a9fdbce48939f69`, o mesmo da run
  `50525928892`; se não for, a execução para sem ler rótulos.
- **FATO.** O DEV-A tem 15.186 casos em 11 datasets.
- Rótulos e textos ficam cifrados durante toda a execução, como nas runs anteriores da
  Phase 1b. Nenhum texto, rótulo ou resultado por caso sai do runner.

## 4. Mapeamento do veredito para a classe binária

O mesmo da medição do caminho servido:

| Saída | Classe prevista |
|---|---|
| `verified`, `supported`, `partially_supported` | 1 |
| `refuted`, `conflicting`, abstenção (`verdict = null`) | 0 |
| Requisição recusada | 0, contada à parte |

## 5. Métricas e análise

- **Métrica:** BA macro, média simples dos 11 datasets.
- **Decomposição relatada:** para k = 1, 2, 3, Δk = BA(Ak) − BA(F), com IC95.
- **Também relatados, para F e cada braço:**
  - sensibilidade, especificidade, falso suporte e abstenção, macro, com IC95;
  - a diferença de especificidade em relação a F, com IC95;
  - BA por dataset;
  - a parte da perda F − C0 não explicada pela soma dos Δk (interação), sem IC;
  - número de casos em que cada componente mudou a decisão (de 1 para 0 e de 0 para 1);
  - número de atuações da guarda de instrução.
- **Intervalos:** bootstrap pareado, estratificado por dataset, 10.000 réplicas, semente
  `20261221`.
- **Sem regra de adoção.** Nenhum Δk "aprova" um braço. Um Δk com IC acima de zero indica
  que o componente custa acurácia neste DEV-A; não diz que removê-lo é seguro.
- **Salvaguarda de falso suporte:** se o limite inferior da queda de especificidade de um
  braço em relação a F passar de 10 pontos, o relatório marca **alerta de falso suporte**
  para esse braço.

## 6. Execução e custo

- **Implementação:** script e workflow próprios, em PR separada depois da aprovação deste
  texto, com testes que provam:
  - leitura só do DEV-A;
  - recusa sem a linha de aprovação;
  - F idêntico ao detector servido no SHA congelado;
  - nenhum texto, rótulo ou resultado por caso nos artefatos.
- **Workflow:** só por dispatch manual em `main`, atrás do Environment
  `international-benchmark-maintainer-approval`. Recusa rodar sem a aprovação, se o código
  do caminho servido ou os arquivos do modelo tiverem mudado desde o SHA congelado, ou se
  o estudo já tiver sido concluído.
- **Uma execução.** Uma falha técnica antes de qualquer agregação pode ser repetida; depois
  do relatório, não.
- **Custo (INFERÊNCIA):**
  - F, A1 e A2 usam os mesmos pares afirmação–trecho (cerca de 45 mil pares curtos): uma
    só inferência, algumas horas de CPU;
  - A3 e A4 usam os mesmos pares afirmação–janela: uma só inferência, da ordem da do C0
    (dezenas de horas de CPU, divididas em partes).
- **Cache do C0:** o controle do A4 compara com o cache da run `46191173647`, que expira
  em 2026-12-29. Se a execução ocorrer depois, o controle passa a comparar A4 com os
  agregados publicados do C0 por dataset (tolerância de 0,1 ponto de BA), sem
  comparação caso a caso.
- **Saída:** só agregados, retenção de 90 dias. Nada é publicado sem autorização do
  mantenedor.

## 7. O que este estudo não autoriza

- Não muda o caminho servido, os limiares, o número ou o tamanho dos trechos.
- Não liga o FactCG por padrão.
- Não permite ajustar nada com base no resultado e repetir no DEV-A como se fosse novo.
- Não autoriza leitura do DEV-B ou do TEST.
- Não autoriza afirmar acurácia em português: o LLM-AggreFact é em inglês.

## 8. Riscos declarados

- **Falso suporte:** remover a precedência das regras ou a guarda numérica pode aumentar o
  falso suporte. Por isso cada braço relata especificidade e falso suporte, e nenhum
  componente é removido do produto por este estudo.
- **Custo e latência:** a leitura por janelas oficiais custa ordens de grandeza mais que a
  leitura servida. O relatório inclui latência mediana e p95 por caso de F e A3.

## 9. Depois do estudo (decisão do mantenedor, não deste pré-registro)

Uma mudança de arquitetura sugerida por este estudo é uma hipótese nova e precisa de
confirmação em dados ainda não usados para a decisão. Alternativas, a decidir antes de
qualquer mudança:

1. um benchmark externo em inglês ainda não lido pelo projeto, com pré-registro próprio;
2. o benchmark RGC em português, depois do congelamento do protocolo e da anotação humana;
3. uma amostra nova, coletada e rotulada depois da decisão.

O DEV-B e o TEST do LLM-AggreFact já foram lidos e não servem para essa confirmação sem
nova decisão registrada.

## 10. Aprovação

A aprovação é feita pelo mantenedor, trocando a linha de estado por
`**Estado:** APROVADO pelo mantenedor em AAAA-MM-DD.` em um commit próprio, antes de
qualquer execução.
