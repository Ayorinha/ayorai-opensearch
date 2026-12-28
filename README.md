<div align="center">

<p><img src="docs/assets/brand/ayorai-attractor-banner.png" alt="AYORAI ATTRACTOR" width="760"></p>

# AYORAI ATTRACTOR

### Auditoria técnica de respostas de inteligência artificial baseada em evidências

**Da afirmação à evidência. Da evidência a um resultado verificável.**

[![CI](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/ci.yml/badge.svg)](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/ci.yml)
[![Security](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/security.yml/badge.svg)](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/security.yml)
[![CodeQL](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/codeql.yml/badge.svg)](https://github.com/Ayorinha/ayorai-opensearch/actions/workflows/codeql.yml)
[![Licença Apache-2.0](https://img.shields.io/badge/licença-Apache--2.0-blue.svg)](LICENSE)
![Python](https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13-blue)
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23125082.svg)](https://doi.org/10.5281/zenodo.23125082)

**Versão atual:** `0.9.0` (24 dez. 2026) · [Release v0.9.0](https://github.com/Ayorinha/ayorai-opensearch/releases/tag/v0.9.0) · **DOI de versão v0.9.0:** registrado pelo Zenodo após a publicação da Release · [DOI da versão v0.8.0](https://doi.org/10.5281/zenodo.24196688) · [DOI de conceito](https://doi.org/10.5281/zenodo.23125082)

**Site oficial:** [ayorinha.github.io/ayorai-opensearch](https://ayorinha.github.io/ayorai-opensearch/) · [Guia de auditoria de inteligência artificial](https://ayorinha.github.io/ayorai-opensearch/auditoria-de-inteligencia-artificial/) · [Como detectar alucinações de IA](https://ayorinha.github.io/ayorai-opensearch/alucinacao-de-ia/)

**English:** [README.en.md](README.en.md) · [Governança](GOVERNANCE.md)

[Entenda o projeto](#o-que-é) · [Como funciona](#como-funciona) · [Estado e limites](#o-que-está-comprovado-hoje) · [Documentação](docs/INDEX.md) · [Instalação](#começar)

</div>

---

## O que é

O **AYORAI ATTRACTOR** é um projeto open source de engenharia para verificar respostas de inteligência artificial no nível de cada afirmação. Seu objetivo é tornar mais fácil examinar **o que foi afirmado, quais evidências foram usadas, como elas se relacionam com a afirmação e por que determinada classificação foi emitida**.

O problema que ele aborda é concreto: uma resposta pode parecer convincente e citar uma fonte sem que essa fonte sustente o que foi dito. Em contextos que exigem responsabilidade, não basta receber uma resposta fluente; é preciso poder inspecionar a relação entre afirmação e evidência.

O ATTRACTOR desenvolve uma abordagem estruturada para essa verificação. Ele não promete eliminar todas as alucinações nem provar que uma fonte externa é verdadeira.

## Como funciona

```mermaid
flowchart TD
    A["Resposta ou afirmação a verificar"] --> B["Identificação das afirmações"]
    B --> C["Evidências e proveniência"]
    C --> D["Análise: suporte, contradição ou neutralidade"]
    D --> E["Judge determinístico"]
    E --> F["Veredito segundo regras versionadas"]
    E --> G["Referências para inspeção e reprodução"]
```

1. **Delimitar a afirmação:** definir exatamente o que está sendo verificado.
2. **Relacionar evidências:** identificar fontes e trechos relevantes, preservando referências de proveniência disponíveis.
3. **Analisar a relação:** classificar se a evidência apoia, contradiz ou não esclarece a afirmação.
4. **Aplicar o Judge:** regras determinísticas versionadas selecionam o veredito final.
5. **Inspecionar e reproduzir:** consultar os artefatos e testes correspondentes para entender o resultado dentro dos limites definidos.

### A separação fundamental

> **Inteligência ≠ Autorização ≠ Execução**

Modelos podem auxiliar a análise. **Não são a autoridade do veredito final.** O Judge determinístico aplica o contrato explícito do sistema. A aplicação que consome o resultado também não deve transformar uma sugestão de modelo em decisão factual sem passar pelas regras previstas.

Os cinco vereditos do Judge 2.0 são: `SUPPORTED`, `PARTIALLY_SUPPORTED`, `UNVERIFIED`, `REFUTED` e `CONFLICTING`. A semântica completa está no [contrato e na rastreabilidade do Judge 2.0](docs/judge2/TRACEABILITY.md).

## Por que isso importa para auditoria

O ATTRACTOR busca tornar a verificação de respostas de IA mais **inspecionável, rastreável e reproduzível**, em vez de depender apenas de uma explicação em linguagem natural.

- **Rastreabilidade:** conectar a afirmação às evidências e às referências disponíveis.
- **Regras explícitas:** manter a decisão final separada da análise assistida por modelos.
- **Reprodutibilidade:** versionar regras, conjuntos de avaliação e artefatos relevantes.
- **Verificação técnica:** usar testes automatizados, regressões e verificações de segurança.
- **Limites declarados:** distinguir resultados medidos, funcionalidades implementadas e trabalho ainda em desenvolvimento.

Esses princípios podem apoiar pesquisas e projetos que necessitam avaliar respostas geradas por IA. A adequação a um uso real depende de validação no domínio, qualidade das fontes, configuração, controles operacionais e revisão humana.

## Novidades da v0.9.0 — 24 dez. 2026

A v0.9.0 é uma versão de produto, de segurança e de operação. **Não afirma acurácia do produto.** As notas completas estão em [docs/release/v0.9.0.md](docs/release/v0.9.0.md).

- **Verificação:** a nova rota `POST /v2/audit` faz busca e adjudicação de ponta a ponta. O `/v1/check` passa a adjudicar todos os documentos relevantes, não conta cópias como fontes independentes e não deixa texto do cliente chegar a `verified`. O detector de stance por regras foi da v9 à v20.
- **FactCG opcional (ADR-015):** `ATTRACTOR_STANCE_BACKEND=factcg`, desligado por padrão. O padrão continua `rules`.
- **Segurança e operação:**
  - chaves de API com escopos, tenant, trilha de auditoria verificável e respostas 422 sem o valor rejeitado (mudança incompatível; ver as notas);
  - `GET /ready` e `GET /metrics`;
  - implantação em servidor próprio (`deploy/`);
  - dependências corrigidas: transformers 5.25.1, PyYAML 6.0.5 (CVE-2026-142207) e `idna` 3.22.
- **Avaliação:**
  - avaliação única no TEST do LLM-AggreFact para o FactCG isolado (75,62 de BA macro);
  - medição descritiva do caminho servido no DEV-A;
  - a decomposição da perda do caminho servido não passou no controle de implementação, e nenhuma decomposição foi publicada.
- **Limites:** o protocolo RGC continua **[PROPOSTO]**. Não houve implantação real nem revisão humana independente, e não há certificação.

## Versão anterior: v0.8.0 — 13 nov. 2026

A v0.8.0 é uma versão de produto e de segurança da cadeia de dependências. **Não apresenta novo resultado confirmatório de acurácia**; os experimentos de benchmark desta versão são exploratórios em DEV, e o split TEST não foi utilizado.

- **API `POST /v1/check`:** verifica afirmações ou respostas de IA contra documentos enviados em texto ou PDF com camada de texto; as evidências incluem offsets e página. `UNVERIFIED` representa abstenção (#511).
- **API `POST /v1/fields`:** compara valores (dinheiro, data, CPF/CNPJ, número e texto) com um documento, com os resultados `conforme`, `divergente`, `ambiguo`, `ausente` e `invalido` (#511).
- **Rastreabilidade:** identidade do rastro vinculada às páginas em `/v1/check` (#516) e ao documento completo em `/v1/fields` (#515).
- **Segurança da cadeia:** auditoria estrita de dependências no CI (#533), ambiente NLI separado e SBOM CycloneDX (#536), ausência de persistência de credenciais GitHub em checkout de workflows (#538) e permissões de escrita por job (#540).
- **Experimentos DEV:** Emenda 2 do Learn then Test e reagregação exploratória pós-hoc (#488, #492), cache DEV cifrado (#496, #508) e ensemble E3 exploratório em DEV-A (#497, #503). Esses itens não constituem evidência confirmatória nem desempenho em produção.

A v0.8.0 não apresenta resultado confirmatório novo de acurácia. O repositório contém a avaliação interna PT-CP-Audit, descrita abaixo, mas o protocolo RGC ainda não está congelado e não há benchmark RGC PT-BR validado, validação externa independente ou certificação. Não se afirma conformidade regulatória automática. Consulte a [release v0.8.0](https://github.com/Ayorinha/ayorai-opensearch/releases/tag/v0.8.0) e o [Status técnico](docs/STATUS.md).

## O que está comprovado hoje

O repositório reúne implementação de verificação, contrato do Judge 2.0, testes de regressão e avaliações documentadas. Há resultados históricos documentados para Golden v0 e Golden v0.1, conjuntos sintéticos de desenvolvimento com corpus em inglês e consultas e afirmações majoritariamente em português. Os resultados devem ser interpretados sempre dentro da partição, protocolo e revisão de código indicados no relatório correspondente.

### Avaliação única no TEST oficial do LLM-AggreFact — FactCG (4 dez. 2026)

**Natureza:**
- avaliação confirmatória única, pré-registrada e aprovada pelo mantenedor
  ([pré-registro](docs/benchmarks/PREREG-FACTCG-C10-TEST.md));
- código, limiares e configuração congelados antes da execução, com limiares ajustados só
  no DEV-A;
- run `47268204947`;
- 29.320 linhas do TEST oficial (revisão `981dfd0b`).

**O que se comparou:** a leitura C10 (janelas de 1.000 palavras) e o C0, protocolo oficial
do FactCG-DeBERTa-v3-Large. O modelo é de terceiros (MIT) e foi usado sem alterar os pesos.

| Condição | C0 (FactCG oficial) | C10 | C10 − C0 (IC95) |
|---|---|---|---|
| Limiar fixo 0,5 (a condição do ranking) | **75,62%** | 75,08% | −0,54 (−1,30 a +0,20) |
| Limiar por dataset ajustado no DEV-A (primária do pré-registro) | **76,82%** | 76,55% | −0,26 (−0,97 a +0,43) |

**Resultado:**
- **A C10 não foi confirmada e foi rejeitada** ([ADR-014](docs/adr/ADR-014-factcg-c10-reading.md)).
- O C0 continua como baseline oficial.
- O ganho visto no DEV-B (+0,97) não se repetiu no TEST.

**Reprodução:** com limiar 0,5, o C0 medido aqui coincide com a linha publicada do
FactCG-DeBERTa-L em todos os 11 datasets (diferença máxima de 0,08 ponto). O pipeline de
avaliação do AYORAI reproduz o número público.

**Posição no ranking**, no snapshot arquivado em
[2026-11-07](docs/benchmarks/snapshots/LLM-AGGREFACT-LEADERBOARD-2026-11-07.md), com as
condições declaradas:

| Medição | BA macro | Posição na tabela (19 linhas) | Comparável ao ranking? |
|---|---|---|---|
| C0, limiar 0,5 | 75,62 | 14ª, empatado com FactCG-DeBERTa-L e Qwen2.5-72B (75,6) | Sim. É o mesmo modelo da linha publicada, remedido. |
| C10, limiar 0,5 | 75,08 | 16ª, entre Qwen2.5-72B (75,6) e MiniCheck-Flan-T5-L (75,0) | Sim, como variante de leitura |
| C0, limiar por dataset | 76,82 | Estaria em 9ª, entre Claude-3.5 Sonnet (77,2) e Clef Flash (76,6) | **Não.** Usa limiares ajustados por dataset, informação que a linha publicada não usa. |

**Como interpretar:**
- Nenhuma dessas medições é uma entrada nova do AYORAI no ranking. O modelo é o FactCG
  publicado, de outros autores, e nada foi submetido aos mantenedores do ranking.
- **Entre os modelos de até 1B da tabela,** o FactCG-DeBERTa-L (0,4B) continua o melhor.
- **Um modelo próprio do AYORAI** exige treino; é a Etapa 1, ainda em pré-registro e sem
  treino executado.

### Caminho servido do `/v1/check` com FactCG — DEV-A (20 dez. 2026)

**Natureza:**
- estimativa **descritiva** no DEV-A, pré-registrada
  ([pré-registro](docs/benchmarks/PREREG-SERVED-PATH-FACTCG-DEVA.md)); **não é** resultado
  no TEST nem acurácia geral do produto;
- run `50525928892`, 15.186 casos do DEV-A; nada foi selecionado nem ajustado com estes dados;
- mede o produto como ele é servido: divisão em trechos, seleção lexical, detector e Judge.

| Métrica (macro) | R (regras, padrão) | F (FactCG servido) | C0 (FactCG isolado) |
|---|---|---|---|
| Acurácia balanceada | 56,88% | **64,75%** | 74,14% |
| Especificidade | 97,55% | 90,93% | 74,35% |
| Falso suporte | 2,45% | 9,07% | 25,65% |
| Abstenção | 77,66% | 53,42% | — |

**Resultado:**
- **F é superior a R** pela regra pré-registrada: +7,87 pp (IC95 +6,70 a +9,03).
- A queda de especificidade (6,62 pp) ficou abaixo do limite de alerta de 10 pp.
- O caminho servido perde **9,39 pp** (IC95 8,00 a 10,77) em relação ao modelo isolado. A
  decomposição pré-registrada dessa perda foi executada em 2026-12-28 (run `51005382209`),
  mas o controle de implementação não passou (AggreFact-XSum, 0,514% de discordância
  contra o limite de 0,5%) e, conforme o pré-registro, nenhuma decomposição foi publicada
  ([resultado](docs/benchmarks/RESULTADO-SERVED-PATH-DECOMPOSITION-DEVA.md)).

Relatório completo: [RESULTADO-SERVED-PATH-FACTCG-DEVA.md](docs/benchmarks/RESULTADO-SERVED-PATH-FACTCG-DEVA.md).

### Histórico de avaliação — Calibration V2 (DEV, v0.7.0; 7 nov. 2026)

A primeira execução completa da avaliação Calibration V2 no conjunto **LLM-AggreFact (30.420 exemplos, 11 coortes)** foi concluída e documentada. O experimento foi dividido entre **DEV-A** (seleção e métricas probabilísticas cross-fitted) e **DEV-B** (análise LTT), com três modelos avaliados: FactCG, MiniCheck e mDeBERTa.

| Resultado | Observação |
|---|---|
| **FactCG selecionado** | BA cross-fitted de **74,68%** em DEV-A, pela média macro simples por dataset e conforme a regra de seleção registrada. |
| **Métricas probabilísticas de FactCG** | AUROC **0,8650** · AUPRC **0,9454** · Brier **0,1168** · ECE (15 bins) **0,0054**. |
| **Camada LTT em DEV-B** | **0/11 coortes certificadas** pela regra originalmente registrada. |
| **Curva de cobertura** | Análise **descritiva, não certificada**. Não substitui o resultado da regra original. |

FactCG, MiniCheck e mDeBERTa são modelos de terceiros (licença MIT), usados sem modificação dos pesos; o AYORAI contribui com o pipeline de avaliação, a calibração, o pré-registro e a infraestrutura. Créditos em [Componentes de terceiros](reports/benchmarks/2026-11-07-dev-calibration-v2/README.md#componentes-de-terceiros).

**Como interpretar:** estes são resultados de **DEV**, não de TEST, produção ou ranking. A BA de 74,68% é uma métrica cross-fitted de desenvolvimento, não uma estimativa de desempenho externo. A regra LTT original interrompeu a sequência no primeiro limiar inelegível (n inferior a 25); essa limitação metodológica está explicitada no relatório. A curva descritiva não deve ser divulgada como certificação. Como referência (não comparação direta, por ser outra partição): a linha de base por regras registrou BA de 49,2% no TEST.

A Emenda 2 ao pré-registro foi integrada na PR #488: limiares com menos de 25 respostas aceitas são pulados, sem serem tratados como rejeição ou não rejeição; o primeiro limiar elegível é testado e a sequência para na primeira não rejeição. A reaggregação dos mesmos artefatos DEV sob essa regra, registrada em 8 nov. 2026, é **exploratória e pós-hoc**: quatro coortes passaram pelo procedimento (RAGTruth, ClaimVerify, Lfqa e Reveal), enquanto sete não rejeitaram a hipótese nula no primeiro limiar testado. O resultado oficial da v0.7.0 permanece 0/11 pela regra original; nenhum resultado da reaggregação é certificação confirmatória. Consulte o [relatório exploratório e análise de poder LTT](reports/benchmarks/2026-11-08-phase1b-amendment-2-exploratory/README.md).

- [Relatório completo Calibration V2 — resultados e limitações](reports/benchmarks/2026-11-07-dev-calibration-v2/README.md)
- [Proveniência, execuções e hashes](reports/benchmarks/2026-11-07-dev-calibration-v2/PROVENANCE.md)
- [Relatório exploratório Amendment 2 — DEV e análise de poder LTT](reports/benchmarks/2026-11-08-phase1b-amendment-2-exploratory/README.md)
- [Status técnico atualizado](docs/STATUS.md)

**Há uma avaliação interna em português, mas ela não deve ser confundida com validação RGC ou validação externa.** O PT-CP-Audit reúne 152 casos sobre o Código Penal brasileiro. No split test só-manuais (n=40), v5→v6 reduziu apoio falso de 25,9% para 14,8% e elevou acurácia de 65,0% para 72,5%; o teste exato de McNemar pareado não foi significativo (p=0,453125). No test completo (n=68, incluindo mutações), acurácia passou de 76,5% para 83,8% e apoio falso de 17,1% para 9,8% (p=0,179688). São resultados internos, específicos do corpus e direcionais; não demonstram generalização externa nem validam o benchmark RGC. Consulte [PT-CP-Audit — resultados v5→v6](evals/pt-cp-audit/RESULTS.md). O conjunto LLM-AggreFact desta avaliação Calibration V2 é em inglês. O protocolo RGC permanece em desenvolvimento e não está congelado.

O projeto **não é apresentado como certificado**, não garante a detecção de toda alucinação e não comprova conformidade regulatória por si só. Hashes ajudam a verificar a integridade de artefatos; não provam a veracidade de seu conteúdo.

O [Status técnico](docs/STATUS.md) é a referência para entregas, verificações e limitações atuais; relatórios antigos descrevem somente a revisão e o commit a que se referem.

## Começar

**Veja funcionando:** [caso de uso — auditoria de uma resposta de IA sobre um contrato público](examples/caso-contrato-publico/README.md).

Requer Python 3.11, 3.12 ou 3.13.

```bash
git clone https://github.com/Ayorinha/ayorai-opensearch.git
cd ayorai-opensearch
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

No Windows, ative o ambiente virtual pelo mecanismo equivalente. Para avaliações opcionais que usam backends NLI, consulte o [guia de execução](docs/GUIA-PASSO-A-PASSO.md).

## Demonstração Docker: veredito e trilha de prova

O exemplo abaixo sobe a API localmente com o provedor determinístico
`mock` e autenticação por chave. O caso é **inteiramente sintético**:
a evidência é um fixture fornecido na própria requisição, não uma fonte
externa nem uma checagem de fato do mundo real.

Requer Docker, Python e `jq`.

```bash
# Gere uma chave de demonstração e um pepper independentes.
export ATTRACTOR_DEMO_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export ATTRACTOR_DEMO_PEPPER="$(python -c 'import secrets; print(secrets.token_hex(32))')"

# A API armazena somente o HMAC-SHA-256 da chave, nunca a chave em claro.
export ATTRACTOR_DEMO_KEY_DIGEST="$(
  ATTRACTOR_DEMO_KEY="$ATTRACTOR_DEMO_KEY" \
  ATTRACTOR_DEMO_PEPPER="$ATTRACTOR_DEMO_PEPPER" \
  python -c '
import hashlib, hmac, os
pepper = bytes.fromhex(os.environ["ATTRACTOR_DEMO_PEPPER"])
key = os.environ["ATTRACTOR_DEMO_KEY"].encode()
print(hmac.new(pepper, key, hashlib.sha256).hexdigest())
'
)"

# Construa a imagem e inicie o serviço apenas em loopback.
docker build -f docker/Dockerfile -t ayorai-attractor:local .
docker run -d --rm --name ayorai-attractor-demo \
  -p 127.0.0.1:8000:8000 \
  -e ATTRACTOR_PROVIDER=mock \
  -e ATTRACTOR_AUTH_MODE=api_key \
  -e ATTRACTOR_API_KEY_PEPPER="$ATTRACTOR_DEMO_PEPPER" \
  -e ATTRACTOR_API_KEYS_HMAC_SHA256="$ATTRACTOR_DEMO_KEY_DIGEST" \
  ayorai-attractor:local

# /health é público; os endpoints de operação exigem a chave.
curl -fsS http://127.0.0.1:8000/health | jq .

# Judge 2.0 recebe uma alegação e uma evidência sintéticas coincidentes.
# Os offsets são intervalos [início, fim) em pontos de código Unicode.
curl -fsS -X POST http://127.0.0.1:8000/v1/verify \
  -H "Authorization: Bearer $ATTRACTOR_DEMO_KEY" \
  -H "Content-Type: application/json" \
  --data-binary @- <<'JSON' | jq '.result | {
    decision_state,
    verdict,
    judge_rules_version,
    rule_trace,
    atoms,
    output_sha256
  }'
{
  "schema_version": "r2-a",
  "protocol_version": "r2-a",
  "claim_id": "demo-claim-001",
  "claim_text": "Fictional Atlas demo service launched in 2026.",
  "atoms": [
    {
      "id": "a1",
      "text": "Fictional Atlas demo service launched in 2026.",
      "start_offset": 0,
      "end_offset": 46
    }
  ],
  "evidence": [
    {
      "id": "e1",
      "claim_id": "demo-claim-001",
      "source_id": "source-demo-1",
      "source_location": "fixture://atlas-demo",
      "retrieved_at": "2026-11-04T12:00:00Z",
      "start_offset": 0,
      "end_offset": 46,
      "excerpt": "Fictional Atlas demo service launched in 2026.",
      "origin_id": "origin-demo-1"
    }
  ],
  "stances": [
    {
      "id": "s1",
      "atom_id": "a1",
      "evidence_id": "e1",
      "stance": "SUPPORTS"
    }
  ],
  "source_texts": {
    "source-demo-1": "Fictional Atlas demo service launched in 2026."
  }
}
JSON

# Encerre e remova o container de demonstração.
docker stop ayorai-attractor-demo
unset ATTRACTOR_DEMO_KEY ATTRACTOR_DEMO_PEPPER ATTRACTOR_DEMO_KEY_DIGEST
```

O resultado esperado para esse fixture é `DECIDED` com veredito
`SUPPORTED`. A resposta inclui a versão das regras, a trilha de regras
(`rule_trace`), os átomos com as evidências admitidas e o hash da saída
(`output_sha256`). O hash permite conferir a integridade do resultado;
não prova a veracidade da alegação nem a independência da evidência.

A rota `/v1/verify` aplica o Judge determinístico. Já `/v1/audit`
registra a trilha operacional do pipeline e declara explicitamente
`verdict_authority: not_adjudicated`; ela não substitui a verificação
formal. Para uso fora deste exemplo local, mantenha a autenticação
habilitada e gerencie chave e pepper como segredos distintos.

## Navegue pela documentação

A documentação foi organizada por finalidade para que cada leitor encontre o nível de detalhe adequado, sem transformar a página inicial em um inventário técnico.

- **Quero entender a solução:** [Visão geral da arquitetura](docs/ARCHITECTURE.md)
- **Quero instalar e executar:** [Guia passo a passo](docs/GUIA-PASSO-A-PASSO.md)
- **Quero verificar o estado real:** [Status técnico](docs/STATUS.md)
- **Quero conferir regras e decisões:** [Judge 2.0](docs/judge2/TRACEABILITY.md) · [Decisões de arquitetura](docs/adr/README.md)
- **Quero avaliar evidências, riscos e limites:** [Modelo de ameaças](docs/THREAT-MODEL.md) · [Considerações para o Brasil](docs/CONFORMIDADE-BRASIL.md)
- **Quero ler ou baixar o documento técnico completo:** [Documento técnico público AYORAI ATTRACTOR v1.1 (PDF)](docs/institutional/AYORAI-ATTRACTOR-Documento-Tecnico-v1.1.pdf)
- **Quero encontrar os documentos restantes:** [Índice completo da documentação](docs/INDEX.md)

## Projeto aberto e responsabilidade

O AYORAI ATTRACTOR é distribuído sob a licença [Apache-2.0](LICENSE). A documentação técnica e os artefatos de avaliação devem ser lidos considerando sua versão, escopo e limitações. O sistema apoia a análise; não substitui profissionais responsáveis, revisão humana, controles internos ou avaliação jurídica.

**Princípio do projeto:** toda conclusão relevante deve poder ser examinada à luz das evidências e das regras que a produziram.

<div align="center">

**AYORAI ATTRACTOR** · Evidência antes de conclusão.

</div>
