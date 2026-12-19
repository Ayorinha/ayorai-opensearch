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
| Prazo de 180 dias | o extrato diz 240 dias | **refutada**, com o trecho do extrato |
| A obra inclui uma quadra coberta | nenhum documento menciona | **sem evidência**: a IA inventou, e o sistema não confirma |
| Assinado em 12/03/2026 | o extrato traz essa data | **refutada**: erro do ATTRACTOR (ver abaixo) |
| Valor global de R$ 1.850.000,00 | o extrato e a ata trazem o valor | **sem evidência**: limitação (ver abaixo) |
| Cinco empresas apresentaram propostas | a ata diz três | **sem evidência**: limitação (ver abaixo) |

Conferem com o esperado: **3 de 6**. As três divergências ficam publicadas de propósito.

## Limitações que esta demonstração revelou

1. **Refutação falsa por data de outro evento.** A ata registra a data da sessão (20/02/2026), e o sistema a compara com a data de assinatura do contrato (12/03/2026), refutando uma afirmação verdadeira. Pelo contrato do projeto, a data de outro evento não deveria contradizer (a mesma regra já vale para anos). É o erro mais grave dos três, porque um revisor pode descartar uma informação correta.
2. **Campos no formato "Rótulo: valor"** ("Valor global: R$ 1.850.000,00", "Assinatura: 12 de março de 2026") não são lidos como apoio. O resultado é abstenção, que é conservadora mas pouco útil em documentos administrativos.
3. **Números por extenso** ("três" contra "cinco") não são comparados. O resultado é abstenção, quando os documentos permitiriam refutar.

A abstenção não afirma que algo é falso; diz que os documentos não bastam para decidir. A refutação falsa é diferente: é um erro.

As correções dependem da medição pré-registrada do caminho servido (#701), que exige o código servido congelado. Quando forem feitas, o `RESULTADO.md` precisará ser regenerado, e o teste obriga isso.

## Como ler o veredito

- **apoiada (uma fonte):** um documento independente confirma. Com dois ou mais documentos independentes, sobe para `supported`. `verified` fica reservado a evidência que o próprio servidor obteve, com proveniência completa (ADR-002).
- **refutada:** um trecho contradiz a afirmação.
- **conflitante:** um trecho apoia e outro contradiz.
- **sem evidência (abstenção):** os documentos não estabelecem a afirmação.

O veredito é decidido por regras determinísticas e versionadas (o Judge do ADR-002), não por um modelo de linguagem. A tabela "Identidade da verificação" do `RESULTADO.md` registra a versão de cada componente e o SHA-256 de cada documento. Com o mesmo cenário e a mesma versão, o `trace_id` se repete.
