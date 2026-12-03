from dataclasses import dataclass

LOCAL_PREF_PADRAO = 100
MED_PADRAO = 0


@dataclass(frozen=True)
class Anuncio:

    prefixo: str
    as_path: tuple[int, ...]
    next_hop: int
    med: int


@dataclass(frozen=True)
class Rota:

    prefixo: str
    as_path: tuple[int, ...]
    next_hop: int
    med: int
    vizinho: int | None
    local_pref: int

    def mesmo_caminho(self, outra: "Rota | None") -> bool:
        return outra is not None and (
            (self.vizinho, self.as_path) == (outra.vizinho, outra.as_path))
