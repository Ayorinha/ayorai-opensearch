# Revalidação documental do RGC PT-BR — 2026-12-05

Revisão por ferramenta automatizada, publicada pelo mantenedor.

**Natureza:** revisão estática e documental, sem execução do benchmark.  
**Base auditada:** `main` em `7fea0adf3426817d1802cdf718160c3a3bce9d41`.  
**Escopo:** conferir a linhagem #269, o estado dos documentos normativos, a coerência entre pré-registro, protocolo, runner e propostas de emenda.  
**Limite:** esta nota não aprova decisões, não altera artefatos protegidos e não constitui validação científica ou externa.

## 1. Estado Git confirmado

- PR #269 está fechada sem merge, em Draft histórico, head `f161c14b1bf196dd111e176ac04907d6eaa7f1f3`.
- A discussão da #269 contém três comentários, todos do mantenedor, registrando o refinamento de M-01 a M-03, o conflito concreto de baseline M-11 e a substituição pela #272.
- Não há reviews submetidas nem threads inline na #269.
- A #269 não deve ser reaberta nem reproduzida: sua função histórica foi sucedida pela #272 e pela linhagem documental posterior.
- Na base auditada, os workflows de push CI, Security e CodeQL foram concluídos com sucesso: runs 47415764694, 47415765122 e 47415764764.
- PR #643 continua aberta e Draft, head `cc299989d596f94fdc336d77fce05e56ec72ca5d`, base registrada `194e1ef26a5d800949d527a18edb1b454b675bba`, `mergeable=false`. Os sete workflows consultados para seu head concluíram com sucesso; isso não elimina o bloqueio de divergência da base nem substitui revisão.

## 2. Documentos normativos consultados

- `docs/eval/PREREGISTRATION-RGC-v1.md` — estado [PROPOSTO], Emenda 11 consolidada, sem Emenda 12 incorporada.
- `docs/eval/PROTOCOL-GOLDEN-V1.md` — status “em revisão pós-piloto; ainda não congelado”; Piloto 02 humano permanece pendente.
- `docs/eval/RUNNER-RGC-v1.md` — estado [PROPOSTO], exige congelamento formal e manifesto schema_version 2 antes de qualquer subcomando `run`.
- `docs/eval/AMENDMENT-PROPOSAL-2026-11-21-DEC-022.md` — continua proposta para inserção pelo mantenedor; não é texto normativo vigente.
- `AGENTS.md` — confirma que esses documentos e os artefatos Judge/Golden/manifests/hashes listados são protegidos e que agentes automatizados não criam, veem, revisam ou rotulam casos do Piloto 02 ou do conjunto definitivo.

## 3. Achados e interpretação

### 3.1 Baselines e H1

A Emenda 6 do pré-registro deve ser lida em conjunto com DEC-014: baseline B é a referência primária derivada exclusivamente da partição pública de desenvolvimento; baseline A é descritiva/oráculo na avaliação e não pode determinar H1. A divergência histórica apontada como M-11 na #269 é concreta e deve permanecer visível ao leitor; não se deve restaurar a redação antiga isoladamente.

A Emenda 11 delimita H1 e IC por componente. A leitura correta depende das decisões aprovadas DEC-021/023/027 e dos textos consolidados; não se deve substituir a inferência principal por testes de sensibilidade.

### 3.2 Kappa e exclusão RULE_GAP

O documento de proposta descreve K como o número de componentes com pelo menos um par elegível após exclusão dos pares RULE_GAP. A fixture de teste citada na proposta é evidência de comportamento de implementação, não aprovação automática da redação normativa. A clarificação continua dependente de decisão explícita do mantenedor e da inserção formal por emenda datada.

Não tratar (K_{D7}), (K_{H1}), (K_{\kappa}) e (K'_{H1}) como sinônimos: cada um pertence a um gate ou estimador distinto. A notação e a população de componentes devem ser definidas no texto antes de qualquer leitura de resultado.

### 3.3 D7 e completude

O runner pode verificar o inventário fornecido e aplicar o mínimo operacional previsto. Isso não prova que o inventário representa o universo completo de componentes elegíveis. A atestação de completude e a evidência de isolamento da partição oculta continuam dependências externas ao simples sucesso do código.

### 3.4 Piloto, anotação e congelamento

O Piloto 01 está documentado como descartado e sem execução do sistema. O Piloto 02 requer casos novos redigidos e anotados por humanos, sem consulta a assistentes/modelos, revisão de fontes oficiais e rastreabilidade. Agente automatizado não deve acessar, produzir, revisar ou rotular esses casos.

O gate de congelamento exige revisão humana do segundo piloto, decisão explícita e manifesto real vinculado aos hashes exatos. O exemplo JSON no runner é apenas esquema ilustrativo e não autoriza criar manifesto.

## 4. Pendências humanas — não resolvidas nesta revisão

1. Realizar o Piloto 02 exclusivamente por pessoas, nos termos do protocolo.
2. Obter segunda anotação independente e adjudicação humana.
3. Concluir revisão independente F-01.
4. Documentar proveniência, vigência, retificações e completude D7.
5. Apresentar ao mantenedor a clarificação proposta de (K_{\kappa}) para aceitar ou rejeitar.
6. Obter autorização explícita antes de inserir qualquer emenda nos documentos protegidos.
7. Somente após os gates anteriores, decidir se aprova e congela o protocolo.

## 5. Salvaguardas e não-alegações

Nesta revisão não foram abertos nem manipulados casos do piloto ou do benchmark, não houve rotulagem por IA, não foi executado Judge/ATTRACTOR/RGC sobre casos, não houve execução confirmatória, nem alteração de Judge, Golden, manifests, hashes, pré-registro ou protocolo. Não se declara benchmark RGC validado, protocolo congelado ou validação externa.

## 6. Próxima atividade documental segura

A próxima revisão automatizada pode comparar os textos históricos das emendas já aprovadas com as decisões correspondentes, apenas para produzir uma matriz de rastreabilidade em arquivo independente. Qualquer correção nos documentos protegidos permanece sujeita à autorização explícita do mantenedor.
