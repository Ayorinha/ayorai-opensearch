# Proveniência de artefatos de release

Este documento distingue controles configurados de evidências observadas e mantém registros por versão. A seção v0.6.0 é histórica; as seções v0.8.0 e v0.9.0 registram a tag, a GitHub Release, os workflows e o registro do Zenodo observados.

## Verificação registrada da v0.6.0 — 2026-10-25

- **Versão e origem:** tag `v0.6.0`, commit de origem `6fcdb7d5e5ad1df19aa1d531fec07805b0c5545a`.
- **Execução CI:** [run 40022675628](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/40022675628).
- **Artefato CI:** `distributions-6fcdb7d5e5ad1df19aa1d531fec07805b0c5545a`; o manifesto `SHA256SUMS.txt` foi verificado localmente com `sha256sum -c SHA256SUMS.txt`, e ambos os arquivos retornaram `OK`.
- **Source distribution:** `ayorai_opensearch-0.6.0.tar.gz` — SHA-256 `bc375060cdefcfcdba0a21c9255b1896d20c837d02502fb0f3073e4070fc1614`.
- **Wheel:** `ayorai_opensearch-0.6.0-py3-none-any.whl` — SHA-256 `e9b453765c77103273b3d41465025476e29bbee1458d2addd28ef1c728b9466c`.
- **ZIP do Zenodo:** MD5 `84d6957c27c827db2740ca53eae2a03f`; a revisão automatizada registrada em 2026-10-25 informa correspondência com o zipball da tag `v0.6.0`. Essa conferência é automatizada e não independente.
- **GitHub Release:** publicada em 2026-10-24T00:41:49Z (data oficial da versão: 2026-10-23); atualmente contém três anexos da tentativa 2 do run CI #2109 (ver atualização de 2026-10-26 abaixo).
- **Retenção do artefato de CI:** expiração informada em 2027-01-22 UTC.

A frase histórica de que o artefato consultado pertencia a um SHA antigo não se aplica a este registro: o artefato identificado acima foi gerado no run indicado para o SHA exato da tag `v0.6.0`. Os hashes do sdist e do wheel foram recalculados contra o manifesto baixado. A conferência do MD5 do ZIP do Zenodo permanece atribuída à revisão automatizada indicada, não a uma auditoria independente.

### Atualização de 2026-10-26

- **Tentativas do CI:** o run #2109 ([`40022675628`](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/40022675628)) teve a tentativa 1 iniciada em 2026-10-23T20:53:23Z e a tentativa 2 iniciada em 2026-10-24T00:52:50Z, após a publicação da release. O artefato `distributions-6fcdb7d5e5ad1df19aa1d531fec07805b0c5545a` listado atualmente foi criado em 2026-10-24T00:53:04Z, na tentativa 2; o digest do ZIP desse artefato de CI é `sha256:5cffef81ec559f7f6c523dc9af7dd46b5907029cc6ca2a29f6426056179f697a` (identifica o ZIP, não o sdist nem o wheel individualmente). Os hashes descritos no bloco anterior correspondem a essa tentativa.
- **Hashes da descrição original:** a primeira versão da descrição da release registrava `040c4021…` (sdist) e `6486c8d5…` (wheel), correspondentes a uma compilação anterior. Não há evidência suficiente neste registro para afirmar por que o artefato da tentativa 1 deixou de estar listado.
- **Anexos da release:** em 2026-10-26 o mantenedor anexou à GitHub Release o sdist, o wheel e o `SHA256SUMS.txt` da tentativa 2 e atualizou o bloco de hashes da descrição, com nota explicativa. O SHA-256 do manifesto anexado é `4a7b285083710adef9aab2f34666ca0874b7e6f8baba2a16b82aaa6736ee31d5`.
- **Verificação dos anexos publicados:** em 2026-10-26 os três anexos foram baixados da release e `sha256sum -c SHA256SUMS.txt` retornou `OK` para `ayorai_opensearch-0.6.0.tar.gz` e `ayorai_opensearch-0.6.0-py3-none-any.whl`.
- **Reprodutibilidade:** experimento local do mantenedor confirmou que dois builds do mesmo commit sem `SOURCE_DATE_EPOCH` produzem hashes diferentes. Com `SOURCE_DATE_EPOCH` derivado do timestamp do commit, o wheel ficou idêntico; o sdist gerado pelo setuptools continuou variando porque os mtimes dos arquivos do checkout e o cabeçalho gzip afetam os bytes, sem diferença de conteúdo. Um repack com entradas ordenadas, timestamps normalizados, uid/gid zerados e gzip com `mtime` fixo produziu sdist idêntico em dois builds, instalável. A correção correspondente no CI permanece trabalho futuro: este registro não afirma que o CI atual produz builds reprodutíveis.

## Build de distribuição no CI

A workflow de CI inclui um job de empacotamento que constrói o source distribution (sdist) e o wheel a partir do checkout testado, calcula SHA-256 para cada artefato e publica os arquivos e o manifesto de hashes como artefatos da execução de CI. Os hashes demonstram a integridade dos arquivos daquele build; por si só, não constituem assinatura, atestado de proveniência ou prova de publicação.

Para cada execução, a evidência esperada é:

- SHA do commit testado e URL da execução de CI;
- arquivo sdist e arquivo wheel gerados pelo comando python -m build;
- SHA256SUMS.txt com os hashes SHA-256 dos dois artefatos;
- artefatos retidos na execução de CI, identificados pelo SHA do commit.

Nenhum hash de artefato é declarado neste documento antes de o job executar. O build do CI não cria tag, GitHub Release, publicação em índice de pacotes ou registro DOI.

## Controles adicionais de endurecimento de release

Os itens seguintes continuam sendo requisitos futuros e não são declarados como implementados por esta PR:

1. SLSA provenance: integrar workflow geradora apropriada e publicar os hashes dos artefatos como subjects do atestado.
2. OpenTimestamps: gerar prova .ots do conjunto de artefatos e anexá-la à release autorizada.
3. SBOM: gerar e anexar SBOM para cada conjunto de artefatos.
4. Assinaturas: assinar os artefatos e publicar metadados de verificação.
5. Replayabilidade: manter commit de origem, hashes, SBOM, proveniência e provas temporais juntos para verificação independente.

## Estado registrado para v0.6.0 (histórico)

A v0.6.0 está publicada e a tag `v0.6.0` aponta para o SHA de origem registrado acima. O artefato CI e o manifesto de hashes foram baixados e verificados. O DOI de versão e o DOI de conceito estão registrados em `CITATION.cff`; não houve criação ou alteração de tag, release ou DOI nesta atualização.


## Verificação registrada da v0.8.0 — 2026-11-21

- **Versão:** `v0.8.0`; data oficial da versão: 2026-11-13.
- **Tag e commit:** `v0.8.0` aponta para `92ea5eb86b69724b05834d98c326e8315bb6b655`. A verificação de assinatura do commit retornada pelo GitHub é `verified: true`, motivo `valid`; o autor registrado no payload é ANDERSON AYORA <ayora.anderson@gmail.com>.
- **GitHub Release:** publicada em 2026-11-13T12:51:50Z; [página oficial da release](https://github.com/Ayorinha/ayorai-opensearch/releases/tag/v0.8.0). A consulta da release retornou zero assets anexados.
- **Workflows da tag:** [CI 43419722784](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/43419722784), [Security 43419722670](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/43419722670) e [CodeQL 43419722631](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/43419722631) concluíram com sucesso no SHA exato da tag. O job `build-distributions` passou; o artefato de distribuição foi listado pelo GitHub Actions como `distributions-92ea5eb86b69724b05834d98c326e8315bb6b655-attempt-1` (366.214 bytes) na consulta de 2026-11-21. Este documento não declara hashes individuais de sdist/wheel sem conferência dos arquivos e do manifesto.
- **Zenodo:** não foi confirmado um depósito de versão v0.8.0 nem um Version DOI específico até 2026-11-21. O DOI de conceito permanece `10.5281/zenodo.23125082`; o Version DOI confirmado da versão anterior v0.7.0 é `10.5281/zenodo.24045951`. O DOI da v0.8.0 deve ser acrescentado somente após o Zenodo efetivamente publicar o registro.
- **Citação:** `CITATION.cff` mantém o campo `doi` apontando para o DOI de conceito e conserva o identificador de versão v0.7.0. A ausência do DOI v0.8.0 não deve ser preenchida com placeholder nem com o DOI de conceito duplicado.
- **Correção em 2026-12-28:** o Zenodo publicou o registro da v0.8.0 em 2026-11-13, cinco segundos depois da GitHub Release. O DOI de versão é `10.5281/zenodo.24196688`, e o registro tem vínculo com `tree/v0.8.0` e status `published` (consulta `GET https://zenodo.org/api/records/24196688`). O item "Zenodo" acima registra uma consulta incompleta. O `CITATION.cff` passa a listar esse DOI.

Esta seção registra metadados verificáveis da release, não cria nem publica DOI, não altera tag ou GitHub Release e não afirma validação científica ou prontidão de produção.

## Verificação registrada da v0.9.0 — 2026-12-30

- **Versão:** `v0.9.0`; data oficial da versão: 2026-12-24, mantida por decisão do mantenedor de 2026-12-28.
- **Tag e commit:** `v0.9.0` é uma tag leve que aponta para `33180b94ea5389a546f098eee33bbc25808810d9`, o merge da PR #751. A tag foi criada pela interface web da GitHub Release e não tem assinatura pessoal do mantenedor. A verificação do commit retornada pelo GitHub é `verified: true`, motivo `valid`.
- **GitHub Release:** publicada em 2026-12-29T14:06:28Z pela conta do mantenedor, marcada como *latest* e não como pre-release; [página oficial da release](https://github.com/Ayorinha/ayorai-opensearch/releases/tag/v0.9.0). A descrição é igual a `docs/release/v0.9.0.md` no commit da versão.
- **Anexos observados em 2026-12-30:** `ayorai_opensearch-0.9.0.tar.gz`, com digest `sha256:2d07fb4d1bc1e69ac15a1bf93adacdb54e7d5997c9eb2a4a3178a596b45f3e0b`, igual ao do CI. O wheel e o `SHA256SUMS.txt` ainda não estavam anexados.
- **Workflows do commit:** [CI 52305582563](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/52305582563), [Security 52305582567](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/52305582567) e [CodeQL 52305582550](https://github.com/Ayorinha/ayorai-opensearch/actions/runs/52305582550), disparados pelo push na `main`, concluíram com sucesso no SHA exato da tag. A criação da tag pela interface web não disparou novos workflows.
- **Distribuições:** o artefato `distributions-33180b94ea5389a546f098eee33bbc25808810d9-attempt-1` traz:
  - `ayorai_opensearch-0.9.0.tar.gz` — SHA-256 `2d07fb4d1bc1e69ac15a1bf93adacdb54e7d5997c9eb2a4a3178a596b45f3e0b`;
  - `ayorai_opensearch-0.9.0-py3-none-any.whl` — SHA-256 `7b0b6e81d0a1c81ab55ac42911a36c1d5b3d5c88d07c457120ae187c6e261f8e`.

  O `SHA256SUMS.txt` do artefato confere (`sha256sum -c`). Uma reconstrução fora do CI, com `SOURCE_DATE_EPOCH=1798464731` e os mesmos passos do job, produziu os mesmos dois SHA-256. Essa reconstrução é automatizada e não independente.
- **Atestação:** o GitHub tem uma atestação SLSA v1 para cada um dos dois digests. O bundle Sigstore cobre os dois arquivos, cita o commit `33180b94…` e a execução `52305582563/attempts/1`, e tem entrada no log de transparência do Rekor.
- **Zenodo:** DOI de versão `10.5281/zenodo.25757208`, registrado em 2026-12-29, versão `v0.9.0`, licença Apache-2.0, autor Ayora, Anderson Leon, com vínculo `isSupplementTo` para `tree/v0.9.0` (consulta `GET https://zenodo.org/api/records/25757208`, em 2026-12-30). O arquivo depositado é `Ayorinha/ayorai-opensearch-v0.9.0.zip`, MD5 `a3c2cfc228607d6b35b31b719bad6693`. O DOI de conceito continua `10.5281/zenodo.23125082`.
- **Citação:** `CITATION.cff` mantém o campo `doi` no DOI de conceito e passa a listar o DOI de versão da v0.9.0.

Esta seção registra metadados verificáveis da release, não cria nem publica DOI, não altera tag ou GitHub Release e não afirma validação científica ou prontidão de produção.
