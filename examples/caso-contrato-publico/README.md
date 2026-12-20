# Caso de uso: auditar a resposta de uma IA sobre um contrato público

**Em 2 minutos:** um assistente de IA resumiu a contratação de uma reforma escolar. O ATTRACTOR quebra o resumo em afirmações, confere cada uma contra os documentos oficiais fornecidos (o extrato do contrato e a ata da licitação) e devolve, para cada afirmação, um veredito, o trecho usado como evidência e a versão exata das regras que decidiram. Quem revisa não precisa confiar na explicação da IA: vê o que foi conferido e onde.

Tudo aqui é **sintético**: o município, a empresa, a escola, os valores e as datas são fictícios. Esta é uma demonstração do funcionamento, **não uma medição de acurácia**. São seis afirmações, e o resultado esperado de cada uma foi definido no próprio cenário a partir do texto dos documentos.

## Rodar

```bash
pip install -e .
python examples/caso-contrato-publico/demonstrar.py
```

O script chama o `/v1/check` real, dentro do próprio processo, com o detector de regras padrão. Nada sai da máquina. O resultado vai para [`RESULTADO.md`](RESULTADO.md). A suíte de testes confere que esse arquivo corresponde à execução atual, então ele não fica desatualizado em silêncio.

## O que o resultado mostra

| Afirmação da IA | O que os documentos dizem | ATTRACTOR |
|---|---|---|
| A Construtora Vale Firme venceu | a ata registra a vitória | **apoiada**, com o trecho da ata |
| Valor global de R$ 1.850.000,00 | o extrato e a ata trazem o valor | **apoiada**, com o trecho do extrato |
| Prazo de 180 dias | o extrato diz 240 dias | **refutada**, com o trecho do extrato |
| Cinco empresas apresentaram propostas | a ata diz três | **refutada**, com o trecho da ata |
| A obra inclui uma quadra coberta | nenhum documento menciona | **sem evidência**: a IA inventou, e o sistema não confirma |
| Assinado em 12/03/2026 | o extrato traz essa data | **sem evidência**: limitação (ver abaixo) |

Conferem com o esperado: **5 de 6**. As divergências que restam ficam publicadas de propósito.

## O que esta demonstração revelou

A primeira versão (detector de regras v16) conferia **3 de 6** e tinha uma refutação falsa. Cada defeito tem uma correção própria, com testes que o fixam e casos de guarda que não podem mudar; os conjuntos Golden v0 e v0.1 continuam com o mesmo resultado. Estado no detector v19:

1. **D1 — Refutação falsa por data de outro evento (corrigido no v17).** A ata registra a data da sessão (20/02/2026), e o sistema a comparava com a data de assinatura do contrato (12/03/2026), refutando uma afirmação verdadeira. Agora duas datas diferentes só se contradizem quando as frases tratam do mesmo evento: palavras como "foi", anos e nomes de meses não bastam para isso. "O contrato foi assinado em 15 de março" continua refutando "assinado em 12 de março".
2. **D2 — Valor em campo "Rótulo: valor" (corrigido no v18).** "Valor global: R$ 1.850.000,00" não era lido como apoio, porque o sistema ligava o valor da afirmação à palavra "contrato" e o do extrato à palavra "global". Agora o mesmo valor, na mesma moeda, sob um rótulo que a afirmação usa, confirma. A regra só confirma, nunca refuta: "o valor da multa" e "o valor do contrato" também dividem a palavra "valor" e são fatos diferentes.
3. **D3 — Contagem de empresas (corrigido no v19).** O número "três" era lido, mas não como contagem de empresas, então não havia o que comparar com "cinco". "Empresas" passou a ser um substantivo contável, como "funcionários" e "clientes".

**Limitação conhecida:** a afirmação sobre a data de assinatura fica sem evidência, não refutada. O extrato diz "Assinatura: 12 de março de 2026" e a afirmação diz "assinado". O filtro de auditoria exige que 80% das palavras da afirmação apareçam no trecho, e "assinado" e "assinatura" são palavras diferentes para ele. Aceitar variações de uma palavra também juntaria "contratado" e "contratante", que num contrato são partes diferentes; por isso depende de decisão do mantenedor.

A abstenção não afirma que algo é falso; diz que os documentos não bastam para decidir. A refutação falsa é diferente: é um erro.

## Como ler o veredito

- **apoiada (uma fonte):** um documento independente confirma. Com dois ou mais documentos independentes, sobe para `supported`. `verified` fica reservado a evidência que o próprio servidor obteve, com proveniência completa (ADR-002).
- **refutada:** um trecho contradiz a afirmação.
- **conflitante:** um trecho apoia e outro contradiz.
- **sem evidência (abstenção):** os documentos não estabelecem a afirmação.

O veredito é decidido por regras determinísticas e versionadas (o Judge do ADR-002), não por um modelo de linguagem. A tabela "Identidade da verificação" do `RESULTADO.md` registra a versão de cada componente e o SHA-256 de cada documento. Com o mesmo cenário e a mesma versão, o `trace_id` se repete.
