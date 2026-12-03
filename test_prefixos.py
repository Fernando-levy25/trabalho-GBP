import unittest

from cadastro_as import ASNaoEncontradoError, ErroAS, GerenciadorAS
from falhas_politicas import derrubar_conexao, retirar_prefixo
from motor_bgp_provisorio import RedeBGP
from prefixos_anuncios import (
    ANUNCIADO, NAO_ANUNCIADO, RETIRADO, AnuncioInvalidoError, ErroPrefixo,
    GerenciadorPrefixos, PrefixoDuplicadoError, PrefixoInvalidoError,
    PrefixoNaoEncontradoError)
from relatorio_mudancas import TipoMudanca

P = "192.168.1.0/24"


class TestPrefixos(unittest.TestCase):
    """Cenário do enunciado: AS 100 - AS 200 - AS 300."""

    def setUp(self):
        self.cadastro = GerenciadorAS()
        for asn in (100, 200, 300):
            self.cadastro.cadastrar_as(asn)
        self.cadastro.conectar(100, 200)
        self.cadastro.conectar(200, 300)
        self.bgp = RedeBGP(self.cadastro)
        self.p = GerenciadorPrefixos(self.bgp)

    # ----- Cadastro -----

    def test_cadastra_valido(self):
        pre = self.p.cadastrar_prefixo(P, 100)
        self.assertEqual(pre.situacao, NAO_ANUNCIADO)
        self.assertEqual(pre.para_dict(),
                         {"rede": P, "asn_origem": 100, "situacao": NAO_ANUNCIADO})

    def test_formatos_invalidos(self):
        for ruim in ["300.1.1.0/24", "192.168.1/24", "192.168.1.0",
                     "192.168.1.0/33", "192.168.1.5/24", "", "::1/128", 5]:
            with self.assertRaises(PrefixoInvalidoError, msg=repr(ruim)):
                self.p.cadastrar_prefixo(ruim, 100)

    def test_asn_invalido(self):
        for ruim in [0, -1, 65535, "100", True, None]:
            with self.assertRaises(ErroAS, msg=repr(ruim)):
                self.p.cadastrar_prefixo("10.0.0.0/8", ruim)

    def test_as_inexistente(self):
        with self.assertRaises(ASNaoEncontradoError):
            self.p.cadastrar_prefixo("10.0.0.0/8", 999)

    def test_duplicado_no_mesmo_as(self):
        self.p.cadastrar_prefixo("10.0.0.0/8", 100)
        with self.assertRaises(PrefixoDuplicadoError):
            self.p.cadastrar_prefixo("10.0.0.0/8", 100)

    def test_mesmo_prefixo_em_as_diferentes(self):
        self.p.cadastrar_prefixo("10.0.0.0/8", 100)
        self.p.cadastrar_prefixo("10.0.0.0/8", 200)

    def test_nao_encontrado(self):
        with self.assertRaises(PrefixoNaoEncontradoError):
            self.p.anunciar("10.0.0.0/8", 100)

    def test_erros_sao_erroas(self):
        self.assertTrue(issubclass(ErroPrefixo, ErroAS))
        with self.assertRaises(ErroAS):
            self.p.cadastrar_prefixo("lixo", 100)

    def test_listar_em_ordem(self):
        self.p.cadastrar_prefixo("192.168.1.0/24", 200)
        self.p.cadastrar_prefixo("10.0.0.0/8", 100)
        self.p.cadastrar_prefixo("9.0.0.0/8", 100)
        self.assertEqual([(x.asn_origem, x.rede) for x in self.p.listar_prefixos()],
                         [(100, "9.0.0.0/8"), (100, "10.0.0.0/8"),
                          (200, "192.168.1.0/24")])
        self.assertEqual(len(self.p.listar_prefixos(100)), 2)

    # ----- Anúncio: o motor propaga de verdade -----

    def test_anunciar_propaga_pelos_vizinhos(self):
        self.p.cadastrar_prefixo(P, 100)
        relatorio = self.p.anunciar(P, 100)
        self.assertTrue(relatorio.convergiu)
        self.assertEqual(self.bgp.melhor_rota(200, P).as_path, (100,))
        rota_300 = self.bgp.melhor_rota(300, P)
        self.assertEqual(rota_300.as_path, (200, 100))
        self.assertEqual(rota_300.next_hop, 200)
        self.assertEqual(self.p.buscar_prefixo(P, 100).situacao, ANUNCIADO)
        self.assertEqual([x.rede for x in self.p.listar_anunciados()], [P])

    def test_relatorio_do_anuncio(self):
        self.p.cadastrar_prefixo(P, 100)
        relatorio = self.p.anunciar(P, 100)
        self.assertIn(P, relatorio.evento)
        self.assertEqual({m.asn for m in relatorio.mudancas}, {100, 200, 300})
        self.assertTrue(all(m.tipo is TipoMudanca.NOVA for m in relatorio.mudancas))
        self.assertIn("AS 100 → AS 200", relatorio.formatar())

    def test_anunciar_duas_vezes(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        with self.assertRaises(AnuncioInvalidoError):
            self.p.anunciar(P, 100)

    # ----- Retirada -----

    def test_retirar_remove_a_rota_dos_outros_as(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        relatorio = self.p.retirar(P, 100)
        self.assertTrue(relatorio.convergiu)
        for asn in (100, 200, 300):
            self.assertIsNone(self.bgp.melhor_rota(asn, P))
        self.assertTrue(all(m.tipo is TipoMudanca.REMOVIDA
                            for m in relatorio.mudancas))
        self.assertEqual(self.p.buscar_prefixo(P, 100).situacao, RETIRADO)

    def test_retirar_sem_anunciar(self):
        self.p.cadastrar_prefixo(P, 100)
        with self.assertRaises(AnuncioInvalidoError):
            self.p.retirar(P, 100)

    def test_retirar_duas_vezes(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        self.p.retirar(P, 100)
        with self.assertRaises(AnuncioInvalidoError):
            self.p.retirar(P, 100)

    def test_reanunciar_apos_retirada(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        self.p.retirar(P, 100)
        self.p.anunciar(P, 100)
        self.assertEqual(self.bgp.melhor_rota(300, P).as_path, (200, 100))

    def test_situacao_acompanha_retirada_feita_pela_parte_7(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        retirar_prefixo(self.bgp, 100, P)
        self.assertEqual(self.p.buscar_prefixo(P, 100).situacao, RETIRADO)

    # ----- Exclusão -----

    def test_excluir_prefixo_anunciado_retira_antes(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        relatorio = self.p.excluir_prefixo(P, 100)
        self.assertIsNotNone(relatorio)
        self.assertIsNone(self.bgp.melhor_rota(300, P))
        self.assertEqual(self.p.listar_prefixos(), [])

    def test_excluir_prefixo_nao_anunciado(self):
        self.p.cadastrar_prefixo(P, 100)
        self.assertIsNone(self.p.excluir_prefixo(P, 100))

    def test_excluir_e_recadastrar_volta_como_nao_anunciado(self):
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        self.p.excluir_prefixo(P, 100)
        self.assertEqual(self.p.cadastrar_prefixo(P, 100).situacao, NAO_ANUNCIADO)

    def test_remover_prefixos_do_as(self):
        self.p.cadastrar_prefixo("10.0.0.0/8", 100)
        self.p.cadastrar_prefixo(P, 100)
        self.p.cadastrar_prefixo("172.16.0.0/16", 200)
        self.p.anunciar("10.0.0.0/8", 100)
        relatorios = self.p.remover_prefixos_do_as(100)
        self.assertEqual(len(relatorios), 1)
        self.assertEqual([x.asn_origem for x in self.p.listar_prefixos()], [200])
        self.assertIsNone(self.bgp.melhor_rota(300, "10.0.0.0/8"))

    # ----- Com falha de enlace (parte 7) -----

    def test_anuncio_com_enlace_derrubado_nao_chega_ao_outro_lado(self):
        derrubar_conexao(self.bgp, 200, 300)
        self.p.cadastrar_prefixo(P, 100)
        self.p.anunciar(P, 100)
        self.assertIsNotNone(self.bgp.melhor_rota(200, P))
        self.assertIsNone(self.bgp.melhor_rota(300, P))


if __name__ == "__main__":
    unittest.main()
