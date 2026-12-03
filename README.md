# Módulo `cadastro_as` — Integrante 1

Cadastro de Sistemas Autônomos (AS) e gerenciamento de conexões entre vizinhos para o simulador de BGP. Os dados ficam em memória.

## Como rodar a demonstração

```bash
python3 main.py
```

## Como integrar com os outros módulos

Crie **uma única instância** de `GerenciadorAS` e compartilhe entre todos os módulos.  
Outros módulos (prefixos, rotas, atributos, políticas) devem associar seus dados ao número do **ASN** (`int`).

```python
from cadastro_as import GerenciadorAS, ErroAS

rede = GerenciadorAS()

# Cadastrar e conectar (exemplo do enunciado)
rede.cadastrar_as(100, "Provedor A")
rede.cadastrar_as(200, "Provedor B")
rede.cadastrar_as(300, "Provedor C")

rede.conectar(100, 200)
rede.conectar(200, 300)

# Consultar dados
for vizinho in rede.listar_vizinhos(200):
    print(vizinho.asn, vizinho.nome)  # 100 Provedor A / 300 Provedor C

print(rede.listar_conexoes())         # [(100, 200), (200, 300)]
print(rede.buscar_as(100).para_dict())
# {'asn': 100, 'nome': 'Provedor A', 'descricao': '', 'vizinhos': [200]}
```

## Métodos disponíveis

| Ação | Método | Retorno |
| :--- | :--- | :--- |
| Cadastrar AS | `rede.cadastrar_as(asn, nome="", descricao="")` | `SistemaAutonomo` |
| Editar AS | `rede.editar_as(asn, nome=None, descricao=None)` | `SistemaAutonomo` |
| Excluir AS | `rede.excluir_as(asn)` | `list[int]` (ASNs vizinhos afetados) |
| Conectar vizinhos | `rede.conectar(asn_a, asn_b)` | `None` |
| Desconectar vizinhos | `rede.desconectar(asn_a, asn_b)` | `None` |
| Buscar AS | `rede.buscar_as(asn)` | `SistemaAutonomo` |
| Verificar se existe | `rede.existe_as(asn)` | `bool` |
| Listar todos os AS | `rede.listar_as()` | `list[SistemaAutonomo]` |
| Listar vizinhos | `rede.listar_vizinhos(asn)` | `list[SistemaAutonomo]` |
| Checar conexão | `rede.estao_conectados(asn_a, asn_b)` | `bool` |
| Listar conexões | `rede.listar_conexoes()` | `list[tuple[int, int]]` |

### Atributos de `SistemaAutonomo`
- `sistema.asn` (`int`, somente leitura)
- `sistema.nome` (`str`)
- `sistema.descricao` (`str`)
- `sistema.vizinhos` (`frozenset[int]`, somente leitura)
- `sistema.para_dict()` (`dict` padronizado para interface/exportação)

## O que cada integrante costuma usar

- **Integrante 2 (Prefixos e anúncios):** `existe_as(asn)` ou `buscar_as(asn)` para validar o AS de origem antes de associar um prefixo.
- **Integrante 3 (Propagação):** `listar_vizinhos(asn)` e `estao_conectados(a, b)` para encaminhar anúncios apenas a vizinhos ativos.
- **Integrante 7 (Falhas):** `desconectar(a, b)` para simular queda de enlace e `excluir_as(asn)` (que já retorna os vizinhos afetados).
- **Integrante 8 (Interface/Integração):** `listar_as()`, `listar_conexoes()`, `para_dict()` e tratamento de erros com `ErroAS`.

## Tratamento de erros

Todas as falhas de validação levantam `ErroAS` (ou uma de suas subclasses: `ASNInvalidoError`, `ASDuplicadoError`, `ASNaoEncontradoError`, `ConexaoInvalidaError`):

```python
try:
    rede.conectar(100, 100)
except ErroAS as erro:
    print("Erro:", erro)
```
## Parte 6 — Prevenção de loops e validação

- **Loop:** o anúncio é rejeitado se o próprio ASN aparecer no `AS_PATH` recebido (`verificar_loop`, em `prevencao_loops.py`).
- **Inválido:** o anúncio é rejeitado se o `AS_PATH` não começar pelo vizinho que enviou (`validar_anuncio`). Nesse caso o resultado é `ResultadoEntrega.REJEITADA_INVALIDO`.
- **Motivo:** cada rejeição guarda uma mensagem em `Entrega.motivo`. Nos demais casos, `motivo` é `None`.
- **Retirada (WITHDRAW):** não passa pela validação, porque não tem `AS_PATH`.
- **Simplificação:** só o primeiro AS é validado. Não há checagem de ASNs reservados nem de tamanho máximo do caminho.