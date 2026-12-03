from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum
from ipaddress import ip_network
from bgp.parte6_loops.prevencao_loops import verificar_loop, validar_anuncio

from bgp.parte1_cadastro_as.cadastro_as import ErroAS, GerenciadorAS
from bgp.parte4_atributos.atributos_rota import Anuncio, LOCAL_PREF_PADRAO, MED_PADRAO, Rota

MAX_RODADAS = 50


class PrefixoInvalidoError(ErroAS):
    pass


def normalizar_prefixo(prefixo: str) -> str:
    try:
        return str(ip_network(prefixo))
    except ValueError as erro:
        raise PrefixoInvalidoError(f"Prefixo inválido: {prefixo!r}") from erro


def _chave_preferencia(rota: Rota) -> tuple[bool, int, int, int, int]:
    return (rota.vizinho is not None, -rota.local_pref, len(rota.as_path),
            rota.med, rota.vizinho or 0)


def selecionar_melhor_rota(candidatas: Iterable[Rota]) -> Rota | None:
    return min(candidatas, key=_chave_preferencia, default=None)


def criterio_decisivo(vencedora: Rota, perdedora: Rota) -> str:
    if vencedora.vizinho is None:
        return "origem local"
    if vencedora.local_pref != perdedora.local_pref:
        return f"maior LOCAL_PREF ({vencedora.local_pref} > {perdedora.local_pref})"
    if len(vencedora.as_path) != len(perdedora.as_path):
        return f"menor AS_PATH ({len(vencedora.as_path)} < {len(perdedora.as_path)})"
    if vencedora.med != perdedora.med:
        return f"menor MED ({vencedora.med} < {perdedora.med})"
    return f"menor ASN do vizinho ({vencedora.vizinho} < {perdedora.vizinho})"


class TipoMensagem(Enum):
    UPDATE = "UPDATE"
    WITHDRAW = "WITHDRAW"


class ResultadoEntrega(Enum):
    ACEITA = "aceita"
    REJEITADA_LOOP = "rejeitada por loop"
    IGNORADA = "ignorada"
    MELHOR_ROTA_TROCADA = "melhor rota trocada"
    REJEITADA_INVALIDO = "rejeitada por inválido"


@dataclass(frozen=True)
class Mensagem:
    remetente: int
    destinatario: int
    tipo: TipoMensagem
    prefixo: str
    anuncio: Anuncio | None = None

    @property
    def as_path(self) -> tuple[int, ...]:
        return self.anuncio.as_path if self.anuncio else ()


@dataclass(frozen=True)
class Entrega:

    mensagem: Mensagem
    resultado: ResultadoEntrega
    melhor_antes: Rota | None
    melhor_depois: Rota | None
    motivo: str | None = None


@dataclass(frozen=True)
class Convergencia:
    rodadas: list[list[Entrega]]
    convergiu: bool


@dataclass
class EstadoBGP:

    prefixos_originados: set[str] = field(default_factory=set)
    adj_rib_in: dict[int, dict[str, Anuncio]] = field(default_factory=dict)
    loc_rib: dict[str, Rota] = field(default_factory=dict)
    adj_rib_out: dict[int, dict[str, Anuncio]] = field(default_factory=dict)
    local_pref_entrada: dict[int, int] = field(default_factory=dict)
    med_saida: dict[int, int] = field(default_factory=dict)


class RedeBGP:

    def __init__(self, cadastro: GerenciadorAS) -> None:
        self.cadastro = cadastro
        self._estados: dict[int, EstadoBGP] = {}
        self._fila: list[Mensagem] = []
        self.conexoes_inativas: set[frozenset[int]] = set()


    def estado(self, asn: int) -> EstadoBGP:
        self.cadastro.buscar_as(asn)
        return self._estados.setdefault(asn, EstadoBGP())

    def melhor_rota(self, asn: int, prefixo: str) -> Rota | None:
        return self.estado(asn).loc_rib.get(prefixo)

    def rota_recebida(self, asn: int, vizinho: int, prefixo: str) -> Rota | None:
        estado = self.estado(asn)
        anuncio = estado.adj_rib_in.get(vizinho, {}).get(prefixo)
        if anuncio is None:
            return None
        return Rota(prefixo, anuncio.as_path, anuncio.next_hop, anuncio.med, vizinho,
                    estado.local_pref_entrada.get(vizinho, LOCAL_PREF_PADRAO))


    def anunciar_prefixo(self, asn: int, prefixo: str) -> Convergencia:
        prefixo = normalizar_prefixo(prefixo)
        self.estado(asn).prefixos_originados.add(prefixo)
        self._reavaliar(asn, [prefixo])
        return self.convergir()

    def retirar_origem(self, asn: int, prefixo: str) -> None:
        self.estado(asn).prefixos_originados.discard(prefixo)
        self._reavaliar(asn, [prefixo])

    def abrir_sessao(self, asn_a: int, asn_b: int) -> None:
        for asn, vizinho in ((asn_a, asn_b), (asn_b, asn_a)):
            for prefixo in sorted(self.estado(asn).loc_rib):
                self._exportar_para(asn, vizinho, prefixo)

    def encerrar_sessao(self, asn_a: int, asn_b: int) -> None:
        par = {asn_a, asn_b}
        self._fila = [m for m in self._fila if {m.remetente, m.destinatario} != par]
        for asn, vizinho in ((asn_a, asn_b), (asn_b, asn_a)):
            estado = self.estado(asn)
            estado.adj_rib_out.pop(vizinho, None)
            self._reavaliar(asn, estado.adj_rib_in.pop(vizinho, {}))

    def definir_local_pref(self, asn: int, vizinho: int, valor: int) -> None:
        estado = self.estado(asn)
        estado.local_pref_entrada[vizinho] = valor
        self._reavaliar(asn, estado.adj_rib_in.get(vizinho, {}))

    def definir_med(self, asn: int, vizinho: int, valor: int) -> None:
        estado = self.estado(asn)
        estado.med_saida[vizinho] = valor
        if self.cadastro.estao_conectados(asn, vizinho):
            for prefixo in sorted(estado.loc_rib):
                self._exportar_para(asn, vizinho, prefixo)


    def convergir(self, max_rodadas: int = MAX_RODADAS) -> Convergencia:
        rodadas: list[list[Entrega]] = []
        while self._fila and len(rodadas) < max_rodadas:
            mensagens, self._fila = self._fila, []
            rodadas.append([self._entregar(mensagem) for mensagem in mensagens])
            for asn, prefixo in sorted({(m.destinatario, m.prefixo) for m in mensagens}):
                self._exportar(asn, prefixo)
        return Convergencia(rodadas, convergiu=not self._fila)

    def _entregar(self, mensagem: Mensagem) -> Entrega:
        asn, prefixo = mensagem.destinatario, mensagem.prefixo
        antes = self.melhor_rota(asn, prefixo)
        resultado, motivo = self._atualizar_adj_rib_in(mensagem)
        self._selecionar(asn, prefixo)
        depois = self.melhor_rota(asn, prefixo)
        if resultado is ResultadoEntrega.ACEITA and not _mesma_escolha(antes, depois):
            resultado = ResultadoEntrega.MELHOR_ROTA_TROCADA
        return Entrega(mensagem, resultado, antes, depois, motivo)

    def _atualizar_adj_rib_in(self, mensagem: Mensagem) -> tuple[ResultadoEntrega, str | None]:
        tabela = self.estado(mensagem.destinatario).adj_rib_in.setdefault(
            mensagem.remetente, {})
        anterior = tabela.pop(mensagem.prefixo, None)
        motivo = verificar_loop(mensagem.destinatario, mensagem.as_path)
        if motivo is not None:
            return ResultadoEntrega.REJEITADA_LOOP, motivo
        if mensagem.anuncio is not None:
            motivo = validar_anuncio(mensagem.remetente, mensagem.as_path)
            if motivo is not None:
                return ResultadoEntrega.REJEITADA_INVALIDO, motivo
            tabela[mensagem.prefixo] = mensagem.anuncio
        if mensagem.anuncio == anterior:
            return ResultadoEntrega.IGNORADA, None
        return ResultadoEntrega.ACEITA, None

    def _reavaliar(self, asn: int, prefixos: Iterable[str]) -> None:
        for prefixo in sorted(prefixos):
            self._selecionar(asn, prefixo)
            self._exportar(asn, prefixo)

    def _selecionar(self, asn: int, prefixo: str) -> None:
        estado = self.estado(asn)
        recebidas = (self.rota_recebida(asn, v, prefixo) for v in estado.adj_rib_in)
        candidatas = [rota for rota in recebidas if rota is not None]
        if prefixo in estado.prefixos_originados:
            candidatas.append(
                Rota(prefixo, (), asn, MED_PADRAO, None, LOCAL_PREF_PADRAO))
        melhor = selecionar_melhor_rota(candidatas)
        if melhor is None:
            estado.loc_rib.pop(prefixo, None)
        else:
            estado.loc_rib[prefixo] = melhor

    def _exportar(self, asn: int, prefixo: str) -> None:
        for vizinho in sorted(self.cadastro.buscar_as(asn).vizinhos):
            self._exportar_para(asn, vizinho, prefixo)

    def _exportar_para(self, asn: int, vizinho: int, prefixo: str) -> None:
        enviados = self.estado(asn).adj_rib_out.setdefault(vizinho, {})
        anuncio = self._montar_anuncio(asn, vizinho, prefixo)
        if anuncio == enviados.get(prefixo):
            return
        if anuncio is None:
            del enviados[prefixo]
            tipo = TipoMensagem.WITHDRAW
        else:
            enviados[prefixo] = anuncio
            tipo = TipoMensagem.UPDATE
        self._fila.append(Mensagem(asn, vizinho, tipo, prefixo, anuncio))

    def _montar_anuncio(self, asn: int, vizinho: int, prefixo: str) -> Anuncio | None:
        melhor = self.melhor_rota(asn, prefixo)
        if melhor is None or melhor.vizinho == vizinho:
            return None
        med = self.estado(asn).med_saida.get(vizinho, MED_PADRAO)
        return Anuncio(prefixo, (asn, *melhor.as_path), asn, med)


def _mesma_escolha(antes: Rota | None, depois: Rota | None) -> bool:
    if antes is None:
        return depois is None
    return antes.mesmo_caminho(depois)
