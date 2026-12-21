# Resultado — auditoria de uma resposta de IA sobre um contrato público

> Gerado por `demonstrar.py` a partir de `cenario.json`; não edite à mão. Cenário
> sintético (município, empresa, valores e datas fictícios). Demonstração do
> funcionamento, **não** medição de acurácia.

## A resposta auditada

**Pergunta:** Resuma a contratação da reforma da Escola Municipal Jardim das Flores.

**Resposta da IA:** A Construtora Vale Firme Ltda. venceu a concorrência para reformar a Escola Municipal Jardim das Flores. O contrato foi assinado em 12 de março de 2026, tem valor global de R$ 1.850.000,00 e prazo de execução de 180 dias. Cinco empresas apresentaram propostas. A obra inclui a construção de uma quadra coberta.

**Documentos fornecidos:** `extrato-contrato-047-2026`, `ata-sessao-publica` (texto enviado pelo cliente; por isso o teto do veredito é `supported`).

## O que o ATTRACTOR respondeu

| # | Afirmação | Esperado | Veredito do ATTRACTOR | Confere? |
|---|---|---|---|---|
| 1 | A Construtora Vale Firme Ltda. venceu a concorrência. | apoiada (a ata registra a vitória) | apoiada (uma fonte) | sim |
| 2 | O contrato foi assinado em 12 de março de 2026. | apoiada (o extrato traz a data de assinatura) | sem evidência (abstenção) | **não** |
| 3 | O valor global do contrato é de R$ 1.850.000,00. | apoiada (o extrato e a ata trazem o valor) | sem evidência (abstenção) | **não** |
| 4 | O prazo de execução é de 180 dias. | refutada (o extrato diz 240 dias) | refutada | sim |
| 5 | Cinco empresas apresentaram propostas. | refutada (a ata diz três empresas) | sem evidência (abstenção) | **não** |
| 6 | A obra inclui a construção de uma quadra coberta. | sem evidência (nenhum documento menciona quadra) | sem evidência (abstenção) | sim |

**Conferem com o esperado:** 3 de 6.

## A evidência de cada veredito

Cada veredito traz o trecho usado, sua posição no documento (caracteres) e a
postura de cada trecho. O `trace_id` identifica a verificação e é reproduzível:
`chk_f304f9c8c0272d0d10969846ba44ef83`.

**1. A Construtora Vale Firme Ltda. venceu a concorrência.** → apoiada (uma fonte)

- `ata-sessao-publica`, caracteres 0–288: apoia
- `extrato-contrato-047-2026`, caracteres 0–259: neutro

**2. O contrato foi assinado em 12 de março de 2026.** → sem evidência (abstenção)
(motivo da abstenção: `insufficient_evidence`)

- `extrato-contrato-047-2026`, caracteres 0–259: neutro
- `ata-sessao-publica`, caracteres 0–288: neutro

**3. O valor global do contrato é de R$ 1.850.000,00.** → sem evidência (abstenção)
(motivo da abstenção: `insufficient_evidence`)

- `extrato-contrato-047-2026`, caracteres 0–259: neutro
- `ata-sessao-publica`, caracteres 0–288: neutro

**4. O prazo de execução é de 180 dias.** → refutada

- `extrato-contrato-047-2026`, caracteres 0–259: contradiz

**5. Cinco empresas apresentaram propostas.** → sem evidência (abstenção)
(motivo da abstenção: `insufficient_evidence`)

- `ata-sessao-publica`, caracteres 0–288: neutro

**6. A obra inclui a construção de uma quadra coberta.** → sem evidência (abstenção)
(motivo da abstenção: `no_relevant_passage`)

- nenhum trecho relacionado nos documentos

## Identidade da verificação

| Componente | Versão |
|---|---|
| `version` | `document-check-5` |
| `trace_identity` | `document-check-trace-3` |
| `claim_extractor` | `caller` |
| `passage_selection` | `lexical-top3+best-per-document/max600` |
| `stance_detector` | `stance_detector.conservative/2(min_coverage=0.8;inner=stance_detector.rule/17)` |
| `judge` | `ADR-002` |
| `source_independence` | `normalized-content+word5-containment>=0.8` |

| Documento | SHA-256 |
|---|---|
| `extrato-contrato-047-2026` | `dc21ccec3e45a3285ba6754e5dfab683b911b4125c61f9e099aa1f683d064498` |
| `ata-sessao-publica` | `fb735916d0e2c73473078c2485fdeeb114c39b0cf8211bb4a718e82c7b505218` |
