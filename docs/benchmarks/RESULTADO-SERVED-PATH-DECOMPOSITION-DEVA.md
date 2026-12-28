# Resultado: decomposição da perda do caminho servido no DEV-A

Data: 2026-12-28. Pré-registro: `docs/benchmarks/PREREG-SERVED-PATH-DECOMPOSITION-DEVA.md`
(aprovado em 2026-12-21). Registro autorizado pelo mantenedor em 2026-12-28.

Legenda: **FATO** (verificado no relatório ou no repositório), **INFERÊNCIA**, **HIPÓTESE**.

> **Resultado: o controle de implementação não passou. Nenhuma decomposição foi
> calculada para publicação.** Conforme o pré-registro (§2), o estudo para e relata só a
> divergência. Não é resultado no TEST, não mede o produto e não integra a evidência
> científica da v0.9.0.

## 1. Execução

| Item | Valor |
|---|---|
| Workflow | `phase1b-dev-served-path-decomposition.yml`, run `51005382209`, disparo manual na `main` (`f0bfef1`) em 2026-12-22 |
| Parâmetros | `c0_control = official-score-cache`; baseline `46191173647` (conferida pela run: `head_sha 53fbf4ed`) |
| Aprovação | Environment `international-benchmark-maintainer-approval`, pelo mantenedor |
| Tentativa 1 (2026-12-28) | o plano passou. A parte `dev-0001` falhou ao baixar o `punkt_tab` (HTTP 503, `Backend.max_conn reached`), antes de qualquer inferência ou agregação. As outras 30 partes foram canceladas pelo `fail-fast` |
| Tentativa 2 (2026-12-28) | as 31 partes repetidas e o job de avaliação concluíram com sucesso (12:31 UTC). Pelo pré-registro (§6), uma falha técnica antes de qualquer agregação pode ser repetida |
| Código servido | árvore `src/ayorai_attractor` = `93edf1ffd93a009c6fea89f0727fad849e23d96d` (congelada) |
| Divisão DEV-A/DEV-B | `split_mapping_sha256` = `dedfaf3dde07720b8f88692668c8c14bedf02a48e9ad6e614a9fdbce48939f69` |
| Casos | 15.186 do DEV-A (11.512 da classe 1); 15.179 do DEV-B excluídos antes de qualquer requisição |
| Artefato | `served-path-decomposition-deva`, digest `sha256:57bd4176cad4599af07a5e56d075c6f42cf75abb7b4413cf87cf0888a6ba49fe`. Contém só agregados (`instance_level_output_published = false`) |
| Integridade | `report_sha256` = `ce417b53af3c846f52da09e16c217b9ad65682d91bfd80fdbbf9b6b8f4466780`, conferido contra o JSON canônico |

## 2. Controle de implementação (pré-registro, §2)

**Regra:** a decisão binária de A4 não pode diferir da do C0 em mais de 0,5% dos casos de
nenhum dataset. A comparação é caso a caso, contra o cache oficial.

| Dataset | Discordância A4 × C0 | Casos em que a guarda de instrução atuou | Discordância fora desses casos (informativa) |
|---|---:|---:|---:|
| AggreFact-CNN | 0,435% | 1 | 0% |
| **AggreFact-XSum** | **0,514%** | 3 | 0% |
| ClaimVerify | 0,183% | 2 | 0% |
| ExpertQA | 0,212% | 4 | 0,159% |
| FactCheck-GPT | 0% | 0 | 0% |
| Lfqa | 0,296% | 3 | 0% |
| RAGTruth | 0,275% | 25 | 0% |
| Reveal | 0% | 0 | 0% |
| TofuEval-MediaS | 0% | 0 | 0% |
| TofuEval-MeetB | 0% | 0 | 0% |
| Wice | 0% | 0 | 0% |

- **FATO.** Em AggreFact-XSum, a discordância é de 0,514%, acima do limite de 0,5%. O relatório traz `passed = false` e `decomposition_reported = false`.
- **FATO.** O relatório não contém métricas dos braços F, A1, A2 e A3. Ele não traz BA, sensibilidade, especificidade nem a parcela da perda atribuída a cada componente.
- **FATO.** A última coluna conta só as discordâncias em que a guarda de instrução **não** atuou. Ela vale zero em todos os datasets menos ExpertQA. Portanto, todas as discordâncias de AggreFact-XSum ocorreram em casos em que a guarda atuou. Pelo código (`implementation_control`), essa coluna é informativa e não altera a regra.
- **INFERÊNCIA.** O pré-registro mantém a guarda de instrução ligada em todos os braços, inclusive no A4, e o C0 oficial não tem essa guarda. A divergência parece vir dessa diferença de desenho do controle, e não de um erro na implementação dos braços.
  - A frequência derivada é de 2 casos em 389 em XSum.
  - Essa explicação foi formulada depois de ver o resultado. Ela não muda a regra nem autoriza reinterpretar o estudo.

## 3. Consequências

- **Nada publicado:** pelo pré-registro (§2), nenhuma decomposição é publicada.
- **Sem repetição:** a execução conta como a única (§6). Repeti-la, ou corrigir o controle (por exemplo, desligar a guarda no A4 ou excluir os casos em que ela atua), exigiria um novo pré-registro aprovado pelo mantenedor antes de qualquer execução.
- **Medição anterior intacta:** a medição do caminho servido de 2026-12-20 ([RESULTADO-SERVED-PATH-FACTCG-DEVA.md](RESULTADO-SERVED-PATH-FACTCG-DEVA.md)) não é afetada. A causa da perda de 9,39 pp entre o caminho servido e o FactCG isolado continua sem decomposição medida.
- **Inalterados:** limiares, regras do Judge, Golden, RGC e código servido.

## 4. Custos registrados (FATO, do relatório)

| Braço | Requisições | Latência média (s) | p95 da parte mais lenta (s) |
|---|---:|---:|---:|
| F | 15.186 | 1,92 | 4,54 |
| A1 | 15.186 | 0,15 | 1,64 |
| A2 | 15.186 | 0,0075 | 0,015 |
| A3 | 15.186 | 4,08 | 12,45 |
| A4 | 15.186 | 0,45 | 5,35 |

Foram 61.456 inferências do modelo. O pico de memória foi de 4.473 MB, e a carga do modelo levou no máximo 5,6 s.

A guarda de instrução atuou em 5 casos no F, 6 no A1, 5 no A2, 34 no A3 e 38 no A4.
