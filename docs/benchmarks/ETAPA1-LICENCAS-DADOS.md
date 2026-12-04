# Etapa 1 — Verificação de licenças dos dados e modelos de treino

**Data:** 2026-12-04
**Escopo:** dados e modelos usados pela receita oficial de treino do FactCG-DBT. Esta é a
receita que o T0 reproduz.
**Natureza:** levantamento técnico. Não é parecer jurídico. Itens marcados como risco
exigem decisão do mantenedor e, para uso comercial, revisão jurídica.

Legenda: **FATO** (verificado, com fonte), **INFERÊNCIA**, **A VERIFICAR**.

## 1. O que a receita oficial usa

**FATO.** Fonte: `train.sh` em https://github.com/derenlei/FactCG (licença MIT).

**Etapa 1** (`data/training_stage1/`):
- `anli_minicheck`
- `CG2C_hotpot_qa_rbt_mnli_failed`
- `CG2C_musique_minhop3_rbt_mnli_failed`
- `minicheck_c2d`

**Etapa 2** (`data/training_stage2/`), partindo do checkpoint da etapa 1:
- `CG2C_doc`
- `minicheck_d2c`

**Parâmetros:**
- modelo base: `microsoft/deberta-v3-large`;
- no máximo 500.000 exemplos por dataset.
- Segundo o artigo (arXiv 2501.17144, seção 6), lido pelo espelho do Hugging Face Papers
  porque o arxiv.org não responde deste ambiente: 1 época por etapa, batch 2, acumulação 8
  e taxa de aprendizado 1e-5.

**Arquivos no repositório:** os JSON acima estão em `data/` do repositório do FactCG.
- A página do GitHub mostrou o link "View all files", então a listagem pode estar
  incompleta.
- Tamanhos e hashes **a verificar** no momento do download.

## 2. Licenças

| Item | Origem | Licença | Situação | Fonte |
|---|---|---|---|---|
| DeBERTa-v3-large (modelo base) | Microsoft | MIT | **FATO** | cartão do modelo no Hugging Face |
| Código do FactCG e pasta `data/` | Microsoft Responsible AI, autores do FactCG | MIT (repositório) | **FATO** para o repositório; ver as linhas abaixo para os dados de origem | `LICENSE` do repositório |
| `anli_minicheck` (subconjunto do ANLI usado pelo MiniCheck) | ANLI (Meta) | **CC BY-NC 4.0** (não comercial) | **FATO** para o ANLI (cartão `facebook/anli`). **FATO:** cerca de 21 mil exemplos do treino do ANLI, escolhidos entre os que os modelos erraram durante a construção do ANLI (artigo do MiniCheck, seção 3.3) | huggingface.co/datasets/facebook/anli |
| `CG2C_hotpot_qa_*` | Derivado do HotpotQA | **CC BY-SA 4.0** (compartilha igual) | **FATO** para o HotpotQA | huggingface.co/datasets/hotpotqa/hotpot_qa |
| `CG2C_musique_*` | Derivado do MuSiQue | CC BY 4.0 | **FATO** | github.com/StonyBrookNLP/musique |
| Filtro dos dados CG2C-MHQA | RoBERTa-large-MNLI, usado só para filtrar | MIT (modelo) | **FATO** (artigo, nota 2). Não entra no treino. | artigo, seção 5.1 |
| `minicheck_c2d`, `minicheck_d2c` | MiniCheck, dados sintéticos | MIT | **FATO** (cartão do dataset). **FATO:** gerados com GPT-4, com decomposição por GPT-3.5 (artigo do MiniCheck, arXiv 2404.10774, seção 3) | cartão `lytang/C2D-and-D2C-MiniCheck` e artigo |
| `CG2C_doc` | Documentos do D2C do MiniCheck, afirmações e negativos gerados por LLM | MIT (repositório) | **FATO:** "we use the same documents from its D2C dataset" (seção 5.2). Qual LLM gerou **a verificar** (o artigo diz só "LLMs"). | artigo, seção 5.2 |
| `Wice_Connected_Reasoning/WiCE_CoRe.json` | Construído do WiCE do LLM-AggreFact | — | **FATO:** conjunto de análise, não de treino (seção 7.1). Está fora do `train.sh`. | artigo, seção 7.1 |

## 3. Riscos

### R1. ANLI é não comercial (alto, para uso comercial)

- **FATO.** O ANLI tem licença CC BY-NC 4.0, e a receita oficial usa um subconjunto dele.
- **INFERÊNCIA.**
  - Um modelo treinado com esses dados pode herdar a restrição não comercial. O
    entendimento jurídico sobre pesos treinados com dados NC não é pacífico.
  - O FactCG publicado (MIT) também foi treinado com esse subconjunto; isso não remove o
    risco para o AYORAI.
- **Opções:**
  - **T0 (reprodução fiel):** com ANLI, só para pesquisa. O checkpoint é marcado
    "uso não comercial" e não vai para o produto.
  - **T0b (base comercial):** a mesma receita sem `anli_minicheck`. É a candidata a base de
    um modelo próprio de uso comercial.
- **Decisão do mantenedor.**

### R2. HotpotQA é compartilha igual (médio)

- **FATO.** O HotpotQA tem licença CC BY-SA 4.0.
- **INFERÊNCIA.**
  - Dados derivados do HotpotQA (CG2C-MHQA), se redistribuídos, devem manter a CC BY-SA.
  - Se o SA se estende aos pesos é questão em aberto.
  - Sem redistribuir os dados, o risco é menor.
- **Medida:** não publicar dados derivados. Registrar atribuição.

### R3. Termos do LLM que gerou os dados sintéticos (médio)

- **FATO.** Os dados C2D e D2C do MiniCheck foram gerados com GPT-4 (OpenAI), segundo o
  artigo do MiniCheck, seção 3.
- **A VERIFICAR:**
  - qual LLM gerou as afirmações e os negativos do CG2C-Doc (o artigo do FactCG diz só
    "LLMs");
  - os termos de uso da OpenAI vigentes na época da geração e hoje, sobre usar saídas
    para treinar outro modelo.
- **INFERÊNCIA.** Os termos da OpenAI já restringiram o uso de saídas para desenvolver
  modelos concorrentes. Um verificador de 0,4B provavelmente não é concorrente de um LLM,
  mas isso exige leitura dos termos e, para uso comercial, revisão jurídica.
- O cartão MIT cobre o dataset, mas não necessariamente os termos do gerador.

### R4. Contaminação com o LLM-AggreFact (alto, para a validade científica)

- **FATO.** Os termos do LLM-AggreFact proíbem treinar com ele (DEC-024).
- **FATO.** O `WiCE_CoRe.json` vem do WiCE do LLM-AggreFact. Fica fora do treino em
  qualquer cenário.
- **INFERÊNCIA.**
  - Os documentos do D2C (e, portanto, do CG2C-Doc) e as fontes do LLM-AggreFact podem
    vir dos mesmos corpora públicos: notícias, Wikipédia, reuniões.
- **Medida obrigatória antes de qualquer treino:** checagem N0 ampliada.
  - 13-gramas de cada arquivo de treino contra os documentos do DEV e do TEST;
  - feita no job protegido, com saída só agregada;
  - documentos com sobreposição são removidos do treino; os casos de avaliação não mudam.

### R5. MuSiQue: uso de IDs reservados (baixo)

- **FATO.** O README do MuSiQue pede não usar certas questões de origem listadas em
  `dev_test_singlehop_questions_v1.0.json`.
- **A VERIFICAR:** se os dados CG2C do MuSiQue partem só do treino do MuSiQue.

## 4. Pendências antes do pré-registro final do T0

1. **Decisão do mantenedor:** T0 com ANLI (só pesquisa), T0b sem ANLI, ou os dois.
2. Fixar o commit do repositório FactCG e o SHA-256 de cada arquivo de `data/`.
3. Identificar o LLM gerador do CG2C-Doc e ler os termos de uso das saídas do GPT-4 e desse gerador (R3).
4. Rodar a checagem N0 ampliada (R4).
