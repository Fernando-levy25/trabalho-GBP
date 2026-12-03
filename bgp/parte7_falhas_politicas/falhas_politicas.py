from collections.abc import Callable

from bgp.parte1_cadastro_as.cadastro_as import ConexaoInvalidaError, ErroAS
from bgp.parte3_propagacao.motor_bgp_provisorio import RedeBGP, normalizar_prefixo
from bgp.parte7_falhas_politicas.relatorio_mudancas import RelatorioMudancas, comparar_com_atual, tirar_snapshot


class ConexaoInativaError(ConexaoInvalidaError):
    pass


class ConexaoAtivaError(ConexaoInvalidaError):
    pass


class PrefixoNaoOriginadoError(ErroAS):
    pass


class PoliticaInvalidaError(ErroAS):
    pass


def derrubar_conexao(rede: RedeBGP, asn_a: int, asn_b: int) -> RelatorioMudancas:
    if not _esta_ativa(rede, asn_a, asn_b):
        raise ConexaoInativaError(
            f"A conexão entre os AS {asn_a} e {asn_b} já está inativa.")

    def aplicar() -> None:
        rede.cadastro.desconectar(asn_a, asn_b)
        rede.conexoes_inativas.add(frozenset((asn_a, asn_b)))
        rede.encerrar_sessao(asn_a, asn_b)

    return _executar_evento(rede, f"conexão AS {asn_a}–AS {asn_b} caiu", aplicar)


def restaurar_conexao(rede: RedeBGP, asn_a: int, asn_b: int) -> RelatorioMudancas:
    if _esta_ativa(rede, asn_a, asn_b):
        raise ConexaoAtivaError(
            f"A conexão entre os AS {asn_a} e {asn_b} já está ativa.")

    def aplicar() -> None:
        rede.cadastro.conectar(asn_a, asn_b)
        rede.conexoes_inativas.discard(frozenset((asn_a, asn_b)))
        rede.abrir_sessao(asn_a, asn_b)

    return _executar_evento(
        rede, f"conexão AS {asn_a}–AS {asn_b} foi restaurada", aplicar)


def retirar_prefixo(rede: RedeBGP, asn_origem: int, prefixo: str) -> RelatorioMudancas:
    prefixo = normalizar_prefixo(prefixo)
    if prefixo not in rede.estado(asn_origem).prefixos_originados:
        raise PrefixoNaoOriginadoError(
            f"O AS {asn_origem} não origina o prefixo {prefixo}.")
    return _executar_evento(
        rede, f"AS {asn_origem} retirou o anúncio de {prefixo}",
        lambda: rede.retirar_origem(asn_origem, prefixo))


def alterar_local_pref(
        rede: RedeBGP, asn: int, asn_vizinho: int, valor: int) -> RelatorioMudancas:
    _validar_politica(rede, asn, asn_vizinho, "LOCAL_PREF", valor)
    return _executar_evento(
        rede,
        f"AS {asn} passou a usar LOCAL_PREF {valor} para rotas do AS {asn_vizinho}",
        lambda: rede.definir_local_pref(asn, asn_vizinho, valor))


def alterar_med(
        rede: RedeBGP, asn: int, asn_vizinho: int, valor: int) -> RelatorioMudancas:
    _validar_politica(rede, asn, asn_vizinho, "MED", valor)
    return _executar_evento(
        rede, f"AS {asn} passou a anunciar MED {valor} ao AS {asn_vizinho}",
        lambda: rede.definir_med(asn, asn_vizinho, valor))


def _validar_politica(
        rede: RedeBGP, asn: int, asn_vizinho: int, nome: str, valor: int) -> None:
    _esta_ativa(rede, asn, asn_vizinho)
    if not isinstance(valor, int) or isinstance(valor, bool) or valor < 0:
        raise PoliticaInvalidaError(
            f"{nome} deve ser um número inteiro não negativo: {valor!r}")


def _esta_ativa(rede: RedeBGP, asn_a: int, asn_b: int) -> bool:
    if rede.cadastro.estao_conectados(asn_a, asn_b):
        return True
    if frozenset((asn_a, asn_b)) in rede.conexoes_inativas:
        return False
    raise ConexaoInvalidaError(f"Não há conexão entre os AS {asn_a} e {asn_b}.")


def _executar_evento(
        rede: RedeBGP, evento: str, aplicar: Callable[[], None]) -> RelatorioMudancas:
    antes = tirar_snapshot(rede)
    aplicar()
    convergencia = rede.convergir()
    return RelatorioMudancas(
        evento=evento,
        rodadas=convergencia.rodadas,
        mudancas=comparar_com_atual(rede, antes, causa=evento),
        convergiu=convergencia.convergiu,
    )
