ASN_MINIMO = 1
ASN_MAXIMO = 4_294_967_294
ASNS_RESERVADOS = {65535}


class ErroAS(Exception):
    pass


class ASNInvalidoError(ErroAS):
    pass


class ASDuplicadoError(ErroAS):
    pass


class ASNaoEncontradoError(ErroAS):
    pass


class ConexaoInvalidaError(ErroAS):
    pass


def validar_asn(asn):
    if not isinstance(asn, int) or isinstance(asn, bool):
        raise ASNInvalidoError(f"ASN deve ser um número inteiro: {asn!r}")
    if not ASN_MINIMO <= asn <= ASN_MAXIMO or asn in ASNS_RESERVADOS:
        raise ASNInvalidoError(f"ASN fora da faixa permitida ou reservado: {asn}")


def _validar_texto(campo, valor):
    if not isinstance(valor, str):
        raise ErroAS(f"O campo '{campo}' deve ser um texto: {valor!r}")
    return valor.strip()


class SistemaAutonomo:

    def __init__(self, asn, nome="", descricao=""):
        validar_asn(asn)
        self._asn = asn
        self.nome = _validar_texto("nome", nome)
        self.descricao = _validar_texto("descricao", descricao)
        self._vizinhos = set()

    @property
    def asn(self):
        return self._asn

    @property
    def vizinhos(self):
        return frozenset(self._vizinhos)

    def para_dict(self):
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

    def __init__(self):
        self._sistemas = {}


    def cadastrar_as(self, asn, nome="", descricao=""):
        novo = SistemaAutonomo(asn, nome, descricao)
        if asn in self._sistemas:
            raise ASDuplicadoError(f"O AS {asn} já está cadastrado.")
        self._sistemas[asn] = novo
        return novo

    def editar_as(self, asn, nome=None, descricao=None):
        sistema = self.buscar_as(asn)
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
        sistema = self.buscar_as(asn)
        afetados = sorted(sistema.vizinhos)
        for vizinho in afetados:
            self.desconectar(asn, vizinho)
        del self._sistemas[asn]
        return afetados


    def conectar(self, asn_a, asn_b):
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
        a = self.buscar_as(asn_a)
        b = self.buscar_as(asn_b)
        if asn_b not in a.vizinhos:
            raise ConexaoInvalidaError(
                f"Não há conexão entre os AS {asn_a} e {asn_b}.")
        a._vizinhos.remove(b.asn)
        b._vizinhos.remove(a.asn)


    def buscar_as(self, asn):
        validar_asn(asn)
        if asn not in self._sistemas:
            raise ASNaoEncontradoError(f"O AS {asn} não está cadastrado.")
        return self._sistemas[asn]

    def existe_as(self, asn):
        validar_asn(asn)
        return asn in self._sistemas

    def listar_as(self):
        return [self._sistemas[asn] for asn in sorted(self._sistemas)]

    def listar_vizinhos(self, asn):
        return [self._sistemas[v] for v in sorted(self.buscar_as(asn).vizinhos)]

    def estao_conectados(self, asn_a, asn_b):
        self.buscar_as(asn_b)
        return asn_b in self.buscar_as(asn_a).vizinhos

    def listar_conexoes(self):
        return sorted(
            (a.asn, v)
            for a in self._sistemas.values()
            for v in a.vizinhos
            if a.asn < v
        )
