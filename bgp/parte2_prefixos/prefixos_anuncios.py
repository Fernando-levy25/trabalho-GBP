import ipaddress

from bgp.parte1_cadastro_as.cadastro_as import ErroAS, validar_asn
from bgp.parte7_falhas_politicas.falhas_politicas import retirar_prefixo
from bgp.parte3_propagacao.motor_bgp_provisorio import RedeBGP
from bgp.parte7_falhas_politicas.relatorio_mudancas import RelatorioMudancas, comparar_com_atual, tirar_snapshot

ANUNCIADO = "anunciado"
NAO_ANUNCIADO = "nao_anunciado"
RETIRADO = "retirado"


class ErroPrefixo(ErroAS):
    pass


class PrefixoInvalidoError(ErroPrefixo):
    pass


class PrefixoDuplicadoError(ErroPrefixo):
    pass


class PrefixoNaoEncontradoError(ErroPrefixo):
    pass


class AnuncioInvalidoError(ErroPrefixo):
    pass


def normalizar_prefixo(texto: str) -> str:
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

    def __init__(self, rede: str, asn_origem: int, gerenciador: "GerenciadorPrefixos"):
        self.rede = rede
        self.asn_origem = asn_origem
        self._gerenciador = gerenciador

    @property
    def situacao(self) -> str:
        return self._gerenciador._situacao(self)

    def para_dict(self) -> dict:
        return {"rede": self.rede, "asn_origem": self.asn_origem,
                "situacao": self.situacao}

    def __str__(self) -> str:
        return f"{self.rede} (AS {self.asn_origem}) - {self.situacao}"

    def __repr__(self) -> str:
        return f"Prefixo(rede={self.rede!r}, asn_origem={self.asn_origem})"


class GerenciadorPrefixos:

    def __init__(self, bgp: RedeBGP) -> None:
        self._bgp = bgp
        self._prefixos: dict[tuple[str, int], Prefixo] = {}
        self._ja_anunciados: set[tuple[str, int]] = set()


    def cadastrar_prefixo(self, rede: str, asn_origem: int) -> Prefixo:
        rede = normalizar_prefixo(rede)
        validar_asn(asn_origem)
        self._bgp.cadastro.buscar_as(asn_origem)
        chave = (rede, asn_origem)
        if chave in self._prefixos:
            raise PrefixoDuplicadoError(
                f"O prefixo {rede} já está cadastrado no AS {asn_origem}.")
        prefixo = Prefixo(rede, asn_origem, self)
        self._prefixos[chave] = prefixo
        return prefixo

    def excluir_prefixo(self, rede: str, asn_origem: int) -> RelatorioMudancas | None:
        prefixo = self.buscar_prefixo(rede, asn_origem)
        relatorio = None
        if prefixo.situacao == ANUNCIADO:
            relatorio = self.retirar(prefixo.rede, asn_origem)
        del self._prefixos[(prefixo.rede, asn_origem)]
        self._ja_anunciados.discard((prefixo.rede, asn_origem))
        return relatorio

    def remover_prefixos_do_as(self, asn_origem: int) -> list[RelatorioMudancas]:
        relatorios = []
        for prefixo in self.listar_prefixos(asn_origem):
            relatorio = self.excluir_prefixo(prefixo.rede, asn_origem)
            if relatorio is not None:
                relatorios.append(relatorio)
        return relatorios


    def anunciar(self, rede: str, asn_origem: int) -> RelatorioMudancas:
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
        itens = [p for p in self._prefixos.values()
                 if asn_origem is None or p.asn_origem == asn_origem]
        return sorted(itens, key=lambda p: (p.asn_origem,
                                            ipaddress.IPv4Network(p.rede)))

    def listar_anunciados(self) -> list[Prefixo]:
        return [p for p in self.listar_prefixos() if p.situacao == ANUNCIADO]
