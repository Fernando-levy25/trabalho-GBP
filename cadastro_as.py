"""
Uso pelos outros módulos:

    from cadastro_as import GerenciadorAS

    rede = GerenciadorAS()          # crie UMA instância e compartilhe com todos
    rede.cadastrar_as(100, "Provedor A")
    rede.cadastrar_as(200)
    rede.conectar(100, 200)
    rede.listar_vizinhos(100)       # -> [objeto do AS 200]

Os dados ficam somente em memória.
"""

# ASNs têm 32 bits. Os valores 0, 65535 e 4294967295 são reservados.
ASN_MINIMO = 1
ASN_MAXIMO = 4_294_967_294
ASNS_RESERVADOS = {65535}


class ErroAS(Exception):
    """Erro base do módulo. Capture-o para tratar qualquer falha daqui."""


class ASNInvalidoError(ErroAS):
    """O ASN não é um inteiro dentro da faixa permitida."""


class ASDuplicadoError(ErroAS):
    """Já existe um AS com o ASN informado."""


class ASNaoEncontradoError(ErroAS):
    """Não existe AS com o ASN informado."""


class ConexaoInvalidaError(ErroAS):
    """Auto-conexão, conexão duplicada ou conexão inexistente."""


def validar_asn(asn):
    """Levanta ASNInvalidoError se o valor não puder ser usado como ASN."""
    # bool é subclasse de int em Python, por isso é rejeitado à parte.
    if not isinstance(asn, int) or isinstance(asn, bool):
        raise ASNInvalidoError(f"ASN deve ser um número inteiro: {asn!r}")
    if not ASN_MINIMO <= asn <= ASN_MAXIMO or asn in ASNS_RESERVADOS:
        raise ASNInvalidoError(f"ASN fora da faixa permitida ou reservado: {asn}")


def _validar_texto(campo, valor):
    """Garante que nome/descrição sejam texto e remove espaços das pontas."""
    if not isinstance(valor, str):
        raise ErroAS(f"O campo '{campo}' deve ser um texto: {valor!r}")
    return valor.strip()


class SistemaAutonomo:
    """Representa um AS.

    O ASN e os vizinhos são somente leitura: alterações na vizinhança devem
    passar pelo GerenciadorAS, que mantém os dois lados da conexão coerentes.
    Outros módulos devem associar seus dados (prefixos, rotas etc.) ao ASN.
    """

    def __init__(self, asn, nome="", descricao=""):
        validar_asn(asn)
        self._asn = asn
        self.nome = _validar_texto("nome", nome)
        self.descricao = _validar_texto("descricao", descricao)
        self._vizinhos = set()  # guarda apenas os ASNs dos vizinhos

    @property
    def asn(self):
        return self._asn

    @property
    def vizinhos(self):
        """Cópia imutável dos ASNs vizinhos."""
        return frozenset(self._vizinhos)

    def para_dict(self):
        """Formato padronizado, útil para a interface ou para exportar."""
        return {
            "asn": self.asn,
            "nome": self.nome,
            "descricao": self.descricao,
            "vizinhos": sorted(self._vizinhos),
        }

    def __str__(self):
        rotulo = f"AS {self.asn}"
        if self.nome:
            rotulo += f" - {self.nome}"
        vizinhos = (
            ", ".join(f"AS {v}" for v in sorted(self._vizinhos))
            if self._vizinhos
            else "nenhum"
        )
        return f"{rotulo} | Vizinhos: {vizinhos}"

    def __repr__(self):
        return (f"SistemaAutonomo(asn={self.asn}, nome={self.nome!r}, "
                f"vizinhos={sorted(self._vizinhos)})")


class GerenciadorAS:
    """Mantém o cadastro dos AS e as conexões entre eles."""

    def __init__(self):
        self._sistemas = {}  # ASN -> SistemaAutonomo

    # ----- Cadastro -----

    def cadastrar_as(self, asn, nome="", descricao=""):
        """Cria um AS, rejeitando ASN inválido ou duplicado."""
        novo = SistemaAutonomo(asn, nome, descricao)  # valida os dados
        if asn in self._sistemas:
            raise ASDuplicadoError(f"O AS {asn} já está cadastrado.")
        self._sistemas[asn] = novo
        return novo

    def editar_as(self, asn, nome=None, descricao=None):
        """Atualiza nome e/ou descrição. None significa "não alterar".

        O ASN não pode ser editado, pois é o identificador do AS.
        """
        sistema = self.buscar_as(asn)
        # Valida tudo antes de alterar, para não deixar edição pela metade.
        if nome is not None:
            nome = _validar_texto("nome", nome)
        if descricao is not None:
            descricao = _validar_texto("descricao", descricao)

        if nome is not None:
            sistema.nome = nome
        if descricao is not None:
            sistema.descricao = descricao
        return sistema

    def excluir_as(self, asn):
        """Remove o AS e apaga as referências a ele nos vizinhos.

        Retorna a lista ordenada dos ASNs que perderam a conexão, para que
        outros módulos saibam quem foi afetado.
        """
        sistema = self.buscar_as(asn)
        afetados = sorted(sistema.vizinhos)
        for vizinho in afetados:
            self.desconectar(asn, vizinho)
        del self._sistemas[asn]
        return afetados

    # ----- Vizinhança -----

    def conectar(self, asn_a, asn_b):
        """Cria uma conexão bidirecional entre dois AS existentes."""
        a = self.buscar_as(asn_a)
        b = self.buscar_as(asn_b)
        if asn_a == asn_b:
            raise ConexaoInvalidaError(
                f"O AS {asn_a} não pode se conectar a si mesmo.")
        if asn_b in a.vizinhos:
            raise ConexaoInvalidaError(
                f"Os AS {asn_a} e {asn_b} já estão conectados.")
        a._vizinhos.add(b.asn)
        b._vizinhos.add(a.asn)

    def desconectar(self, asn_a, asn_b):
        """Remove a conexão entre dois AS, dos dois lados."""
        a = self.buscar_as(asn_a)
        b = self.buscar_as(asn_b)
        if asn_b not in a.vizinhos:
            raise ConexaoInvalidaError(
                f"Não há conexão entre os AS {asn_a} e {asn_b}.")
        a._vizinhos.remove(b.asn)
        b._vizinhos.remove(a.asn)

    # ----- Consultas para integração -----

    def buscar_as(self, asn):
        """Retorna o AS do ASN informado ou levanta ASNaoEncontradoError."""
        validar_asn(asn)
        if asn not in self._sistemas:
            raise ASNaoEncontradoError(f"O AS {asn} não está cadastrado.")
        return self._sistemas[asn]

    def existe_as(self, asn):
        """Indica se há um AS com esse ASN."""
        validar_asn(asn)
        return asn in self._sistemas

    def listar_as(self):
        """Lista todos os AS, em ordem crescente de ASN."""
        return [self._sistemas[asn] for asn in sorted(self._sistemas)]

    def listar_vizinhos(self, asn):
        """Lista os objetos dos AS vizinhos, em ordem crescente de ASN."""
        return [self._sistemas[v] for v in sorted(self.buscar_as(asn).vizinhos)]

    def estao_conectados(self, asn_a, asn_b):
        """Indica se dois AS existentes são vizinhos."""
        self.buscar_as(asn_b)
        return asn_b in self.buscar_as(asn_a).vizinhos

    def listar_conexoes(self):
        """Lista cada conexão uma única vez, como tupla (menor, maior)."""
        return sorted(
            (a.asn, v)
            for a in self._sistemas.values()
            for v in a.vizinhos
            if a.asn < v
        )
