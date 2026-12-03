from bgp.parte1_cadastro_as.cadastro_as import GerenciadorAS

rede = GerenciadorAS()

rede.cadastrar_as(100, "Provedor A", "AS de origem")
rede.cadastrar_as(200, "Provedor B", "AS intermediário")
rede.cadastrar_as(300, "Provedor C", "AS de destino")

rede.conectar(100, 200)
rede.conectar(200, 300)

print("=== Sistemas Autônomos cadastrados ===")
for sistema in rede.listar_as():
    print(f"  {sistema}")

print("\n=== Conexões ativas ===")
for a, b in rede.listar_conexoes():
    print(f"  AS {a} <-> AS {b}")

rede.editar_as(100, nome="Provedor A (Editado)")
print("\n=== Após editar AS 100 ===")
print(f"  {rede.buscar_as(100)}")

rede.desconectar(200, 300)
print("\n=== Após desconectar AS 200 e AS 300 ===")
for a, b in rede.listar_conexoes():
    print(f"  AS {a} <-> AS {b}")

afetados = rede.excluir_as(200)
print(f"\n=== Após excluir AS 200 (vizinhos afetados: {afetados}) ===")
for sistema in rede.listar_as():
    print(f"  {sistema}")
