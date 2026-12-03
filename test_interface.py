"""Testes da interface e do fluxo completo (Parte 8).

Execute:

    python3 -m unittest test_interface -v
"""

import unittest

from cadastro_as import ASNaoEncontradoError, ErroAS
from interface_bgp import InterfaceBGP
from prefixos_anuncios import PrefixoInvalidoError

P = "192.168.1.0/24"


class TestInterfaceBGP(unittest.TestCase):
    """Cenário base: AS 100 – AS 200 – AS 300, prefixo anunciado por 100."""

    def setUp(self):
        self.ui = InterfaceBGP()
        for asn, nome in ((100, "Provedor A"),
                          (200, "Provedor B"),
                          (300, "Provedor C")):
            self.ui.cadastrar_as(asn, nome)
        self.ui.conectar(100, 200)
        self.ui.conectar(200, 300)
        self.ui.cadastrar_prefixo(P, 100)
        self.ui.anunciar(P, 100)

    # ----- Visualizações -----

    def test_visao_geral_mostra_as_conexoes_e_prefixos(self):
        texto = self.ui.visao_geral()
        self.assertIn("AS 100 - Provedor A", texto)
        self.assertIn("Vizinhos: AS 200", texto)
        self.assertIn("AS 100", texto)
        self.assertIn("AS 200", texto)
        self.assertIn("AS 300", texto)
        self.assertIn(P, texto)
        self.assertIn("anunciado", texto)

    def test_topologia_lista_adjacencia(self):
        texto = self.ui.topologia()
        self.assertIn("AS 200 - Provedor B", texto)
        self.assertIn("|-- AS 100", texto)
        self.assertIn("+-- AS 300", texto)

    def test_tabela_rotas_mostra_a_rota_escolhida(self):
        texto = self.ui.tabela_rotas()
        self.assertIn(P, texto)
        self.assertIn("local", texto)          # AS 100 origina o prefixo
        self.assertIn("via AS 200", texto)     # AS 300 aprende por 200
        self.assertIn("200 100", texto)        # AS_PATH visto pelo AS 300

    def test_detalhar_rota_mostra_candidatas(self):
        texto = self.ui.detalhar_rota(300, P)
        self.assertIn("Rota escolhida", texto)
        self.assertIn("via AS 200", texto)
        self.assertIn("200 100", texto)
        self.assertIn("Candidatas recebidas", texto)

    def test_detalhar_rota_local(self):
        texto = self.ui.detalhar_rota(100, P)
        self.assertIn("originada localmente", texto)
        self.assertIn("local: prefixo originado por este AS", texto)

    def test_historico_mostra_anuncios_trocados(self):
        texto = self.ui.historico_anuncios()
        self.assertIn("UPDATE", texto)
        self.assertIn(P, texto)
        self.assertIn("AS 100", texto)
        self.assertIn("AS 200", texto)
        self.assertEqual(len(self.ui.historico), 2)

    def test_anuncios_rejeitados_vazio_quando_tudo_esta_ok(self):
        self.assertEqual(self.ui.anuncios_rejeitados(),
                         "Nenhum anúncio rejeitado até agora.")

    def test_relatorio_e_seguro_para_console_windows(self):
        texto = self.ui.ultimo_relatorio_texto()
        self.assertIn("->", texto)
        self.assertNotIn("\u2192", texto)

    def test_resumo(self):
        texto = self.ui.resumo()
        self.assertIn("AS: 3", texto)
        self.assertIn("Conexões: 2", texto)
        self.assertIn("Prefixos: 1", texto)
        self.assertIn("Rejeitadas: 0", texto)

    # ----- Loop e rejeição -----

    def test_enlace_extra_fecha_ciclo_e_gera_rejeicao_por_loop(self):
        self.ui.conectar(300, 100)
        self.assertTrue(any(r.rejeitada for r in self.ui.historico))
        texto = self.ui.anuncios_rejeitados()
        self.assertIn("rejeitada por loop", texto)
        self.assertIn("AS_PATH", texto)
        # A rota direta (1 AS) passa a ser a melhor no AS 300.
        self.assertEqual(self.ui.bgp.melhor_rota(300, P).as_path, (100,))

    # ----- Falhas e restauração -----

    def test_derrubar_e_restaurar_conexao(self):
        relatorio = self.ui.derrubar_conexao(200, 300)
        self.assertTrue(relatorio.convergiu)
        self.assertIsNone(self.ui.bgp.melhor_rota(300, P))

        relatorio = self.ui.restaurar_conexao(200, 300)
        self.assertTrue(relatorio.convergiu)
        self.assertEqual(self.ui.bgp.melhor_rota(300, P).as_path, (200, 100))

    # ----- Políticas -----

    def test_local_pref_muda_a_rota_escolhida(self):
        ui = InterfaceBGP()
        for asn in (100, 200, 300, 400):
            ui.cadastrar_as(asn)
        for a, b in ((100, 200), (100, 300), (200, 400), (300, 400)):
            ui.conectar(a, b)
        ui.cadastrar_prefixo(P, 100)
        ui.anunciar(P, 100)

        # Empate: o desempate é o menor ASN do vizinho (200).
        self.assertEqual(ui.bgp.melhor_rota(400, P).vizinho, 200)

        relatorio = ui.alterar_local_pref(400, 300, 200)
        self.assertTrue(relatorio.convergiu)
        self.assertEqual(ui.bgp.melhor_rota(400, P).vizinho, 300)

    def test_med_alterado_chega_ao_vizinho(self):
        relatorio = self.ui.alterar_med(200, 300, 50)
        self.assertTrue(relatorio.convergiu)
        self.assertEqual(self.ui.bgp.melhor_rota(300, P).med, 50)

    # ----- Retirada -----

    def test_retirar_anuncio_limpa_as_tabelas(self):
        relatorio = self.ui.retirar(P, 100)
        self.assertTrue(relatorio.convergiu)
        for asn in (100, 200, 300):
            self.assertIsNone(self.ui.bgp.melhor_rota(asn, P))
        self.assertIn("retirado", self.ui.prefixos_texto())

    # ----- Erros e recarga -----

    def test_erros_dos_modulos_chegam_a_interface(self):
        with self.assertRaises(ASNaoEncontradoError):
            self.ui.detalhar_rota(999, P)
        with self.assertRaises(ErroAS):
            self.ui.conectar(100, 999)
        with self.assertRaises(PrefixoInvalidoError):
            self.ui.cadastrar_prefixo("300.1.1.0/24", 100)
        with self.assertRaises(PrefixoInvalidoError):
            self.ui.detalhar_rota(100, "lixo")

    def test_carregar_cenario_exemplo(self):
        ui = InterfaceBGP()
        ui.carregar_cenario_exemplo()
        self.assertEqual(len(ui.cadastro.listar_as()), 3)
        self.assertEqual(len(ui.cadastro.listar_conexoes()), 2)
        self.assertEqual(len(ui.prefixos.listar_prefixos()), 2)
        self.assertEqual(ui.bgp.melhor_rota(300, P).as_path, (200, 100))

    def test_reiniciar_apaga_tudo(self):
        self.ui.reiniciar()
        self.assertEqual(self.ui.cadastro.listar_as(), [])
        self.assertEqual(self.ui.cadastro.listar_conexoes(), [])
        self.assertEqual(self.ui.historico, [])
        self.assertIsNone(self.ui.ultimo_relatorio)


if __name__ == "__main__":
    unittest.main()
