"""Menu de terminal da interface BGP (Parte 8).

Execute:

    python3 main_interface.py

O cenário de exemplo (AS 100 – AS 200 – AS 300, com o prefixo
192.168.1.0/24 anunciado pelo AS 100) já é carregado na abertura.
"""

from cadastro_as import ErroAS
from interface_bgp import InterfaceBGP

MENU = """
================ Simulador BGP — Interface ================
 1. Visão geral (AS, conexões e prefixos)
 2. Topologia (lista de adjacência)
 3. Tabela de rotas (Loc-RIB)
 4. Detalhar a rota de um AS
 5. Histórico de anúncios trocados
 6. Anúncios rejeitados
 7. Último relatório completo
-----------------------------------------------------------
 8. Cadastrar AS
 9. Conectar AS
10. Derrubar conexão
11. Restaurar conexão
12. Cadastrar prefixo
13. Anunciar prefixo
14. Retirar anúncio
15. Alterar LOCAL_PREF
16. Alterar MED
17. Recarregar cenário de exemplo
 0. Sair
==========================================================="""


def ler_inteiro(rotulo: str) -> int:
    texto = input(rotulo).strip()
    try:
        return int(texto)
    except ValueError:
        raise ValueError(
            f"informe um número inteiro (recebido: {texto!r})") from None


def ler_texto(rotulo: str) -> str:
    return input(rotulo).strip()


def mostrar_relatorio(painel: InterfaceBGP, relatorio) -> None:
    print()
    print(painel.formatar_relatorio(relatorio))
    print()


def executar(opcao: str, painel: InterfaceBGP) -> bool:
    """Executa uma opção do menu. Devolve False quando o usuário sai."""
    if opcao == "0":
        return False

    if opcao == "1":
        print()
        print(painel.visao_geral())
    elif opcao == "2":
        print()
        print(painel.topologia())
    elif opcao == "3":
        print()
        print(painel.tabela_rotas())
    elif opcao == "4":
        asn = ler_inteiro("ASN: ")
        prefixo = ler_texto("Prefixo (ex.: 192.168.1.0/24): ")
        print()
        print(painel.detalhar_rota(asn, prefixo))
    elif opcao == "5":
        print()
        print(painel.historico_anuncios())
    elif opcao == "6":
        print()
        print(painel.anuncios_rejeitados())
    elif opcao == "7":
        print()
        print(painel.ultimo_relatorio_texto())

    elif opcao == "8":
        asn = ler_inteiro("ASN: ")
        nome = ler_texto("Nome (opcional): ")
        descricao = ler_texto("Descrição (opcional): ")
        sistema = painel.cadastrar_as(asn, nome, descricao)
        print(f"\nAS cadastrado: {sistema}")

    elif opcao == "9":
        asn_a = ler_inteiro("ASN do primeiro AS: ")
        asn_b = ler_inteiro("ASN do segundo AS: ")
        mostrar_relatorio(painel, painel.conectar(asn_a, asn_b))

    elif opcao == "10":
        asn_a = ler_inteiro("ASN do primeiro AS: ")
        asn_b = ler_inteiro("ASN do segundo AS: ")
        mostrar_relatorio(painel, painel.derrubar_conexao(asn_a, asn_b))

    elif opcao == "11":
        asn_a = ler_inteiro("ASN do primeiro AS: ")
        asn_b = ler_inteiro("ASN do segundo AS: ")
        mostrar_relatorio(painel, painel.restaurar_conexao(asn_a, asn_b))

    elif opcao == "12":
        prefixo = ler_texto("Prefixo (ex.: 192.168.1.0/24): ")
        asn = ler_inteiro("ASN de origem: ")
        cadastrado = painel.cadastrar_prefixo(prefixo, asn)
        print(f"\nPrefixo cadastrado: {cadastrado}")

    elif opcao == "13":
        prefixo = ler_texto("Prefixo: ")
        asn = ler_inteiro("ASN de origem: ")
        mostrar_relatorio(painel, painel.anunciar(prefixo, asn))

    elif opcao == "14":
        prefixo = ler_texto("Prefixo: ")
        asn = ler_inteiro("ASN de origem: ")
        mostrar_relatorio(painel, painel.retirar(prefixo, asn))

    elif opcao == "15":
        asn = ler_inteiro("ASN que aplica a política: ")
        vizinho = ler_inteiro("ASN do vizinho: ")
        valor = ler_inteiro("Novo LOCAL_PREF: ")
        mostrar_relatorio(painel, painel.alterar_local_pref(asn, vizinho, valor))

    elif opcao == "16":
        asn = ler_inteiro("ASN que anuncia: ")
        vizinho = ler_inteiro("ASN do vizinho: ")
        valor = ler_inteiro("Novo MED: ")
        mostrar_relatorio(painel, painel.alterar_med(asn, vizinho, valor))

    elif opcao == "17":
        painel.carregar_cenario_exemplo()
        print("\nCenário de exemplo recarregado.")

    else:
        print("\nOpção inválida.")

    return True


def main() -> None:
    painel = InterfaceBGP()
    painel.carregar_cenario_exemplo()
    print("Simulador BGP — interface do Integrante 8")
    print("Cenário de exemplo carregado: AS 100, AS 200 e AS 300.")
    print(painel.resumo())

    while True:
        try:
            print(MENU)
            opcao = input("Opção: ").strip()
            if not executar(opcao, painel):
                print("\nAté logo.")
                break
        except ErroAS as erro:
            print(f"\nErro: {erro}")
        except ValueError as erro:
            print(f"\nValor inválido: {erro}")
        except (EOFError, KeyboardInterrupt):
            print("\n\nAté logo.")
            break


if __name__ == "__main__":
    main()
