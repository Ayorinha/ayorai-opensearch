# Governance

[Português](#governança-resumo-em-português) · English

## 1. Nature of the project

AYORAI ATTRACTOR is an **individual, independent research project**, authored by **Anderson Leon Ayora**. He is the project's author, maintainer and responsible party.

- The project is not owned by any employer, company or institution, and it is not an institutional project of any of them. It must not be presented as such.
- Any future collaboration, pilot or agreement with a third party does not transfer authorship or intellectual property by itself. Any such collaboration is stated in writing and in public only when the maintainer authorizes it.
- The verifiable record of authorship and prior intellectual property is in [docs/AUTHORSHIP.md](docs/AUTHORSHIP.md) and [docs/legal/PRIOR-IP-RECORD.md](docs/legal/PRIOR-IP-RECORD.md).

## 2. Roles

| Role | Who | Authority |
|---|---|---|
| Maintainer | Anderson Leon Ayora ([@Ayorinha](https://github.com/Ayorinha)) | Sole authority on merges, releases, tags, publications, licensing, and methodological and governance decisions |
| Contributors | Anyone, through pull requests and issues | Propose changes; no merge or release authority |
| Annotators, reviewers and adjudicators of the RGC benchmark | People invited under the protocol, one person per role | Only the tasks the protocol assigns to them |

Contributions may be prepared with the help of automated tools, under the maintainer's supervision, review and responsibility ([AGENTS.md](AGENTS.md)).

## 3. How decisions are made and recorded

- **Architecture:** Architecture Decision Records in [docs/adr/](docs/adr/README.md). Accepted ADRs change only through a new ADR.
- **Maintainer decisions:** dated entries in [docs/DECISIONS-APPROVED.md](docs/DECISIONS-APPROVED.md). Open questions go in [docs/DECISIONS-PENDING.md](docs/DECISIONS-PENDING.md).
- **Scientific protocols:** pre-registered. Frozen protocols change only through dated amendments approved by the maintainer ([docs/eval/](docs/eval/)).
- **Protected artifacts:** Judge rules, Golden sets, frozen hashes, captured sources and release notes require explicit authorization before any change ([AGENTS.md §4](AGENTS.md)).
- **Pull requests:** one coherent task per pull request. Required checks must pass on the exact commit, and the history is not rewritten.

## 4. Scientific integrity

- Results are published whether positive or negative.
- Exploratory results are never presented as confirmatory.
- Test sets are read only under a pre-registered protocol, and are not reused for tuning.
- Thresholds, metrics and analysis plans are fixed before the confirmatory run. They are not changed afterwards to improve a result.
- Hidden benchmark cases are created, seen and labeled only by people, under the protocol. Automated tools never see or label them.
- The project does not claim validation, certification, partnership or endorsement without verifiable evidence.

## 5. Independence from funders and sponsors

- Funding, sponsorship or in-kind support does **not** grant any control over results, labels, protocols, publication or the project's roadmap.
- Funding does not buy the right to suppress or delay a result.
- Support is disclosed publicly once accepted, with the funder's name and the purpose of the support. It is not disclosed while still a negotiation or an application.
- Funds received for this open-source project are used only for the purposes declared for this project.
- Work funded under an open-source commitment is released under an open license.
- No funder, employer or partner is listed as owner, co-author or maintainer unless they actually hold that role and the maintainer has stated it in writing.

## 6. License and continuity

- Code is licensed under [Apache-2.0](LICENSE). Any change of license requires an explicit, public decision by the maintainer.
- Every release is archived with a DOI ([CITATION.cff](CITATION.cff)), so published versions stay available and citable.
- The project currently has a single maintainer. Adding maintainers requires a written decision recorded in [docs/DECISIONS-APPROVED.md](docs/DECISIONS-APPROVED.md).

## 7. Conduct and security

- [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) applies to every project space.
- Vulnerabilities are reported privately as described in [SECURITY.md](SECURITY.md).

---

## Governança: resumo em português

- O AYORAI ATTRACTOR é uma **pesquisa individual e independente**, de autoria e responsabilidade de **Anderson Leon Ayora**, mantenedor e única autoridade sobre merges, releases, publicações, licença e decisões metodológicas.
- O projeto não pertence a nenhum empregador, empresa ou instituição, e não é projeto institucional de nenhum deles.
- Colaborações, pilotos ou acordos futuros não transferem autoria nem propriedade intelectual por si sós.
- As decisões são registradas em ADRs, em `docs/DECISIONS-APPROVED.md` e em emendas datadas aos protocolos pré-registrados.
- Os resultados são publicados sejam positivos ou negativos. Os casos ocultos do benchmark são vistos e rotulados só por pessoas.
- **Nenhum financiador ou patrocinador controla resultados, rótulos, protocolos, publicações ou o roteiro do projeto.** Os recursos recebidos para este projeto aberto são usados só nas finalidades declaradas para ele. O apoio é divulgado publicamente depois de aceito.
