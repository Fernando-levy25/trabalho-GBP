# Simulador BGP — Roteamento entre Sistemas Autônomos

Simulação didática do protocolo **BGP**, escrita em Python. Os Sistemas Autônomos (AS) anunciam prefixos IP, propagam rotas aos vizinhos e escolhem a melhor rota com base em atributos e políticas. O objetivo é mostrar **como** as rotas são anunciadas, aprendidas, selecionadas e atualizadas, e não apenas exibir rotas pré-cadastradas.

Tudo roda em memória, só com a biblioteca padrão do Python.

---

## Equipe

**Integrantes:**

- Adonias Terceiro
- Antonio Lucas
- Arthur Gabriel
- Enzo Rios
- Fernando Levy
- João Pedro Aguiar
- João Pedro Veras
- Marcos Mendes
- Murilo Machado

---

## Sumário

- [Requisitos](#requisitos)
- [Como rodar](#como-rodar)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Como os módulos se ligam](#como-os-módulos-se-ligam)
- [Conceitos implementados](#conceitos-implementados)
- [Menu da interface](#menu-da-interface)
- [Usando como biblioteca](#usando-como-biblioteca)
- [Referência das partes](#referência-das-partes)
- [Testes](#testes)
- [Simplificações e limitações](#simplificações-e-limitações)

---

## Requisitos

- Python **3.10** ou mais novo
- `pytest`, só para rodar os testes (`pip install pytest`)

## Como rodar

Todos os comandos devem ser executados **a partir da pasta raiz do projeto**, a que contém a pasta `bgp/`. No Windows, use `python`; no Linux e no macOS, `python3`.

```bash
python -m bgp.parte8_interface.main_interface        
python -m bgp.parte8_interface.demo_fluxo_completo    
python -m pytest -v                                  

Demonstrações de partes isoladas:

```bash
python -m bgp.parte1_cadastro_as.demo_cadastro_as
python -m bgp.parte2_prefixos.demo_prefixos
python -m bgp.parte6_loops.prevencao_loops
```

> O `-m` é obrigatório. Rodar o arquivo direto (`python bgp/.../arquivo.py`) dá erro de import.

---

## Estrutura do projeto

```
trabalho-GBP/
├── README.md
├── .gitignore
└── bgp/
    ├── parte1_cadastro_as/
    │   ├── cadastro_as.py             # GerenciadorAS: AS e conexões
    │   └── demo_cadastro_as.py
    ├── parte2_prefixos/
    │   ├── prefixos_anuncios.py       # GerenciadorPrefixos: cadastro, anúncio e retirada
    │   ├── demo_prefixos.py
    │   └── test_prefixos.py
    ├── parte3_propagacao/
    │   ├── motor_bgp_provisorio.py    # RedeBGP: propagação, tabelas e seleção (motor usado pelo sistema)
    │   └── propagacao_anuncios.py     # protótipo isolado (não integrado)
    ├── parte4_atributos/
    │   └── atributos_rota.py          # Anuncio, Rota e valores padrão dos atributos
    ├── parte5_selecao/
    │   └── selecao_rota.js            # protótipo em JavaScript (não integrado)
    ├── parte6_loops/
    │   └── prevencao_loops.py         # verificar_loop e validar_anuncio
    ├── parte7_falhas_politicas/
    │   ├── falhas_politicas.py        # queda/restauração, retirada, LOCAL_PREF e MED
    │   └── relatorio_mudancas.py      # relatório de antes e depois de cada evento
    └── parte8_interface/
        ├── interface_bgp.py           # InterfaceBGP: comandos e visualizações
        ├── main_interface.py          # menu de terminal
        ├── demo_fluxo_completo.py
        └── test_interface.py
```

Cada pasta tem um `__init__.py` vazio, que marca a pasta como pacote Python.

## Como os módulos se ligam

```
           Parte 8 — InterfaceBGP (menu)
          /          |                 \
  Parte 1       Parte 2              Parte 7
  cadastro      prefixos  ──────►    falhas e políticas
       \           |                  /
        ▼          ▼                 ▼
         Motor BGP — RedeBGP (pasta da parte 3)
         propagação + seleção da melhor rota
           │                       │
           ▼                       ▼
   Parte 4: Anuncio/Rota    Parte 6: prevenção de loops
```

- Existe **uma única instância** de `GerenciadorAS` (parte 1), compartilhada por todos os módulos. Os outros dados são associados ao **ASN** (`int`).
- O **motor** (`RedeBGP`) é o núcleo: troca as mensagens, mantém as tabelas de cada AS e escolhe a melhor rota.
- As partes 2, 7 e 8 não recalculam BGP por conta própria. Elas disparam eventos no motor e devolvem um `RelatorioMudancas`.

---

## Conceitos implementados

### Tabelas de rotas de cada AS

Baseadas na RFC 4271:

| Tabela | Conteúdo |
|---|---|
| **Adj-RIB-In** | Rotas recebidas de cada vizinho, uma tabela por vizinho |
| **Loc-RIB** | A melhor rota escolhida para cada prefixo |
| **Adj-RIB-Out** | O que foi anunciado a cada vizinho |

Como a Adj-RIB-In guarda tudo o que foi recebido, e não só a melhor rota, o AS consegue usar uma rota alternativa quando a principal deixa de existir.

### Propagação

A rede converge por troca de mensagens **UPDATE** (nova rota) e **WITHDRAW** (retirada), processadas **em rodadas**: as respostas geradas numa rodada são entregues na seguinte, até a fila esvaziar. O limite de segurança é de 50 rodadas. Cada AS:

- anuncia aos vizinhos **apenas a rota que escolheu**, colocando o próprio ASN no início do `AS_PATH` e atualizando o `NEXT_HOP`;
- não devolve uma rota ao vizinho de quem a aprendeu;
- quando recebe uma nova rota do mesmo vizinho para o mesmo prefixo, ela substitui a anterior (retirada implícita).

### Atributos (`Anuncio` e `Rota`)

| Atributo | Papel | Alcance |
|---|---|---|
| `LOCAL_PREF` | Preferência do próprio AS pelas rotas de um vizinho (padrão 100, maior é melhor) | Local: é uma política de entrada e nunca é enviada a outros AS |
| `AS_PATH` | Sequência de AS percorridos pelo anúncio | Cresce a cada AS |
| `MED` | Sugestão a um vizinho sobre por onde entrar (padrão 0, menor é melhor) | Só o vizinho direto; não é repassado adiante |
| `NEXT_HOP` | Próximo salto até o destino (representado pelo ASN) | Atualizado a cada AS |

### Seleção da melhor rota

Quando um AS conhece mais de uma rota para o mesmo prefixo, a escolha segue esta ordem:

1. **Origem local:** o prefixo originado pelo próprio AS sempre vence
2. Maior `LOCAL_PREF`
3. Menor `AS_PATH`
4. Menor `MED`
5. Menor ASN do vizinho (desempate determinístico)

O simulador informa o critério que decidiu a escolha, por exemplo: *"preferida à rota via AS 200 por maior LOCAL_PREF (200 > 100)"*.

### Prevenção de loops e validação

- **Loop:** o anúncio é rejeitado se o próprio ASN aparecer no `AS_PATH` recebido (`verificar_loop`).
- **Inválido:** o anúncio é rejeitado se o `AS_PATH` não começar pelo vizinho que enviou (`validar_anuncio`).
- Cada rejeição registra o motivo, que aparece na interface.
- A retirada (WITHDRAW) não passa por essa validação, porque não tem `AS_PATH`.

### Falhas e mudanças de política

| Evento | O que acontece |
|---|---|
| **Queda de conexão** | Os dois lados descartam as rotas aprendidas um do outro, refazem a seleção e avisam os demais vizinhos. Se houver um caminho alternativo, ele passa a ser usado. |
| **Restauração de conexão** | Os dois lados trocam as melhores rotas atuais e a rede volta a convergir. |
| **Retirada de prefixo** | O AS de origem envia WITHDRAW e a retirada se espalha. As rodadas mostram o *path hunting*: os AS testam caminhos alternativos antes de desistir. |
| **Mudança de `LOCAL_PREF`** | A política é reaplicada às rotas daquele vizinho e a seleção é refeita. |
| **Mudança de `MED`** | O AS reenvia o anúncio só ao vizinho afetado. |

Só há novas mensagens quando a melhor rota de algum AS muda.

Cada evento gera um **relatório** com:
- as mensagens trocadas em cada rodada e o resultado de cada uma (`aceita`, `melhor rota trocada`, `ignorada`, `rejeitada por loop`, `rejeitada por inválido`);
- a tabela de antes e depois de cada AS, marcando cada rota como `NOVA`, `REMOVIDA` ou `ALTERADA`, com o motivo.

---

## Menu da interface

| Opção | Tela / ação |
|---|---|
| 1 | Visão geral: AS, vizinhos, conexões e situação dos prefixos |
| 2 | Topologia em lista de adjacência |
| 3 | Tabela de rotas (Loc-RIB) de todos os AS |
| 4 | Detalhe de uma rota: escolhida, candidatas, critério e rejeições |
| 5 | Histórico de anúncios trocados (últimas 50 mensagens) |
| 6 | Somente os anúncios rejeitados, com o motivo |
| 7 | Relatório completo do último evento |
| 8 / 9 | Cadastrar AS / conectar AS |
| 10 / 11 | Derrubar / restaurar conexão |
| 12 / 13 / 14 | Cadastrar / anunciar / retirar prefixo |
| 15 / 16 | Alterar `LOCAL_PREF` / `MED` |
| 17 | Recarregar o cenário de exemplo |
| 0 | Sair |

### Roteiro de teste pelo menu

O menu abre com o cenário do enunciado carregado (AS 100 – AS 200 – AS 300, com `192.168.1.0/24` anunciado pelo AS 100). Para ver uma rota alternativa assumir após uma falha, feche um anel:

| Passo | Opção | Digite | Resultado esperado |
|---|---|---|---|
| 1 | 8 | `400` (Enter duas vezes) | AS 400 criado |
| 2 | 9 | `300` e `400` | — |
| 3 | 9 | `400` e `100` | Anel fechado; o AS 400 aprende a rota via AS 100 |
| 4 | 10 | `100` e `200` | O AS 200 passa a usar `300 400 100` |
| 5 | 11 | `100` e `200` | O AS 200 volta para a rota direta `100` |
| 6 | 4 | `300` e `192.168.1.0/24` | Duas candidatas (via AS 200 e via AS 400) e o critério |
| 7 | 16 | `200`, `300` e `50` | O AS 300 troca para a rota via AS 400 por menor MED |
| 8 | 16 | `200`, `300` e `0` | Volta ao normal |
| 9 | 15 | `300`, `400` e `200` | O AS 300 troca para a rota via AS 400 por maior LOCAL_PREF |
| 10 | 14 | `192.168.1.0/24` e `100` | Todos os AS perdem a rota |
| 11 | 6 | — | Anúncios rejeitados por loop durante o processo |

Depois de cada evento, a opção **7** mostra o relatório completo.

---

## Usando como biblioteca

```python
from bgp.parte1_cadastro_as.cadastro_as import GerenciadorAS, ErroAS
from bgp.parte3_propagacao.motor_bgp_provisorio import RedeBGP
from bgp.parte2_prefixos.prefixos_anuncios import GerenciadorPrefixos
from bgp.parte7_falhas_politicas.falhas_politicas import derrubar_conexao

cadastro = GerenciadorAS()
for asn in (100, 200, 300):
    cadastro.cadastrar_as(asn)
cadastro.conectar(100, 200)
cadastro.conectar(200, 300)

bgp = RedeBGP(cadastro)
prefixos = GerenciadorPrefixos(bgp)

prefixos.cadastrar_prefixo("192.168.1.0/24", 100)
relatorio = prefixos.anunciar("192.168.1.0/24", 100)
print(relatorio.formatar())                       

print(bgp.melhor_rota(300, "192.168.1.0/24"))     

print(derrubar_conexao(bgp, 200, 300).formatar()) 

try:
    cadastro.conectar(100, 100)
except ErroAS as erro:
    print("Erro:", erro)
```

Ou pela fachada da parte 8, que já liga tudo:

```python
from bgp.parte8_interface.interface_bgp import InterfaceBGP

painel = InterfaceBGP()
painel.carregar_cenario_exemplo()
print(painel.tabela_rotas())
print(painel.detalhar_rota(300, "192.168.1.0/24"))
```

---

## Referência das partes

### Parte 1 — Cadastro de AS e conexões (`GerenciadorAS`)

| Ação | Método | Retorno |
|---|---|---|
| Cadastrar AS | `cadastrar_as(asn, nome="", descricao="")` | `SistemaAutonomo` |
| Editar AS | `editar_as(asn, nome=None, descricao=None)` | `SistemaAutonomo` |
| Excluir AS | `excluir_as(asn)` | `list[int]` (vizinhos afetados) |
| Conectar / desconectar | `conectar(a, b)` / `desconectar(a, b)` | `None` |
| Buscar / verificar | `buscar_as(asn)` / `existe_as(asn)` | `SistemaAutonomo` / `bool` |
| Listar | `listar_as()`, `listar_vizinhos(asn)`, `listar_conexoes()` | listas |
| Checar conexão | `estao_conectados(a, b)` | `bool` |

`SistemaAutonomo` tem `asn`, `nome`, `descricao`, `vizinhos` (`frozenset[int]`) e `para_dict()`. O ASN precisa estar entre 1 e 4.294.967.294, e o 65535 é reservado.

### Parte 2 — Prefixos e anúncios (`GerenciadorPrefixos`)

| Ação | Método | Retorno |
|---|---|---|
| Cadastrar prefixo | `cadastrar_prefixo(rede, asn_origem)` | `Prefixo` |
| Anunciar / retirar | `anunciar(rede, asn_origem)` / `retirar(rede, asn_origem)` | `RelatorioMudancas` |
| Excluir prefixo | `excluir_prefixo(rede, asn_origem)` | `RelatorioMudancas` ou `None` |
| Apagar prefixos de um AS | `remover_prefixos_do_as(asn)` | `list[RelatorioMudancas]` |
| Buscar / listar | `buscar_prefixo(...)`, `listar_prefixos(asn_origem=None)`, `listar_anunciados()` | `Prefixo` / listas |

- **Situação do prefixo:** `nao_anunciado` → `anunciado` → `retirado`, e pode ser anunciado de novo. Cadastrar não anuncia.
- **Validações:**
  - IPv4 no formato `a.b.c.d/m`, com máscara de `/0` a `/32`;
  - o endereço precisa bater com a máscara (`192.168.1.0/24` vale; `192.168.1.5/24` não);
  - o AS de origem precisa existir;
  - não pode haver prefixo duplicado no mesmo AS (em AS diferentes pode).

### Partes 3 a 6 — Motor (`RedeBGP`)

| Método | Uso |
|---|---|
| `anunciar_prefixo(asn, prefixo)` / `retirar_origem(asn, prefixo)` | Começar ou parar de originar um prefixo |
| `abrir_sessao(a, b)` / `encerrar_sessao(a, b)` | Ativar ou desativar a troca de rotas numa conexão |
| `definir_local_pref(asn, vizinho, valor)` / `definir_med(asn, vizinho, valor)` | Políticas |
| `convergir()` | Processar as mensagens em rodadas até a fila esvaziar |
| `melhor_rota(asn, prefixo)` / `rota_recebida(asn, vizinho, prefixo)` / `estado(asn)` | Consultar a Loc-RIB, a Adj-RIB-In e o estado do AS |

Funções auxiliares: `selecionar_melhor_rota(candidatas)` e `criterio_decisivo(vencedora, perdedora)` para a seleção; `verificar_loop(asn, as_path)` e `validar_anuncio(vizinho, as_path)` para a prevenção de loops.

### Parte 7 — Falhas e políticas

| Função | Evento |
|---|---|
| `derrubar_conexao(rede, a, b)` | Queda da conexão |
| `restaurar_conexao(rede, a, b)` | Restauração da conexão |
| `retirar_prefixo(rede, asn_origem, prefixo)` | Retirada do anúncio |
| `alterar_local_pref(rede, asn, vizinho, valor)` | Nova política de entrada |
| `alterar_med(rede, asn, vizinho, valor)` | Novo MED anunciado ao vizinho |

Todas devolvem um `RelatorioMudancas`, com `evento`, `rodadas`, `mudancas`, `convergiu` e `formatar()`.

### Tratamento de erros

Todas as falhas de validação levantam `ErroAS` ou uma subclasse dela, como `ASNInvalidoError`, `ASNaoEncontradoError`, `ConexaoInvalidaError`, `ConexaoInativaError`, `PrefixoInvalidoError` ou `PoliticaInvalidaError`. Assim, um único `except ErroAS` trata todos os erros do simulador.

---

## Testes

```bash
python -m pytest -v
```

São **39 testes**:
- **parte 2 (22 testes):** validações de prefixo, cadastro, anúncio, retirada e situação;
- **parte 8 (17 testes):** o fluxo completo, ou seja, cadastro, anúncio, propagação, rejeição por loop ao fechar um ciclo, queda e restauração de conexão, `LOCAL_PREF` mudando a rota, `MED` chegando ao vizinho, retirada, erros chegando à interface e reinício do cenário.

---

## Simplificações e limitações

**Em relação ao BGP real (RFC 4271):**
- um roteador por AS e apenas eBGP (sem iBGP);
- sem sessões TCP, timers (`KEEPALIVE`, `HOLD`, `MRAI`) e mensagens `OPEN`/`NOTIFICATION`;
- a seleção usa um subconjunto dos critérios reais;
- o `MED` é comparado entre rotas de **qualquer** vizinho (simplificação didática, como o `always-compare-med` de roteadores reais). Na RFC, ele só é comparado entre rotas vindas do mesmo AS vizinho, o que nunca acontece com uma única conexão por par de AS;
- o `NEXT_HOP` é representado pelo ASN, e não por um endereço IP;
- a validação de anúncios só confere o primeiro AS do `AS_PATH`.

**Do projeto:**
- **Sem persistência:** o estado existe só enquanto o programa roda.
- **Cadastro de prefixos só aceita IPv4.**
- **O motor é provisório:** a propagação e a seleção que de fato rodam estão em `motor_bgp_provisorio.py`. O `propagacao_anuncios.py` (parte 3) e o `selecao_rota.js` (parte 5) são protótipos isolados, que nenhum outro módulo usa.
- **Excluir um AS** com `excluir_as` não limpa as rotas já aprendidas pelos outros AS através dele. Por isso a interface não oferece essa opção. Chamar `remover_prefixos_do_as(asn)` antes resolve apenas os prefixos que o próprio AS origina.
- **Limite de 50 rodadas** por convergência, como proteção contra oscilações.

---

## Referência

- RFC 4271 — *A Border Gateway Protocol 4 (BGP-4)*