"""Parte 4 — Atributos de rota BGP.

Contém apenas as estruturas de dado e constantes relativas aos atributos de
rota que viajam em anúncios (AS_PATH, MED, NEXT_HOP) e ao atributo local de
rota (LOCAL_PREF), aplicado pelo AS receptor.

LOCAL_PREF é local a um AS: não viaja em Anuncio. Ele é armazenado em Rota,
representando a preferência atribuída pelo AS receptor à rota recebida.
"""

from dataclasses import dataclass

LOCAL_PREF_PADRAO = 100
MED_PADRAO = 0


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
