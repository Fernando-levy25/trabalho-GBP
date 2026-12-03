# Parte 8 — Interface e integração (Integrante 8)

Camada de comandos e visualizações sobre o simulador BGP. Ela reúne os módulos
dos demais integrantes, mostra a topologia, as tabelas de rotas e o histórico de
anúncios (aceitos e rejeitados), e permite operar falhas e políticas pelo menu.

Tudo roda em memória, com biblioteca padrão do Python — **sem dependências**.

## Como rodar

```bash
python3 main_interface.py              # menu interativo (cenário de exemplo já carregado)
python3 demo_fluxo_completo.py         # fluxo completo, passo a passo, sem interação
python3 -m unittest test_interface -v  # testes da interface e da integração
```

No Windows, use `python` no lugar de `python3`.

## Menu

| Opção | Tela / ação |
| :--- | :--- |
| 1 | Visão geral: AS, vizinhos, conexões e situação dos prefixos |
| 2 | Topologia em lista de adjacência |
| 3 | Tabela de rotas (Loc-RIB): rota escolhida de cada AS |
| 4 | Detalhe de uma rota: candidatas, escolhida, critério e rejeições |
| 5 | Histórico de anúncios trocados (UPDATE/WITHDRAW) |
| 6 | Somente anúncios rejeitados, com o motivo |
| 7 | Último relatório completo (rodadas + mudanças) |
| 8–16 | Cadastrar AS, conectar, derrubar/restaurar, prefixo, anunciar/retirar, LOCAL_PREF e MED |
| 17 | Recarregar o cenário de exemplo |
| 0 | Sair |

## Integração com os demais módulos

| Módulo | Uso na interface |
| :--- | :--- |
| `cadastro_as.py` (parte 1) | `GerenciadorAS`: cadastro, conexões, vizinhos e `para_dict()` |
| `prefixos_anuncios.py` (parte 2) | `GerenciadorPrefixos`: cadastro, anúncio, retirada e situação |
| `motor_bgp_provisorio.py` (partes 3–6) | `RedeBGP`: convergência, Adj-RIB-In, Loc-RIB e Adj-RIB-Out |
| `atributos_rota.py` (parte 4) | `Anuncio` e `Rota` exibidos nas tabelas |
| `prevencao_loops.py` (parte 6) | Motivos das rejeições por loop e por anúncio inválido |
| `falhas_politicas.py` (parte 7) | Queda/restauração de enlace, retirada, LOCAL_PREF e MED |
| `relatorio_mudancas.py` (parte 7) | Relatórios, snapshots e formatação das tabelas |

A interface **não duplica lógica de BGP**: apenas chama esses módulos e guarda
as `Entrega` de cada convergência em `InterfaceBGP.historico`.

## O que cada tela mostra

- **AS e conexões:** ASN, nome, descrição, vizinhos e enlaces ativos.
- **Anúncios trocados:** rodada, remetente, destinatário, UPDATE/WITHDRAW,
  prefixo, resultado (`aceita`, `melhor rota trocada`, `ignorada`,
  `rejeitada por loop`, `rejeitada por inválido`) e motivo.
- **Tabela de rotas:** para cada AS e prefixo, a rota da Loc-RIB com origem,
  AS_PATH, NEXT_HOP, LOCAL_PREF e MED.
- **Rota escolhida:** a melhor rota do AS, as candidatas recebidas na
  Adj-RIB-In e o critério que decidiu sobre a segunda melhor.
- **Rejeições:** anúncios recusados, com o texto produzido pelo motor.

## Fluxo completo testado

`test_interface.py` cobre:

1. cadastro de AS e conexões;
2. cadastro e anúncio de prefixo;
3. propagação e tabela de rotas;
4. rejeição por loop ao fechar um ciclo;
5. queda e restauração de enlace;
6. mudança de LOCAL_PREF alterando a rota escolhida;
7. alteração de MED chegando ao vizinho;
8. retirada do anúncio;
9. erros dos módulos chegando à interface;
10. recarga do cenário e `reiniciar()`.

## Decisões e limitações

- **Sem persistência:** o estado vive só enquanto o processo roda.
- **Histórico em memória:** o menu mostra as últimas 50 mensagens por tela;
  o limite pode ser passado para `historico_anuncios(limite=...)`.
- **Rejeição por inválido:** o fluxo normal do motor só produz rejeição por
  loop; anúncios inválidos também são exibidos caso o motor os gere.
- **Console do Windows:** o relatório troca `→` por `->` em
  `formatar_relatorio()`, porque o cp1252 não representa a seta.
- **Protótipos não integrados:** `propagação_anuncios.py` (API de dicionários)
  e `selecao_rota.js` são demonstrações isoladas; o motor canônico é o
  `motor_bgp_provisorio.py`, que a interface usa.
- **Motor provisório:** quando as partes 3–6 forem substituídas, a interface
  continua funcionando se a API pública de `RedeBGP` for mantida.
