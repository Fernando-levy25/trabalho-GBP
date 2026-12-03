# Parte 2 — Prefixos IP e anúncios de rotas (Integrante 2)

Cadastra prefixos IPv4, liga cada um ao AS que o origina e faz o AS anunciar ou retirar o prefixo. A propagação entre os AS e a escolha da melhor rota ficam com o motor BGP (`RedeBGP`); este módulo valida, registra e dispara o evento. Os dados ficam em memória.

## Como rodar

```bash
python3 main_prefixos.py                 # demonstração (cenário AS 100 - 200 - 300)
python3 -m unittest test_prefixos -v     # testes
```

## Uso

```python
from cadastro_as import GerenciadorAS
from motor_bgp_provisorio import RedeBGP
from prefixos_anuncios import GerenciadorPrefixos

cadastro = GerenciadorAS()               # a mesma instância usada pelos outros módulos
cadastro.cadastrar_as(100)
bgp = RedeBGP(cadastro)
prefixos = GerenciadorPrefixos(bgp)

prefixos.cadastrar_prefixo("192.168.1.0/24", 100)
relatorio = prefixos.anunciar("192.168.1.0/24", 100)   # propaga até convergir
print(relatorio.formatar())
prefixos.retirar("192.168.1.0/24", 100)                # espalha a retirada
```

`anunciar` e `retirar` devolvem um `RelatorioMudancas` (o mesmo da parte 7): mensagens trocadas em cada rodada e as rotas que mudaram, com o motivo.

## Métodos

| Ação | Método | Retorno |
| :--- | :--- | :--- |
| Cadastrar prefixo | `cadastrar_prefixo(rede, asn_origem)` | `Prefixo` |
| Anunciar | `anunciar(rede, asn_origem)` | `RelatorioMudancas` |
| Retirar anúncio | `retirar(rede, asn_origem)` | `RelatorioMudancas` |
| Excluir prefixo | `excluir_prefixo(rede, asn_origem)` | `RelatorioMudancas` ou `None` (retira antes, se anunciado) |
| Apagar prefixos de um AS | `remover_prefixos_do_as(asn)` | lista de `RelatorioMudancas` |
| Buscar | `buscar_prefixo(rede, asn_origem)` | `Prefixo` |
| Listar | `listar_prefixos(asn_origem=None)` | `list[Prefixo]` |
| Listar anunciados | `listar_anunciados()` | `list[Prefixo]` |

Atributos de `Prefixo`: `rede`, `asn_origem`, `situacao` e `para_dict()`.

## Situação de um prefixo

`nao_anunciado` → `anunciado` → `retirado` → (pode anunciar de novo).

A situação é lida do motor BGP (se o AS origina o prefixo), então continua correta mesmo que a retirada seja feita pela parte 7 (`retirar_prefixo`).

## Validações

- Formato `a.b.c.d/m` em IPv4, com máscara de `/0` a `/32`.
- O endereço precisa bater com a máscara: `192.168.1.0/24` vale, `192.168.1.5/24` não.
- O AS de origem precisa estar cadastrado.
- O mesmo prefixo não pode ser cadastrado duas vezes no mesmo AS (em ASs diferentes pode).
- Não anuncia o que já está anunciado, nem retira o que não está anunciado.

Todos os erros herdam de `ErroAS`.

## Integração

- **Parte 1 (cadastro):** o AS de origem é conferido em `cadastro.buscar_as`.
- **Motor BGP (partes 3, 4, 5 e 6):** `anunciar` chama `RedeBGP.anunciar_prefixo`, que propaga, aplica os atributos, escolhe a melhor rota e rejeita loops.
- **Parte 7 (falhas):** `retirar` usa `falhas_politicas.retirar_prefixo`, para não haver duas versões da retirada.
- **Interface (parte 8):** `listar_prefixos()`, `listar_anunciados()` e `Prefixo.para_dict()`.
- **Ao excluir um AS:** chame `remover_prefixos_do_as(asn)` antes de `cadastro.excluir_as(asn)`.

## Decisões e limitações

- Só IPv4; sem troca de mensagens BGP reais (sem sockets, KEEPALIVE etc.).
- Este módulo não guarda mensagens nem atributos: o motor BGP é quem monta o `Anuncio` (AS_PATH, NEXT_HOP e MED).
- O mesmo prefixo em AS diferentes é permitido, para que o motor compare rotas para a mesma rede.
- O cadastro de prefixos é separado da origem no motor: cadastrar não anuncia.
- O módulo depende do `motor_bgp_provisorio.py`; quando o motor for substituído, só mudam os imports.
