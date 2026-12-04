# Pré-registro — Etapa 1, T0: reprodução do treino do FactCG-DeBERTa-v3-Large

**Estado:** PROPOSTA, aguardando aprovação do mantenedor.

**Autorizações:**
- **Dada (2026-12-04):** elaborar este pré-registro e verificar as licenças dos dados. Em
  seguida, o mantenedor pediu que fosse feito o recomendável; as escolhas recomendadas estão
  nas seções 3, 4 e 7.
- **Não autorizado:** contratar GPU, baixar dados para treino, treinar ou fazer merge.

**Não altera:** os pesos oficiais do FactCG, Judge, Golden, RGC, limiares protegidos, outros
pré-registros nem resultados registrados.

## 1. Pergunta

O treino em duas etapas publicado pelo FactCG, executado por nós, produz um modelo
equivalente ao FactCG-DeBERTa-v3-Large oficial no DEV-A?

**Por que vem primeiro:**
- Todo experimento seguinte (T2 destilação, T3 LoRA) parte desta receita.
- Se o T0 não reproduz o modelo oficial, um ganho ou uma perda posterior não pode ser
  atribuído à mudança testada.

## 2. Natureza

- **Desenvolvimento**, com critério de equivalência fixado antes.
- **Dados de avaliação:** só o DEV-A.
- **Proibido usar:** DEV-B (já gasto pelo H1) e TEST (lido uma vez para o FactCG; ver a
  ADR-014).
- **Dados de treino:** nenhum exemplo do LLM-AggreFact (DEC-024).

## 3. Variantes

O motivo das duas variantes é a licença não comercial do ANLI (`ETAPA1-LICENCAS-DADOS.md`, R1).

| Variante | Dados | Uso permitido do checkpoint |
|---|---|---|
| **T0** (reprodução fiel) | Os seis conjuntos do `train.sh` oficial | Pesquisa, não comercial (ANLI é CC BY-NC 4.0) |
| **T0b** (base comercial) | Os mesmos, sem `anli_minicheck` | Candidato a base de modelo próprio, sujeito a R2 e R3 |

- **Escolha:** rodar T0 e T0b, com o mesmo código e a mesma semente.
- **O que isso mostra:**
  - o T0 diz se a receita reproduz;
  - o T0b diz quanto se perde sem o ANLI.

## 4. Congelado antes da execução

**Código:**
- repositório `derenlei/FactCG`, num commit fixado, com `train.py` e `train.sh`;
- qualquer adaptação (caminhos, registro, hash) fica num patch revisado, sem mudar a
  lógica de treino.

**Dados:**
- SHA-256 de cada arquivo de `data/training_stage1/` e `data/training_stage2/`;
- `Wice_Connected_Reasoning/` fica fora, porque vem do WiCE do LLM-AggreFact.

**Hiperparâmetros (os do `train.sh` e do artigo):**
- modelo base: `microsoft/deberta-v3-large`, com a revisão fixada;
- 1 época por etapa;
- batch 2, acumulação 8;
- taxa de aprendizado 1e-5;
- no máximo 500.000 exemplos por dataset;
- a etapa 2 parte do checkpoint final da etapa 1.

**Sementes:**
- **Primeira rodada:** uma semente por variante (semente 1).
- **Extensão, já fixada aqui:** as sementes 2 e 3 do T0 rodam só se o resultado da
  primeira rodada for inconclusivo (seção 7).
- Com uma só semente, o relatório declara que a variação entre sementes não foi medida.

**Ambiente:** versões de Python, PyTorch, transformers e CUDA, e modelo da GPU.

## 5. Antes do treino: checagem de contaminação (N0 ampliada)

- **Método:**
  - 13-gramas normalizados de cada documento e afirmação de treino contra os documentos e
    afirmações do DEV e do TEST do LLM-AggreFact;
  - roda no job protegido; a saída é só agregada (contagens por arquivo de treino e por
    dataset).
- **Regra:**
  - exemplos de treino com sobreposição acima do limiar da N0 são **removidos do treino**;
  - a lista removida fica cifrada;
  - os casos de avaliação nunca mudam.
- **Se a remoção passar de 5% de algum arquivo de treino:** parar e levar ao mantenedor
  antes de treinar.

## 6. Avaliação (DEV-A, protocolo C0)

**Leitura:** a oficial do FactCG (C0): janelas de 550 palavras, máximo entre janelas, FP32
e o mesmo `factcg_v2.FactCGScorer`.

**Comparação pareada no DEV-A:**
- os mesmos casos e a mesma leitura para o T0 e para o modelo oficial;
- os escores oficiais já em cache podem ser reutilizados se o hash conferir.

**Métricas:**
- **Primária:** BA macro com limiar fixo 0,5. É a condição que reproduz o número publicado
  no ranking (`docs/adr/ADR-014-factcg-c10-reading.md`, seção 4, PR #680).
- **Secundárias:**
  - BA macro com limiares por dataset ajustados por validação cruzada no DEV-A (Camada 1
    do Calibration V2);
  - AUROC macro;
  - BA por dataset.

## 7. Critério de reprodução (fixado agora)

- **Teste de equivalência (TOST):**
  - bootstrap pareado, estratificado por dataset, 10.000 réplicas;
  - semente a fixar na aprovação.
- **O T0 reproduz** se o IC90 da diferença T0 − oficial, em BA macro com limiar 0,5,
  estiver inteiro dentro de ±1,0 ponto **e** nenhum dataset diferir mais de 3 pontos.
- **Três desfechos possíveis com a semente 1:**
  - **reproduz:** o IC90 está inteiro dentro de ±1,0 e nenhum dataset passa de 3 pontos;
  - **não reproduz:** o IC90 está inteiro fora de ±1,0, ou algum dataset passa de 3
    pontos;
  - **inconclusivo:** qualquer outro caso. Rodam as sementes 2 e 3 do T0, e o critério é
    aplicado uma única vez à média das três, com o desvio entre sementes relatado.
- **Se não reproduzir:** a receita não é usada como base do T2 e do T3 até a diferença ser
  explicada.
- **T0b:** o mesmo protocolo, só descritivo. Relata quanto custa retirar o ANLI.

## 8. Saídas e preservação

**Checkpoints:**
- vão para um repositório privado do mantenedor no Hugging Face, um por variante e
  semente;
- cada um com o SHA-256 dos pesos.

**Registro de cada execução:**
- semente, versões, tempo de GPU e custo;
- logs de treino e hashes dos dados.

**Preservação:**
- os pesos oficiais do FactCG não são alterados nem substituídos;
- nada é publicado sem autorização do mantenedor.

## 9. Recursos (a decidir pelo mantenedor)

- **GPU:** o GitHub Actions do projeto só tem CPU.
- **Necessidade:** uma GPU com memória suficiente para o DeBERTa-v3-large com batch 2.
  - A memória exata e o tempo por época serão medidos num teste curto no próprio ambiente
    escolhido, antes do treino completo.
  - Nenhuma estimativa de preço é feita aqui.
- **Opções:**
  - Hugging Face Jobs;
  - GPU própria;
  - fornecedor brasileiro tecnicamente adequado (AGENTS.md §6.1).

## 10. Pendências para aprovar

1. **Já escolhido, a confirmar:**
   - T0 e T0b;
   - uma semente, com a extensão da seção 7;
   - margem de ±1,0 ponto.
2. Onde treinar e teto de custo (decisão do mantenedor).
3. Commit do repositório FactCG e SHA-256 dos arquivos de dados, fixados no download.
4. Termos de uso das saídas do GPT-4 e do gerador do CG2C-Doc (`docs/benchmarks/ETAPA1-LICENCAS-DADOS.md`, R3).

## 11. Aprovação

O mantenedor aprova trocando a linha de estado por
`**Estado:** APROVADO pelo mantenedor em AAAA-MM-DD.`, em commit próprio, depois que o
documento estiver no repositório e antes de qualquer treino.
