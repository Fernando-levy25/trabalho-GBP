"""Parte 7: registro do que mudou nas tabelas de rotas após um evento."""

from copy import deepcopy
from dataclasses import dataclass
from enum import Enum

from motor_bgp_provisorio import (
    Entrega,
    RedeBGP,
    Rota,
    criterio_decisivo,
    selecionar_melhor_rota,
)

TabelasRotas = dict[int, dict[str, Rota]]


class TipoMudanca(Enum):
    NOVA = "NOVA"
    REMOVIDA = "REMOVIDA"
    ALTERADA = "ALTERADA"


@dataclass(frozen=True)
class MudancaRota:
    """Diferença na Loc-RIB de um AS para um prefixo."""

    asn: int
    prefixo: str
    antes: Rota | None
    depois: Rota | None
    tipo: TipoMudanca
    motivo: str


@dataclass(frozen=True)
class RelatorioMudancas:
    evento: str
    rodadas: list[list[Entrega]]
    mudancas: list[MudancaRota]
    convergiu: bool

    @property
    def numero_rodadas(self) -> int:
        return len(self.rodadas)

    def formatar(self) -> str:
        """Texto completo: evento, mensagens por rodada e tabela antes/depois."""
        return "\n".join([
            f"Evento: {self.evento}",
            "",
            *self._linhas_rodadas(),
            "",
            *self._linhas_mudancas(),
        ])

    def _linhas_rodadas(self) -> list[str]:
        if not self.rodadas:
            return ["Nenhuma mensagem foi necessária."]
        linhas = []
        for numero, rodada in enumerate(self.rodadas, start=1):
            linhas.append(f"Rodada {numero}")
            linhas += [f"  {_formatar_entrega(entrega)}" for entrega in rodada]
        situacao = "Convergiu" if self.convergiu else "NÃO convergiu"
        return [*linhas, f"{situacao} em {self.numero_rodadas} rodada(s)."]

    def _linhas_mudancas(self) -> list[str]:
        if not self.mudancas:
            return ["Nenhuma melhor rota mudou."]
        tabela = formatar_tabela(
            ("AS", "Prefixo", "Antes", "Depois", "Mudança"),
            [(str(m.asn), m.prefixo, formatar_rota(m.antes), formatar_rota(m.depois),
              m.tipo.value) for m in self.mudancas])
        motivos = [f"  AS {m.asn}, {m.prefixo}: {m.motivo}" for m in self.mudancas]
        return [tabela, "", "Motivos", *motivos]


def tirar_snapshot(rede: RedeBGP) -> TabelasRotas:
    """Copia as Loc-RIBs de todos os AS, sem referências às tabelas vivas."""
    return {sistema.asn: deepcopy(rede.estado(sistema.asn).loc_rib)
            for sistema in rede.cadastro.listar_as()}


def comparar_com_atual(
        rede: RedeBGP, antes: TabelasRotas, causa: str) -> list[MudancaRota]:
    """Lista as diferenças entre o snapshot e as tabelas atuais, por AS e prefixo."""
    depois = tirar_snapshot(rede)
    mudancas = []
    for asn in sorted(antes):
        for prefixo in sorted(antes[asn].keys() | depois[asn].keys()):
            velha, nova = antes[asn].get(prefixo), depois[asn].get(prefixo)
            if velha != nova:
                motivo = f"{causa}; {_explicar(rede, asn, prefixo, velha, nova)}"
                mudancas.append(MudancaRota(
                    asn, prefixo, velha, nova, _classificar(velha, nova), motivo))
    return mudancas


def _classificar(antes: Rota | None, depois: Rota | None) -> TipoMudanca:
    if antes is None:
        return TipoMudanca.NOVA
    if depois is None:
        return TipoMudanca.REMOVIDA
    return TipoMudanca.ALTERADA


def _explicar(rede: RedeBGP, asn: int, prefixo: str,
              antes: Rota | None, depois: Rota | None) -> str:
    if antes is not None and depois is not None and antes.mesmo_caminho(depois):
        return _explicar_atributos(antes, depois)
    partes = []
    preterida = None  # rota antiga, quando ela perdeu a seleção em vez de sumir
    if antes is not None and antes.vizinho is None:
        partes.append(f"AS {asn} deixou de originar o prefixo")
    elif antes is not None and antes.vizinho is not None:
        preterida = rede.rota_recebida(asn, antes.vizinho, prefixo)
        if preterida is None and _e_preferida(depois, antes):
            # O vizinho só a retirou depois, em reação à troca deste AS.
            preterida = antes
        elif preterida is None:
            partes.append(f"rota via AS {antes.vizinho} descartada")
        elif preterida.as_path != antes.as_path:
            partes.append(f"AS {antes.vizinho} passou a anunciar outro caminho")
    partes.append(_explicar_escolha(depois, preterida))
    return "; ".join(partes)


def _explicar_atributos(antes: Rota, depois: Rota) -> str:
    atributos = (("LOCAL_PREF", antes.local_pref, depois.local_pref),
                 ("MED", antes.med, depois.med))
    diferencas = [f"{nome} {velho} → {novo}"
                  for nome, velho, novo in atributos if velho != novo]
    return f"mesmo caminho, com {' e '.join(diferencas)}"


def _e_preferida(rota: Rota | None, outra: Rota) -> bool:
    return rota is not None and selecionar_melhor_rota([outra, rota]) == rota


def _explicar_escolha(depois: Rota | None, preterida: Rota | None) -> str:
    if depois is None:
        return "nenhuma rota alternativa"
    if depois.vizinho is None:
        return "prefixo originado pelo próprio AS"
    texto = (f"nova melhor rota via AS {depois.vizinho} "
             f"(AS_PATH {formatar_as_path(depois.as_path)})")
    if preterida is not None and preterida != depois:
        texto += (f", preferida à rota via AS {preterida.vizinho} "
                  f"por {criterio_decisivo(depois, preterida)}")
    return texto


# ----- Formatação em texto -----


def formatar_as_path(as_path: tuple[int, ...]) -> str:
    return " ".join(map(str, as_path))


def formatar_rota(rota: Rota | None) -> str:
    if rota is None:
        return "sem rota"
    if rota.vizinho is None:
        return "local"
    return (f"{formatar_as_path(rota.as_path)} "
            f"[NH {rota.next_hop}, LP {rota.local_pref}, MED {rota.med}]")


def formatar_tabela(cabecalho: tuple[str, ...], linhas: list[tuple[str, ...]]) -> str:
    """Alinha as colunas pela célula mais larga."""
    larguras = [max(map(len, coluna)) for coluna in zip(cabecalho, *linhas, strict=True)]
    separador = "-+-".join("-" * largura for largura in larguras)
    texto = [" | ".join(celula.ljust(largura)
                        for celula, largura in zip(linha, larguras, strict=True)).rstrip()
             for linha in (cabecalho, *linhas)]
    return "\n".join([texto[0], separador, *texto[1:]])


def formatar_loc_ribs(tabelas: TabelasRotas) -> str:
    """Melhor rota de cada AS, para exibir o estado da rede."""
    return formatar_tabela(
        ("AS", "Prefixo", "Melhor rota (AS_PATH)"),
        [(str(asn), prefixo, formatar_rota(rota))
         for asn, rotas in sorted(tabelas.items())
         for prefixo, rota in sorted(rotas.items())])


def _formatar_entrega(entrega: Entrega) -> str:
    mensagem = entrega.mensagem
    texto = (f"AS {mensagem.remetente} → AS {mensagem.destinatario}  "
             f"{mensagem.tipo.value} {mensagem.prefixo}")
    if mensagem.anuncio is not None:
        texto += f" AS_PATH {formatar_as_path(mensagem.anuncio.as_path)}"
        texto += f" NEXT_HOP {mensagem.anuncio.next_hop}"
        texto += f" MED {mensagem.anuncio.med}"
    texto += f": {entrega.resultado.value}"
    if entrega.melhor_antes != entrega.melhor_depois:
        texto += (f" ({formatar_rota(entrega.melhor_antes)}"
                  f" → {formatar_rota(entrega.melhor_depois)})")
    return texto
