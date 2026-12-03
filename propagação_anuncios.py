from collections import deque
from copy import deepcopy


class PropagadorBGP:
    
    def __init__(self, sistemas_autonomos: dict):
        
        self.sistemas = sistemas_autonomos

    def receber_anuncio(self, asn_destino: int, anuncio: dict) -> bool:
        
        if asn_destino not in self.sistemas:
            raise ValueError(f"AS {asn_destino} não encontrado no simulador.")

        as_atual = self.sistemas[asn_destino]

        
        if asn_destino in anuncio.get("as_path", []):
            return False

        
        nova_rota = deepcopy(anuncio)
        nova_rota["next_hop"] = anuncio.get("remetente")
        nova_rota["as_path"] = [asn_destino] + anuncio.get("as_path", [])

        
        for rota_existente in as_atual["rotas_aprendidas"]:
            if (
                rota_existente["prefixo"] == nova_rota["prefixo"]
                and rota_existente["as_path"] == nova_rota["as_path"]
            ):
                return False

        as_atual["rotas_aprendidas"].append(nova_rota)
        return True

    def propagar_anuncio(self, anuncio_inicial: dict) -> list:
        
        asn_origem = anuncio_inicial["origem"]
        prefixo = anuncio_inicial["prefixo"]
        historico_propagacao = []

        if asn_origem not in self.sistemas:
            raise ValueError(f"AS de origem {asn_origem} não cadastrado.")

        
        anuncio_base = {
            "prefixo": prefixo,
            "origem": asn_origem,
            "remetente": asn_origem,
            "as_path": [asn_origem],
            "next_hop": None,
            "local_pref": anuncio_inicial.get("local_pref", 100),
            "med": anuncio_inicial.get("med", 0),
        }

        
        fila = deque([(asn_origem, anuncio_base)])

        while fila:
            asn_remetente, anuncio_atual = fila.popleft()
            vizinhos = self.sistemas[asn_remetente].get("vizinhos", [])

            for vizinho in vizinhos:
                
                if vizinho == anuncio_atual.get("remetente") and asn_remetente != asn_origem:
                    continue

                pacote_envio = deepcopy(anuncio_atual)
                pacote_envio["remetente"] = asn_remetente

                aceito = self.receber_anuncio(vizinho, pacote_envio)

                if aceito:
                    msg = (
                        f"[PROPAGAÇÃO] AS {asn_remetente} anunciou {prefixo} "
                        f"para AS {vizinho} | AS_PATH aprendido: {[vizinho] + anuncio_atual['as_path']}"
                    )
                    historico_propagacao.append(msg)

                
                    rota_salva = self.sistemas[vizinho]["rotas_aprendidas"][-1]
                    fila.append((vizinho, rota_salva))

        return historico_propagacao


# =====================================================================
# DEMONSTRAÇÃO (Cenário de teste sugerido no roteiro: AS 100 -> 200 -> 300)
# =====================================================================
if __name__ == "__main__":
    # Estrutura simulando o que virá dos Integrantes 1 e 2
    rede_as = {
        100: {"asn": 100, "vizinhos": [200], "rotas_aprendidas": []},
        200: {"asn": 200, "vizinhos": [100, 300], "rotas_aprendidas": []},
        300: {"asn": 300, "vizinhos": [200], "rotas_aprendidas": []},
    }

    anuncio_as100 = {
        "prefixo": "192.168.1.0/24",
        "origem": 100,
    }

    propagador = PropagadorBGP(rede_as)
    logs = propagador.propagar_anuncio(anuncio_as100)

    print("=== LOG DE PROPAGAÇÃO ===")
    for linha in logs:
        print(linha)

    print("\n=== ROTAS APRENDIDAS POR CADA AS ===")
    for asn, dados in rede_as.items():
        print(f"AS {asn}: {dados['rotas_aprendidas']}")