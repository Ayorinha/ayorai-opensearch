# Preparação da próxima release (proposta: v0.9.0)

**Estado:** preparação técnica concluída em 2026-11-21 sobre a `main` @ `a91da0f` e atualizada em 2026-12-22 sobre a `main` @ `3c656f8` (merge da #719). **Nenhuma tag, release, notas oficiais (`docs/release/`) nem DOI foram criados:** isso é decisão e ato do mantenedor (AGENTS.md §§1 e 4). Este documento reúne o que entra, a compatibilidade, as evidências e os passos restantes.

## 1. Número da versão

Desde a v0.8.0 (tag `92ea5eb`, 2026-11-13) entraram 73 PRs na `main` até `3c656f8` (números de PR distintos nos títulos dos commits de `v0.8.0..3c656f8`). Há rotas novas (`POST /v2/audit`, `GET /ready`, `GET /metrics`), mudanças de comportamento no `/v1/check` e uma mudança incompatível no corpo das respostas 422 (ver §3). Pela convenção do projeto (0.x, com mudanças de comportamento documentadas), **propõe-se v0.9.0**. A decisão é do mantenedor.

## 2. O que entra

Resumo do `[Unreleased]` do `CHANGELOG.md`, que é a fonte completa:

| Área | Principais mudanças |
|---|---|
| Verificação | Todo documento relevante chega à adjudicação (document-check-3); cópias e quase-duplicatas não contam como fontes independentes (document-check-4); texto do cliente não chega a `verified` (document-check-5); detector de stance por regras v9 a v13; ADR-011 fixa a família de regras do Judge por rota |
| API | `POST /v2/audit`; rastro `r2-v4` com `adjudication_sha256`; erros de provider sem URL interna; limite de requisições pesadas (503), opcionalmente por host; `GET /ready` e `GET /metrics` |
| Trilha de auditoria | Dono por rastro, `r2-v3`, HMAC externo exigível, rotação de chave, retenção, cadeia de sequência com checkpoint externo, transação desfeita em erro |
| RGC (sem resultado) | Runner `rgc-eval/0.14.0`: snapshots E5, interpretador isolado, IC e teste de H1 por componente, IC de kappa por componente (DEC-022), texto superado por retificação excluído |
| AYORAI-PT-NLI | Integração de inferência EuroBERT com falha fechada (ADR-008); sem modelo treinado, sem ligação com a API |
| Operação | Compose endurecido; métricas, alertas, SLOs propostos; homologação local; medição de capacidade |
| *Depois de 2026-11-21* | |
| Autenticação e tenant | Escopos, expiração e revogação sem reinício das chaves (ADR-012, DEC-031); tenant distinto de principal (ADR-013, DEC-032) |
| Trilha de auditoria | ADR-010 fases 2 e 3: log Merkle com checkpoints assinados e registro verificável do `/v1/verify` (#623); verificação da trilha, idempotência auditada e cliente de testemunha C2SP (#634) |
| API | 422 sem o valor rejeitado em todas as rotas (DEC-039, #718); padrão de texto não vazio igual no servidor e no JSON Schema (#700) |
| Detector por regras | v14 a v20: ano ou data de outro evento não refuta; unidades da mesma grandeza comparadas; valor por ano em orações separadas; campo rotulado; contagem de empresas; atributo de um número só da sua frase |
| FactCG opcional (ADR-015) | `ATTRACTOR_STANCE_BACKEND=factcg`, desligado por padrão; imagem opcional `docker/Dockerfile.factcg`. O padrão continua `rules` |
| Benchmarks (sem afirmação de acurácia do produto) | Avaliação única no TEST do LLM-AggreFact: C0 75,62 de BA macro, reproduzindo a linha publicada do FactCG; C10 rejeitada (ADR-014). Caminho servido no DEV-A, descritivo: regras 56,88, FactCG servido 64,75. Decomposição pré-registrada e implementada, ainda não executada |
| Imagem e implantação | Base `python:3.12-slim@sha256:d3483490…` nas duas imagens (#717); `deploy/` com Caddy, backup e restauração (#719), testado só localmente |

## 3. Compatibilidade: o que muda para quem já usa

| Mudança | Efeito para o cliente |
|---|---|
| `/v1/check` limitado a `supported` (document-check-5) | Texto enviado pelo cliente nunca chega a `verified`; só `server_retrieved` pode |
| Independência por conteúdo normalizado (document-check-4) | Documentos copiados contam como uma fonte: resultados antes `supported` podem virar `partially_supported` |
| Todos os documentos relevantes adjudicados (document-check-3) | Contradições antes ignoradas passam a aparecer: alguns `verified`/`supported` viram `conflicting` ou `refuted` |
| Detector v13 | Escala sem moeda é lida ("1,2 bilhão"); muda um caso do Golden v0.1 (11/30, referência aprovada) |
| Rastros `r2-v3`/`r2-v4` com dono | Rastro de outra chave devolve 404 |
| Rotas novas | Aditivas; `/ready` e `/metrics` ficam fora do OpenAPI |
| **422 sem `input`** (DEC-039) | **Incompatível:** quem lia `input` no corpo 422 deixa de recebê-lo. Status, `type`, `loc`, `msg`, `ctx` e a ordem dos erros não mudam; o OpenAPI também não |
| Escopos por chave (ADR-012) | Só para o arquivo de chaves `ATTRACTOR_API_KEYS_FILE`: sem o escopo da rota, 403. Chaves em `ATTRACTOR_API_KEYS_HMAC_SHA256` continuam com todos os escopos |
| Detector v14 a v20 | Correções de falsas contradições (v14 a v17, v20) e de comparações que faltavam (v18, v19): alguns resultados mudam entre `refuted`, abstenção e `supported`. Golden v0 7/30 e v0.1 11/30 inalterados |
| Imagem base nova | Mesmo CPython 3.12.16 e mesma plataforma; o lock instala com `--require-hashes` |

## 4. Evidências já registradas

| Gate | Evidência | Estado |
|---|---|---|
| CI na `main` | CI, Security, CodeQL, API Contract, Schemathesis, Dependency Review | Verde em cada merge deste ciclo |
| Testes | `pytest` no CI em Python 3.11, 3.12 e 3.13 | Verde; localmente 2.629 passaram em 2026-11-21 e 4.231 (2 ignorados) em `3c656f8`, em 2026-12-22 |
| Golden | `scripts/reproduce.py` | v0 7/30 e v0.1 11/30, referências aprovadas; Judge 6/6. Repetido em `3c656f8` (2026-12-22) com o mesmo resultado |
| Segurança estática | Bandit, pip-audit, Grype, CodeQL | Sem achados no ambiente do produto |
| Build reproduzível no CI | Dupla build idêntica no job `build-distributions` | Passa em cada execução |
| **Reprodução independente** | §5 abaixo | Confirmada para `main` @ `f1c7621`; precisa ser repetida no commit da versão |
| Proveniência SLSA | Atestações assinadas pelo CI e registradas no Rekor | Existem para os digests de §5 |
| Homologação local | [audit/HOMOLOGATION-LOCAL-2026-11-21.md](../audit/HOMOLOGATION-LOCAL-2026-11-21.md) | 16/16, reinício, restauração, detecção de adulteração |
| Pilha de produção | [../../deploy/README.md](../../deploy/README.md), "What was tested" | HTTPS, redirecionamento, 413 no proxy, backup e restauração com `verify_all()` válido, em `localhost` (2026-12-22) |
| Capacidade | [benchmarks/CAPACITY-2026-11-21.md](../benchmarks/CAPACITY-2026-11-21.md) | Medida localmente |
| Observabilidade | [observability/SLO-AND-ALERTS.md](../observability/SLO-AND-ALERTS.md) | Métricas, alertas e SLOs propostos |

## 5. Reprodução independente da distribuição (2026-11-21)

O objetivo foi confirmar que os artefatos do CI podem ser reconstruídos fora do CI, byte a byte.

1. **Alvo:** `main` @ `f1c76214e311341b330a6edac1504dff152b99eb`, execução de CI `44937661768`, job `build-distributions`, `SOURCE_DATE_EPOCH=1795287001`.
2. **Reconstrução:** checkout limpo do mesmo commit, em outra máquina; Python 3.12; `python -m build --sdist --wheel` com o mesmo `SOURCE_DATE_EPOCH` (setuptools 84.2.1 resolvido pelo isolamento de build); sdist normalizado com `scripts/normalize_sdist.py`.
3. **Resultado:** SHA-256 idênticos aos registrados no log do CI.

   | Artefato | SHA-256 (CI e reconstrução) |
   |---|---|
   | `ayorai_opensearch-0.8.0-py3-none-any.whl` | `cee8057c89916acdf4797ac90ffefb3d33b41d0ae9bd73da80a00e30d5fe613f` |
   | `ayorai_opensearch-0.8.0.tar.gz` | `376b1529cc04fb1d21142fa3f1891fe9096ad44c7188b52de3f734ff0399c4c3` |

4. **Proveniência:** a API do GitHub tem uma atestação in-toto de build provenance para cada um dos dois digests, assinada no CI (Sigstore público) e registrada no Rekor. A verificação criptográfica local com `gh attestation verify` não completou porque o ambiente usado não alcança os servidores do Sigstore. Ela deve ser repetida pelo mantenedor ou por quem consumir os artefatos:

```bash
gh attestation verify ayorai_opensearch-<versão>-py3-none-any.whl \
  --repo Ayorinha/ayorai-opensearch \
  --signer-workflow Ayorinha/ayorai-opensearch/.github/workflows/ci.yml
```

Para reconstruir e comparar qualquer versão:

```bash
git checkout <commit da tag>
export SOURCE_DATE_EPOCH="$(git log -1 --format=%ct)"
python -m build --sdist --wheel --outdir raw
python scripts/normalize_sdist.py raw/*.tar.gz out/$(basename raw/*.tar.gz)
cp raw/*.whl out/ && sha256sum out/*
```

## 6. Passos para publicar (mantenedor)

1. Decidir o número da versão (§1).
2. Rever com uma pessoa as PRs integradas sem revisão humana independente (`docs/STATUS.md`).
3. PR de versão: `pyproject.toml`, `src/ayorai_attractor/__init__.py`, `CITATION.cff`, cabeçalho datado do `CHANGELOG.md` e notas em `docs/release/v<versão>.md`, que é arquivo protegido e escrito ou aprovado pelo mantenedor.
4. Depois do merge e do CI verde no commit da versão: criar a tag assinada e a GitHub Release com os artefatos do job `build-distributions` e o `SHA256SUMS.txt`.
5. Verificar as atestações (§5) e anexar o resultado.
6. Registrar o DOI de versão no Zenodo e atualizar `CITATION.cff` e o `STATUS.md`.

## 7. O que esta release não afirma

- Nenhuma acurácia validada: o Golden está abaixo do baseline de classe majoritária e o RGC não está congelado.
- Nenhuma implantação de produção ou homologação real: a pilha de `deploy/` foi testada só localmente.
- Nenhuma afirmação sobre o FactCG no produto: ele é opcional, o padrão é `rules`, e a decomposição da perda do caminho servido ainda não foi executada.
- Nenhuma certificação ou conformidade legal.
- O AYORAI-PT-NLI não tem modelo treinado.
