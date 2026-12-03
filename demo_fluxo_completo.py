"""Demonstração do fluxo completo de integração (Parte 8).

Percorre cadastro, conexões, prefixos, anúncio, tabela de rotas, falha de
enlace, restauração, política e retirada — tudo pela interface.

Execute:

    python3 demo_fluxo_completo.py
"""

from interface_bgp import InterfaceBGP

P = "192.168.1.0/24"


def secao(titulo: str) -> None:
    print()
    print("=" * 68)
    print(titulo)
    print("=" * 68)


def mostrar(ui: InterfaceBGP, relatorio) -> None:
    print(ui.formatar_relatorio(relatorio))


def main() -> None:
    ui = InterfaceBGP()

    secao("1. Cadastro dos AS e conexões (AS 100 – AS 200 – AS 300)")
    ui.cadastrar_as(100, "Provedor A", "AS de origem")
    ui.cadastrar_as(200, "Provedor B", "AS intermediário")
    ui.cadastrar_as(300, "Provedor C", "AS de destino")
    ui.conectar(100, 200)
    ui.conectar(200, 300)
    print(ui.visao_geral())

    secao("2. Cadastro de prefixos (ainda sem anúncio)")
    ui.cadastrar_prefixo(P, 100)
    ui.cadastrar_prefixo("10.0.0.0/8", 200)
    print(ui.prefixos_texto())

    secao("3. AS 100 anuncia 192.168.1.0/24")
    mostrar(ui, ui.anunciar(P, 100))
    print()
    print(ui.tabela_rotas())

    secao("4. Detalhe da rota escolhida pelo AS 300")
    print(ui.detalhar_rota(300, P))

    secao("5. Queda do enlace AS 200 – AS 300")
    mostrar(ui, ui.derrubar_conexao(200, 300))
    print()
    print(ui.tabela_rotas())

    secao("6. Restauração do enlace AS 200 – AS 300")
    mostrar(ui, ui.restaurar_conexao(200, 300))
    print()
    print(ui.tabela_rotas())

    secao("7. Enlace extra AS 300 – AS 100 fecha um ciclo")
    mostrar(ui, ui.conectar(300, 100))
    print()
    print(ui.anuncios_rejeitados())

    secao("8. Política: LOCAL_PREF 200 no AS 300 para o vizinho AS 200")
    mostrar(ui, ui.alterar_local_pref(300, 200, 200))
    print()
    print(ui.detalhar_rota(300, P))

    secao("9. AS 100 retira o anúncio")
    mostrar(ui, ui.retirar(P, 100))
    print()
    print(ui.tabela_rotas())

    secao("Resumo final")
    print(ui.resumo())


if __name__ == "__main__":
    main()
