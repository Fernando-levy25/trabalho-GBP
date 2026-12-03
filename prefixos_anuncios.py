"""Parte 2 — Prefixos IP e anúncios de rotas.

Cadastra prefixos IPv4, associa cada um ao AS que o origina e faz o AS anunciar
ou retirar o prefixo. A propagação e a escolha das rotas ficam com o motor BGP
(`RedeBGP`); aqui só se valida, se registra e se dispara o evento.

    from cadastro_as import GerenciadorAS
    from motor_bgp_provisorio import RedeBGP
    from prefixos_anuncios import GerenciadorPrefixos

    cadastro = GerenciadorAS()
    cadastro.cadastrar_as(100)
    bgp = RedeBGP(cadastro)
    prefixos = GerenciadorPrefixos(bgp)

    prefixos.cadastrar_prefixo("192.168.1.0/24", 100)
    relatorio = prefixos.anunciar("192.168.1.0/24", 100)   # propaga até convergir
    print(relatorio.formatar())
    prefixos.retirar("192.168.1.0/24", 100)                # espalha a retirada

`anunciar` e `retirar` devolvem um `RelatorioMudancas` (mensagens por rodada e
rotas que mudaram), o mesmo formato usado pela parte 7.

Os dados ficam somente em memória. Só IPv4 é aceito (simplificação).
"""

import ipaddress

from cadastro_as import ErroAS, validar_asn
from falhas_politicas import retirar_prefixo
from motor_bgp_provisorio import RedeBGP
from relatorio_mudancas import RelatorioMudancas, comparar_com_atual, tirar_snapshot

ANUNCIADO = "anunciado"
NAO_ANUNCIADO = "nao_anunciado"
RETIRADO = "retirado"


class ErroPrefixo(ErroAS):
    """Erro base deste módulo. Também é um ErroAS."""


class PrefixoInvalidoError(ErroPrefixo):
    """O texto não é um prefixo IPv4 válido (ex.: 192.168.1.0/24)."""


class PrefixoDuplicadoError(ErroPrefixo):
    """O prefixo já está cadastrado para esse AS."""


class PrefixoNaoEncontradoError(ErroPrefixo):
    """O prefixo não está cadastrado para esse AS."""


class AnuncioInvalidoError(ErroPrefixo):
    """Anunciar ou retirar não é possível na situação atual do prefixo."""


def normalizar_prefixo(texto: str) -> str:
    """Valida e devolve o prefixo como texto, ex.: '192.168.1.0/24'.

    Rejeita formato errado, IPv6, máscara fora de /0 a /32 e endereço com
    bits de host ligados (192.168.1.5/24).
    """
    if not isinstance(texto, str):
        raise PrefixoInvalidoError(f"O prefixo deve ser um texto: {texto!r}")
    texto = texto.strip()
    if "/" not in texto:
        raise PrefixoInvalidoError(
            f"Prefixo sem máscara (use o formato 192.168.1.0/24): {texto!r}")
    try:
        return str(ipaddress.IPv4Network(texto, strict=True))
    except ipaddress.NetmaskValueError:
        raise PrefixoInvalidoError(
            f"Máscara inválida (use /0 a /32): {texto!r}") from None
    except ipaddress.AddressValueError:
        raise PrefixoInvalidoError(f"Endereço IPv4 inválido: {texto!r}") from None
    except ValueError:
        raise PrefixoInvalidoError(
            f"Endereço não bate com a máscara (bits de host ligados): {texto!r}"
        ) from None


class Prefixo:
    """Um prefixo IP ligado ao AS que o origina."""

    def __init__(self, rede: str, asn_origem: int, gerenciador: "GerenciadorPrefixos"):
        self.rede = rede
        self.asn_origem = asn_origem
        self._gerenciador = gerenciador

    @property
    def situacao(self) -> str:
        """Lida do motor BGP, então reflete retiradas feitas pela parte 7."""
        return self._gerenciador._situacao(self)

    def para_dict(self) -> dict:
        """Formato padronizado, útil para a interface ou para exportar."""
        return {"rede": self.rede, "asn_origem": self.asn_origem,
                "situacao": self.situacao}

    def __str__(self) -> str:
        return f"{self.rede} (AS {self.asn_origem}) - {self.situacao}"

    def __repr__(self) -> str:
        return f"Prefixo(rede={self.rede!r}, asn_origem={self.asn_origem})"


class GerenciadorPrefixos:
    """Cadastra prefixos e dispara o anúncio e a retirada no motor BGP."""

    def __init__(self, bgp: RedeBGP) -> None:
        self._bgp = bgp
        self._prefixos: dict[tuple[str, int], Prefixo] = {}
        self._ja_anunciados: set[tuple[str, int]] = set()

    # ----- Cadastro -----

    def cadastrar_prefixo(self, rede: str, asn_origem: int) -> Prefixo:
        """Cadastra um prefixo para um AS existente."""
        rede = normalizar_prefixo(rede)
        validar_asn(asn_origem)
        self._bgp.cadastro.buscar_as(asn_origem)  # levanta ASNaoEncontradoError
        chave = (rede, asn_origem)
        if chave in self._prefixos:
            raise PrefixoDuplicadoError(
                f"O prefixo {rede} já está cadastrado no AS {asn_origem}.")
        prefixo = Prefixo(rede, asn_origem, self)
        self._prefixos[chave] = prefixo
        return prefixo

    def excluir_prefixo(self, rede: str, asn_origem: int) -> RelatorioMudancas | None:
        """Remove o prefixo. Se estava anunciado, retira o anúncio antes.

        Devolve o relatório da retirada, ou None se não havia o que retirar.
        """
        prefixo = self.buscar_prefixo(rede, asn_origem)
        relatorio = None
        if prefixo.situacao == ANUNCIADO:
            relatorio = self.retirar(prefixo.rede, asn_origem)
        del self._prefixos[(prefixo.rede, asn_origem)]
        self._ja_anunciados.discard((prefixo.rede, asn_origem))
        return relatorio

    def remover_prefixos_do_as(self, asn_origem: int) -> list[RelatorioMudancas]:
        """Apaga todos os prefixos de um AS e devolve os relatórios das retiradas.

        Chame antes de excluir o AS do cadastro: o motor BGP precisa dele para
        espalhar a retirada.
        """
        relatorios = []
        for prefixo in self.listar_prefixos(asn_origem):
            relatorio = self.excluir_prefixo(prefixo.rede, asn_origem)
            if relatorio is not None:
                relatorios.append(relatorio)
        return relatorios

    # ----- Anúncio e retirada -----

    def anunciar(self, rede: str, asn_origem: int) -> RelatorioMudancas:
        """O AS passa a originar o prefixo; o anúncio se propaga até convergir."""
        prefixo = self.buscar_prefixo(rede, asn_origem)
        if prefixo.situacao == ANUNCIADO:
            raise AnuncioInvalidoError(
                f"O prefixo {prefixo.rede} já está anunciado pelo AS {asn_origem}.")
        evento = f"AS {asn_origem} anunciou {prefixo.rede}"
        antes = tirar_snapshot(self._bgp)
        convergencia = self._bgp.anunciar_prefixo(asn_origem, prefixo.rede)
        self._ja_anunciados.add((prefixo.rede, asn_origem))
        return RelatorioMudancas(
            evento=evento,
            rodadas=convergencia.rodadas,
            mudancas=comparar_com_atual(self._bgp, antes, causa=evento),
            convergiu=convergencia.convergiu,
        )

    def retirar(self, rede: str, asn_origem: int) -> RelatorioMudancas:
        """O AS deixa de originar o prefixo; a retirada se espalha pela rede."""
        prefixo = self.buscar_prefixo(rede, asn_origem)
        if prefixo.situacao != ANUNCIADO:
            raise AnuncioInvalidoError(
                f"O prefixo {prefixo.rede} não está anunciado pelo AS {asn_origem}.")
        return retirar_prefixo(self._bgp, asn_origem, prefixo.rede)

    def _situacao(self, prefixo: Prefixo) -> str:
        if prefixo.rede in self._bgp.estado(prefixo.asn_origem).prefixos_originados:
            return ANUNCIADO
        if (prefixo.rede, prefixo.asn_origem) in self._ja_anunciados:
            return RETIRADO
        return NAO_ANUNCIADO

    # ----- Consultas -----

    def buscar_prefixo(self, rede: str, asn_origem: int) -> Prefixo:
        rede = normalizar_prefixo(rede)
        validar_asn(asn_origem)
        try:
            return self._prefixos[(rede, asn_origem)]
        except KeyError:
            raise PrefixoNaoEncontradoError(
                f"O prefixo {rede} não está cadastrado no AS {asn_origem}."
            ) from None

    def listar_prefixos(self, asn_origem: int | None = None) -> list[Prefixo]:
        """Lista os prefixos (de um AS, se informado), por AS e endereço."""
        itens = [p for p in self._prefixos.values()
                 if asn_origem is None or p.asn_origem == asn_origem]
        return sorted(itens, key=lambda p: (p.asn_origem,
                                            ipaddress.IPv4Network(p.rede)))

    def listar_anunciados(self) -> list[Prefixo]:
        """Prefixos que estão anunciados agora."""
        return [p for p in self.listar_prefixos() if p.situacao == ANUNCIADO]
