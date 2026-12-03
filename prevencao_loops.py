'''
6. Prevenção de loops

'''

def verificar_loop(asn_local: int, as_path: tuple[int, ...]) -> str | None:
    # Devolve o motivo da rejeição, ou None se o anúncio pode ser usado
    if asn_local in as_path:
        return (f"AS {asn_local} já aparece no AS_PATH {as_path}: " 
                "o anúncio deu a volta e voltou ao próprio AS")
    return None

def validar_anuncio(vizinho: int, as_path: tuple[int, ...]) -> str | None:
    # Anúncio do vizinho deve começar pelo próprio vizinho
    if not as_path or as_path[0] != vizinho:
        return f"AS_PATH {as_path} não começa pelo vizinho {vizinho}"
    return None

def demo() -> None:
    assert validar_anuncio(200, (200, 100)) is None
    assert validar_anuncio(200, (300, 100)) is not None
    assert validar_anuncio(200, ()) is not None


if __name__ == "__main__":
    demo()
    print("prevencao_loops: ok")