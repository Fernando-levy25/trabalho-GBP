from bgp.parte1_cadastro_as.cadastro_as import ErroAS, GerenciadorAS
from bgp.parte3_propagacao.motor_bgp_provisorio import RedeBGP
from bgp.parte2_prefixos.prefixos_anuncios import GerenciadorPrefixos
from bgp.parte7_falhas_politicas.relatorio_mudancas import formatar_loc_ribs, tirar_snapshot

cadastro = GerenciadorAS()
cadastro.cadastrar_as(100, "Provedor A")
cadastro.cadastrar_as(200, "Provedor B")
cadastro.cadastrar_as(300, "Provedor C")
cadastro.conectar(100, 200)
cadastro.conectar(200, 300)

bgp = RedeBGP(cadastro)
prefixos = GerenciadorPrefixos(bgp)

print("=== Cadastro de prefixos ===")
prefixos.cadastrar_prefixo("192.168.1.0/24", 100)
prefixos.cadastrar_prefixo("10.0.0.0/8", 200)
for p in prefixos.listar_prefixos():
    print(f"  {p}")

print("\n=== Entradas inválidas (devem ser recusadas) ===")
for texto, asn in [("300.1.1.0/24", 100), ("192.168.1/24", 100),
                   ("192.168.1.5/24", 100), ("10.0.0.0/33", 100),
                   ("192.168.1.0/24", 100), ("10.1.0.0/16", 999)]:
    try:
        prefixos.cadastrar_prefixo(texto, asn)
        print(f"  {texto} (AS {asn}) -> ACEITO (era para recusar!)")
    except ErroAS as erro:
        print(f"  {texto} (AS {asn}) -> {erro}")

print("\n=== AS 100 anuncia 192.168.1.0/24 ===")
print(prefixos.anunciar("192.168.1.0/24", 100).formatar())

print("\n=== Melhor rota de cada AS ===")
print(formatar_loc_ribs(tirar_snapshot(bgp)))

print("\n=== Anunciar de novo (deve recusar) ===")
try:
    prefixos.anunciar("192.168.1.0/24", 100)
except ErroAS as erro:
    print(f"  {erro}")

print("\n=== AS 100 retira o anúncio ===")
print(prefixos.retirar("192.168.1.0/24", 100).formatar())

print("\n=== Situação final ===")
for p in prefixos.listar_prefixos():
    print(f"  {p}")
