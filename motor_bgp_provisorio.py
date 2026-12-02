"""PROVISÓRIO: substitui as partes 2 a 6 enquanto elas não existem.

Simplificações: um roteador por AS, apenas eBGP e o próprio ASN como NEXT_HOP.
Ao integrar, cada seção abaixo dá lugar ao módulo do integrante responsável.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum
from ipaddress import ip_network

from cadastro_as import ErroAS, GerenciadorAS

LOCAL_PREF_PADRAO = 100
MED_PADRAO = 0
# Algumas combinações de LOCAL_PREF oscilam para sempre; o limite as interrompe.
MAX_RODADAS = 50


class PrefixoInvalidoError(ErroAS):
    """O texto informado não é um prefixo IP em notação CIDR."""


# ----- Partes 2 e 4: prefixos, anúncios e atributos -----


def normalizar_prefixo(prefixo: str) -> str:
    """Valida o prefixo e devolve sua forma canônica."""
    try:
        return str(ip_network(prefixo))
    except ValueError as erro:
        raise PrefixoInvalidoError(f"Prefixo inválido: {prefixo!r}") from erro


@dataclass(frozen=True)
class Anuncio:
    """Atributos que viajam entre AS. LOCAL_PREF não existe aqui de propósito."""

    prefixo: str
    as_path: tuple[int, ...]
    next_hop: int
    med: int


@dataclass(frozen=True)
class Rota:
    """Rota vista por um AS, já com a política de entrada (LOCAL_PREF) aplicada."""

    prefixo: str
    as_path: tuple[int, ...]
    next_hop: int
    med: int
    vizinho: int | None  # None: prefixo originado pelo próprio AS
    local_pref: int

    def mesmo_caminho(self, outra: "Rota | None") -> bool:
        """Ignora LOCAL_PREF e MED: diz se o tráfego segue pelo mesmo caminho."""
        return outra is not None and (
            (self.vizinho, self.as_path) == (outra.vizinho, outra.as_path))


# ----- Parte 5: seleção da melhor rota -----


def _chave_preferencia(rota: Rota) -> tuple[bool, int, int, int, int]:
    """Ordem didática; a menor chave vence.

    O MED é comparado mesmo entre vizinhos diferentes (always-compare-med).
    """
    return (rota.vizinho is not None, -rota.local_pref, len(rota.as_path),
            rota.med, rota.vizinho or 0)


def selecionar_melhor_rota(candidatas: Iterable[Rota]) -> Rota | None:
    """Escolhe a rota que vai para a Loc-RIB, ou None se não houver candidata."""
    return min(candidatas, key=_chave_preferencia, default=None)


def criterio_decisivo(vencedora: Rota, perdedora: Rota) -> str:
    """Explica o primeiro critério da ordem de seleção que separou as duas rotas."""
    if vencedora.vizinho is None:
        return "origem local"
    if vencedora.local_pref != perdedora.local_pref:
        return f"maior LOCAL_PREF ({vencedora.local_pref} > {perdedora.local_pref})"
    if len(vencedora.as_path) != len(perdedora.as_path):
        return f"menor AS_PATH ({len(vencedora.as_path)} < {len(perdedora.as_path)})"
    if vencedora.med != perdedora.med:
        return f"menor MED ({vencedora.med} < {perdedora.med})"
    return f"menor ASN do vizinho ({vencedora.vizinho} < {perdedora.vizinho})"


# ----- Parte 3: mensagens e propagação em rodadas -----


class TipoMensagem(Enum):
    UPDATE = "UPDATE"
    WITHDRAW = "WITHDRAW"


class ResultadoEntrega(Enum):
    ACEITA = "aceita"
    REJEITADA_LOOP = "rejeitada por loop"
    IGNORADA = "ignorada"
    MELHOR_ROTA_TROCADA = "melhor rota trocada"


@dataclass(frozen=True)
class Mensagem:
    remetente: int
    destinatario: int
    tipo: TipoMensagem
    prefixo: str
    anuncio: Anuncio | None = None  # None em WITHDRAW

    @property
    def as_path(self) -> tuple[int, ...]:
        return self.anuncio.as_path if self.anuncio else ()


@dataclass(frozen=True)
class Entrega:
    """Mensagem entregue, com a melhor rota do destino antes e depois dela."""

    mensagem: Mensagem
    resultado: ResultadoEntrega
    melhor_antes: Rota | None
    melhor_depois: Rota | None


@dataclass(frozen=True)
class Convergencia:
    rodadas: list[list[Entrega]]
    convergiu: bool


@dataclass
class EstadoBGP:
    """Tabelas e políticas de um AS."""

    prefixos_originados: set[str] = field(default_factory=set)
    adj_rib_in: dict[int, dict[str, Anuncio]] = field(default_factory=dict)
    loc_rib: dict[str, Rota] = field(default_factory=dict)
    adj_rib_out: dict[int, dict[str, Anuncio]] = field(default_factory=dict)
    local_pref_entrada: dict[int, int] = field(default_factory=dict)
    med_saida: dict[int, int] = field(default_factory=dict)


class RedeBGP:
    """Estado BGP dos AS do cadastro compartilhado, indexado por ASN."""

    def __init__(self, cadastro: GerenciadorAS) -> None:
        self.cadastro = cadastro
        self._estados: dict[int, EstadoBGP] = {}
        self._fila: list[Mensagem] = []
        # O cadastro apaga a conexão ao desconectar; aqui fica o que pode voltar.
        self.conexoes_inativas: set[frozenset[int]] = set()

    # ----- Consultas -----

    def estado(self, asn: int) -> EstadoBGP:
        """Tabelas do AS; levanta ASNaoEncontradoError se ele não existir."""
        self.cadastro.buscar_as(asn)
        return self._estados.setdefault(asn, EstadoBGP())

    def melhor_rota(self, asn: int, prefixo: str) -> Rota | None:
        return self.estado(asn).loc_rib.get(prefixo)

    def rota_recebida(self, asn: int, vizinho: int, prefixo: str) -> Rota | None:
        """Rota da Adj-RIB-In com o LOCAL_PREF vigente aplicado."""
        estado = self.estado(asn)
        anuncio = estado.adj_rib_in.get(vizinho, {}).get(prefixo)
        if anuncio is None:
            return None
        return Rota(prefixo, anuncio.as_path, anuncio.next_hop, anuncio.med, vizinho,
                    estado.local_pref_entrada.get(vizinho, LOCAL_PREF_PADRAO))

    # ----- Eventos -----

    def anunciar_prefixo(self, asn: int, prefixo: str) -> Convergencia:
        """Faz o AS originar o prefixo e propaga o anúncio até convergir."""
        prefixo = normalizar_prefixo(prefixo)
        self.estado(asn).prefixos_originados.add(prefixo)
        self._reavaliar(asn, [prefixo])
        return self.convergir()

    def retirar_origem(self, asn: int, prefixo: str) -> None:
        """O AS deixa de originar o prefixo; pode continuar a aprendê-lo de outro."""
        self.estado(asn).prefixos_originados.discard(prefixo)
        self._reavaliar(asn, [prefixo])

    def abrir_sessao(self, asn_a: int, asn_b: int) -> None:
        """Cada lado envia ao outro suas melhores rotas atuais."""
        for asn, vizinho in ((asn_a, asn_b), (asn_b, asn_a)):
            for prefixo in sorted(self.estado(asn).loc_rib):
                self._exportar_para(asn, vizinho, prefixo)

    def encerrar_sessao(self, asn_a: int, asn_b: int) -> None:
        """Os dois lados esquecem o que trocaram e reavaliam os prefixos afetados.

        Deve ser chamada depois que a conexão já saiu do cadastro.
        """
        par = {asn_a, asn_b}
        self._fila = [m for m in self._fila if {m.remetente, m.destinatario} != par]
        for asn, vizinho in ((asn_a, asn_b), (asn_b, asn_a)):
            estado = self.estado(asn)
            estado.adj_rib_out.pop(vizinho, None)
            self._reavaliar(asn, estado.adj_rib_in.pop(vizinho, {}))

    def definir_local_pref(self, asn: int, vizinho: int, valor: int) -> None:
        """Política de entrada: reaplicada às rotas já recebidas do vizinho."""
        estado = self.estado(asn)
        estado.local_pref_entrada[vizinho] = valor
        self._reavaliar(asn, estado.adj_rib_in.get(vizinho, {}))

    def definir_med(self, asn: int, vizinho: int, valor: int) -> None:
        """Política de saída: reenvia as rotas apenas ao vizinho escolhido."""
        estado = self.estado(asn)
        estado.med_saida[vizinho] = valor
        if self.cadastro.estao_conectados(asn, vizinho):
            for prefixo in sorted(estado.loc_rib):
                self._exportar_para(asn, vizinho, prefixo)

    # ----- Propagação -----

    def convergir(self, max_rodadas: int = MAX_RODADAS) -> Convergencia:
        """Entrega a fila em rodadas; as respostas ficam para a rodada seguinte."""
        rodadas: list[list[Entrega]] = []
        while self._fila and len(rodadas) < max_rodadas:
            mensagens, self._fila = self._fila, []
            rodadas.append([self._entregar(mensagem) for mensagem in mensagens])
            # Só anuncia no fim da rodada, para não divulgar escolhas intermediárias.
            for asn, prefixo in sorted({(m.destinatario, m.prefixo) for m in mensagens}):
                self._exportar(asn, prefixo)
        return Convergencia(rodadas, convergiu=not self._fila)

    def _entregar(self, mensagem: Mensagem) -> Entrega:
        asn, prefixo = mensagem.destinatario, mensagem.prefixo
        antes = self.melhor_rota(asn, prefixo)
        resultado = self._atualizar_adj_rib_in(mensagem)
        self._selecionar(asn, prefixo)
        depois = self.melhor_rota(asn, prefixo)
        if resultado is ResultadoEntrega.ACEITA and not _mesma_escolha(antes, depois):
            resultado = ResultadoEntrega.MELHOR_ROTA_TROCADA
        return Entrega(mensagem, resultado, antes, depois)

    def _atualizar_adj_rib_in(self, mensagem: Mensagem) -> ResultadoEntrega:
        """Toda mensagem substitui a rota anterior do vizinho (retirada implícita)."""
        tabela = self.estado(mensagem.destinatario).adj_rib_in.setdefault(
            mensagem.remetente, {})
        anterior = tabela.pop(mensagem.prefixo, None)
        # Parte 6: o próprio ASN no AS_PATH indica que o anúncio deu a volta.
        if mensagem.destinatario in mensagem.as_path:
            return ResultadoEntrega.REJEITADA_LOOP
        if mensagem.anuncio is not None:
            tabela[mensagem.prefixo] = mensagem.anuncio
        if mensagem.anuncio == anterior:
            return ResultadoEntrega.IGNORADA
        return ResultadoEntrega.ACEITA

    def _reavaliar(self, asn: int, prefixos: Iterable[str]) -> None:
        """Refaz a seleção dos prefixos afetados e anuncia o que tiver mudado."""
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
        """Compara com a Adj-RIB-Out e só envia mensagem se algo mudou."""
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
        """None quando não há o que anunciar ou a rota veio do próprio vizinho."""
        melhor = self.melhor_rota(asn, prefixo)
        if melhor is None or melhor.vizinho == vizinho:
            return None
        # O MED recebido não é repassado: vale apenas a política de saída deste AS.
        med = self.estado(asn).med_saida.get(vizinho, MED_PADRAO)
        return Anuncio(prefixo, (asn, *melhor.as_path), asn, med)


def _mesma_escolha(antes: Rota | None, depois: Rota | None) -> bool:
    if antes is None:
        return depois is None
    return antes.mesmo_caminho(depois)
