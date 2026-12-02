from cadastro_as import GerenciadorAS

rede = GerenciadorAS()

# 1. Cadastro dos AS (mesmo cenário base do exemplo do enunciado)
rede.cadastrar_as(100, "Provedor A", "AS de origem")
rede.cadastrar_as(200, "Provedor B", "AS intermediário")
rede.cadastrar_as(300, "Provedor C", "AS de destino")

# 2. Conexões entre vizinhos
rede.conectar(100, 200)
rede.conectar(200, 300)

print("=== Sistemas Autônomos cadastrados ===")
for sistema in rede.listar_as():
    print(f"  {sistema}")

print("\n=== Conexões ativas ===")
for a, b in rede.listar_conexoes():
    print(f"  AS {a} <-> AS {b}")

# 3. Edição de um AS
rede.editar_as(100, nome="Provedor A (Editado)")
print("\n=== Após editar AS 100 ===")
print(f"  {rede.buscar_as(100)}")

# 4. Remoção de conexão
rede.desconectar(200, 300)
print("\n=== Após desconectar AS 200 e AS 300 ===")
for a, b in rede.listar_conexoes():
    print(f"  AS {a} <-> AS {b}")

# 5. Exclusão de um AS
afetados = rede.excluir_as(200)
print(f"\n=== Após excluir AS 200 (vizinhos afetados: {afetados}) ===")
for sistema in rede.listar_as():
    print(f"  {sistema}")
