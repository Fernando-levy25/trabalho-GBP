from dataclasses import dataclass

from bgp.parte1_cadastro_as.cadastro_as import GerenciadorAS
from bgp.parte7_falhas_politicas.falhas_politicas import (
    alterar_local_pref,
    alterar_med,
    derrubar_conexao,
    restaurar_conexao,
)
from bgp.parte3_propagacao.motor_bgp_provisorio import (
    Entrega,
    RedeBGP,
    ResultadoEntrega,
    criterio_decisivo,
    selecionar_melhor_rota,
)
from bgp.parte2_prefixos.prefixos_anuncios import GerenciadorPrefixos, normalizar_prefixo
from bgp.parte7_falhas_politicas.relatorio_mudancas import (
    RelatorioMudancas,
    comparar_com_atual,
    formatar_as_path,
    formatar_rota,
    formatar_tabela,
    tirar_snapshot,
)

REJEITADOS = (
    ResultadoEntrega.REJEITADA_LOOP,
    ResultadoEntrega.REJEITADA_INVALIDO,
)

LIMITE_HISTORICO = 50


@dataclass(frozen=True)
class RegistroAnuncio:

    evento: str
    rodada: int
    entrega: Entrega

    @property
    def rejeitada(self) -> bool:
        return self.entrega.resultado in REJEITADOS

    @property
    def resultado(self) -> str:
        return self.entrega.resultado.value


class InterfaceBGP:

    def __init__(self) -> None:
        self.reiniciar()

    def reiniciar(self) -> None:
        self.cadastro = GerenciadorAS()
        self.bgp = RedeBGP(self.cadastro)
        self.prefixos = GerenciadorPrefixos(self.bgp)
        self.historico: list[RegistroAnuncio] = []
        self.ultimo_relatorio: RelatorioMudancas | None = None


    def cadastrar_as(self, asn: int, nome: str = "", descricao: str = ""):
        return self.cadastro.cadastrar_as(asn, nome, descricao)

    def conectar(self, asn_a: int, asn_b: int) -> RelatorioMudancas:
        antes = tirar_snapshot(self.bgp)
        self.cadastro.conectar(asn_a, asn_b)
        self.bgp.abrir_sessao(asn_a, asn_b)
        convergencia = self.bgp.convergir()
        evento = f"conexão AS {asn_a}–AS {asn_b} criada"
        return self._registrar(RelatorioMudancas(
            evento=evento,
            rodadas=convergencia.rodadas,
            mudancas=comparar_com_atual(self.bgp, antes, causa=evento),
            convergiu=convergencia.convergiu,
        ))

    def derrubar_conexao(self, asn_a: int, asn_b: int) -> RelatorioMudancas:
        return self._registrar(derrubar_conexao(self.bgp, asn_a, asn_b))

    def restaurar_conexao(self, asn_a: int, asn_b: int) -> RelatorioMudancas:
        return self._registrar(restaurar_conexao(self.bgp, asn_a, asn_b))

    def cadastrar_prefixo(self, rede: str, asn_origem: int):
        return self.prefixos.cadastrar_prefixo(rede, asn_origem)

    def anunciar(self, rede: str, asn_origem: int) -> RelatorioMudancas:
        return self._registrar(self.prefixos.anunciar(rede, asn_origem))

    def retirar(self, rede: str, asn_origem: int) -> RelatorioMudancas:
        return self._registrar(self.prefixos.retirar(rede, asn_origem))

    def alterar_local_pref(
            self, asn: int, asn_vizinho: int, valor: int) -> RelatorioMudancas:
        return self._registrar(
            alterar_local_pref(self.bgp, asn, asn_vizinho, valor))

    def alterar_med(
            self, asn: int, asn_vizinho: int, valor: int) -> RelatorioMudancas:
        return self._registrar(alterar_med(self.bgp, asn, asn_vizinho, valor))

    def carregar_cenario_exemplo(self) -> None:
        self.reiniciar()
        self.cadastrar_as(100, "Provedor A", "AS de origem")
        self.cadastrar_as(200, "Provedor B", "AS intermediário")
        self.cadastrar_as(300, "Provedor C", "AS de destino")
        self.conectar(100, 200)
        self.conectar(200, 300)
        self.cadastrar_prefixo("192.168.1.0/24", 100)
        self.anunciar("192.168.1.0/24", 100)
        self.cadastrar_prefixo("10.0.0.0/8", 200)


    def _registrar(self, relatorio: RelatorioMudancas) -> RelatorioMudancas:
        for numero, rodada in enumerate(relatorio.rodadas, start=1):
            for entrega in rodada:
                self.historico.append(
                    RegistroAnuncio(relatorio.evento, numero, entrega))
        self.ultimo_relatorio = relatorio
        return relatorio

    def historico_anuncios(
            self, somente_rejeitados: bool = False,
            limite: int | None = LIMITE_HISTORICO) -> str:
        registros = [r for r in self.historico
                     if not somente_rejeitados or r.rejeitada]
        if not registros:
            if somente_rejeitados:
                return "Nenhum anúncio rejeitado até agora."
            return "Nenhum anúncio trocado até agora."
        if limite is not None and limite > 0:
            registros = registros[-limite:]
        linhas = []
        for registro in registros:
            mensagem = registro.entrega.mensagem
            linhas.append((
                str(registro.rodada),
                f"AS {mensagem.remetente}",
                f"AS {mensagem.destinatario}",
                mensagem.tipo.value,
                mensagem.prefixo,
                registro.resultado,
                registro.entrega.motivo or "-",
            ))
        return formatar_tabela(
            ("Rodada", "De", "Para", "Tipo", "Prefixo", "Resultado", "Motivo"),
            linhas)

    def anuncios_rejeitados(self, limite: int | None = LIMITE_HISTORICO) -> str:
        return self.historico_anuncios(somente_rejeitados=True, limite=limite)

    def formatar_relatorio(self, relatorio: RelatorioMudancas) -> str:
        return _texto_console(relatorio.formatar())

    def ultimo_relatorio_texto(self) -> str:
        if self.ultimo_relatorio is None:
            return "Nenhum evento com mensagens foi executado ainda."
        return self.formatar_relatorio(self.ultimo_relatorio)


    def resumo(self) -> str:
        rejeitadas = sum(1 for registro in self.historico if registro.rejeitada)
        return (f"AS: {len(self.cadastro.listar_as())} | "
                f"Conexões: {len(self.cadastro.listar_conexoes())} | "
                f"Prefixos: {len(self.prefixos.listar_prefixos())} | "
                f"Mensagens: {len(self.historico)} | "
                f"Rejeitadas: {rejeitadas}")

    def visao_geral(self) -> str:
        linhas = ["=== Sistemas Autônomos ==="]
        sistemas = self.cadastro.listar_as()
        if not sistemas:
            linhas.append("  Nenhum AS cadastrado.")
        for sistema in sistemas:
            detalhe = f" - {sistema.nome}" if sistema.nome else ""
            if sistema.descricao:
                detalhe += f" ({sistema.descricao})"
            linhas.append(f"  AS {sistema.asn}{detalhe}")
            vizinhos = (", ".join(f"AS {v}" for v in sorted(sistema.vizinhos))
                        or "nenhum")
            linhas.append(f"    Vizinhos: {vizinhos}")

        linhas += ["", "=== Conexões ==="]
        conexoes = self.cadastro.listar_conexoes()
        if not conexoes:
            linhas.append("  Nenhuma conexão ativa.")
        else:
            linhas.append(formatar_tabela(
                ("AS A", "AS B"),
                [(f"AS {a}", f"AS {b}") for a, b in conexoes]))

        linhas += ["", "=== Prefixos ===", self.prefixos_texto()]
        return "\n".join(linhas)

    def topologia(self) -> str:
        linhas = ["=== Topologia ==="]
        sistemas = self.cadastro.listar_as()
        if not sistemas:
            linhas.append("  Nenhum AS cadastrado.")
        for sistema in sistemas:
            rotulo = f"AS {sistema.asn}"
            if sistema.nome:
                rotulo += f" - {sistema.nome}"
            linhas.append(rotulo)
            vizinhos = sorted(sistema.vizinhos)
            if not vizinhos:
                linhas.append("  +-- (sem conexões)")
            for indice, vizinho in enumerate(vizinhos):
                ramo = "+--" if indice == len(vizinhos) - 1 else "|--"
                linhas.append(f"  {ramo} AS {vizinho}")
        return "\n".join(linhas)

    def prefixos_texto(self) -> str:
        prefixos = self.prefixos.listar_prefixos()
        if not prefixos:
            return "  Nenhum prefixo cadastrado."
        return formatar_tabela(
            ("AS", "Prefixo", "Situação"),
            [(f"AS {p.asn_origem}", p.rede, p.situacao) for p in prefixos])

    def tabela_rotas(self) -> str:
        tabelas = tirar_snapshot(self.bgp)
        linhas = []
        for asn, rotas in sorted(tabelas.items()):
            for prefixo, rota in sorted(rotas.items()):
                origem = ("local" if rota.vizinho is None
                          else f"via AS {rota.vizinho}")
                caminho = formatar_as_path(rota.as_path) or "(vazio)"
                linhas.append((
                    f"AS {asn}", prefixo, origem, caminho,
                    str(rota.next_hop), str(rota.local_pref), str(rota.med),
                ))
        if not linhas:
            return "Nenhuma rota na Loc-RIB. Anuncie um prefixo primeiro."
        return formatar_tabela(
            ("AS", "Prefixo", "Origem", "AS_PATH", "NEXT_HOP",
             "LOCAL_PREF", "MED"),
            linhas)

    def detalhar_rota(self, asn: int, prefixo: str) -> str:
        prefixo = normalizar_prefixo(prefixo)
        estado = self.bgp.estado(asn)
        escolhida = estado.loc_rib.get(prefixo)

        linhas = [f"=== AS {asn} — {prefixo} ==="]
        if escolhida is None:
            linhas.append("Rota escolhida: nenhuma")
        else:
            origem = ("originada localmente" if escolhida.vizinho is None
                      else f"via AS {escolhida.vizinho}")
            linhas.append(
                f"Rota escolhida: {formatar_rota(escolhida)} ({origem})")

        candidatas = []
        for vizinho in sorted(estado.adj_rib_in):
            rota = self.bgp.rota_recebida(asn, vizinho, prefixo)
            if rota is not None:
                candidatas.append(rota)
        linhas.append("")
        linhas.append("Candidatas recebidas (Adj-RIB-In):")
        if not candidatas:
            linhas.append("  nenhuma")
        for rota in sorted(candidatas, key=lambda r: (r.as_path, r.vizinho or 0)):
            linhas.append(f"  via AS {rota.vizinho}: {formatar_rota(rota)}")

        if prefixo in estado.prefixos_originados:
            linhas.append("  local: prefixo originado por este AS")
        if escolhida is not None and len(candidatas) > 1:
            alternativas = [r for r in candidatas if r != escolhida]
            segunda = selecionar_melhor_rota(alternativas)
            if segunda is not None:
                linhas.append("")
                linhas.append(
                    f"Critério sobre a 2ª melhor: "
                    f"{criterio_decisivo(escolhida, segunda)}")

        rejeitados = [r for r in self.historico
                      if r.rejeitada
                      and r.entrega.mensagem.prefixo == prefixo
                      and r.entrega.mensagem.destinatario == asn]
        linhas.append("")
        linhas.append(f"Anúncios rejeitados para este AS: {len(rejeitados)}")
        for registro in rejeitados:
            mensagem = registro.entrega.mensagem
            linhas.append(
                f"  AS {mensagem.remetente} -> AS {asn} "
                f"({registro.resultado}): {registro.entrega.motivo}")
        return "\n".join(linhas)


def _texto_console(texto: str) -> str:
    return texto.replace("→", "->")
