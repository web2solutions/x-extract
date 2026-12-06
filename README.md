# x-extract

Pipeline de extração usado só durante o desenvolvimento. Não roda dentro do produto e não abre o banco do produto.

Há três papéis. Só o resolver grava o change set.

- O coletor grava evidência: chave opaca, classe, localizador e trecho. Não escolhe o valor e não guarda a página.
- O extrator propõe um fato só quando o trecho está na evidência. Sem trecho, a proposta é recusada. Número de alimento não é alvo de treino. Um zero não é preenchido.
- O resolver resolve identidade, guarda conflito, calcula a estimativa de ciclo e aplica o name guard. Se o name guard falha, o change set inteiro é recusado.

A lista ordenada de fontes não fica neste repositório. A chave de uma fonte não é derivada do nome do host. A estimativa de ciclo é aritmética, não é um modelo, e não é uma oferta.

## Checagens

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/ruff check .
.venv/bin/mypy --strict src
.venv/bin/pytest
```
