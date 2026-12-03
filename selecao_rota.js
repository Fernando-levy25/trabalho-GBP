
// Tarefa 5 — Seleção da melhor rota BGP

// Critérios didáticos:
// 1. Maior LOCAL_PREF
// 2. Menor AS_PATH
// 3. Menor MED (quando vier do mesmo AS vizinho)
// 4. NEXT_HOP alcançável
// 5. Em empate, mantém a primeira rota

function asPathLength(route) {
return Array.isArray(route.asPath)
    ? route.asPath.length
    : Infinity;
}

function neighborAS(route) {
return Array.isArray(route.asPath) && route.asPath.length
    ? route.asPath[0]
    : null;
}

function compareRoutes(a, b) {
const prefA = Number.isFinite(a.localPref) ? a.localPref : 100;
const prefB = Number.isFinite(b.localPref) ? b.localPref : 100;

  // 1. Maior LOCAL_PREF
if (prefA !== prefB) {
    return prefA > prefB ? -1 : 1;
}

  // 2. Menor AS_PATH
const lengthA = asPathLength(a);
const lengthB = asPathLength(b);

if (lengthA !== lengthB) {
    return lengthA < lengthB ? -1 : 1;
}

  // 3. Menor MED, se o AS vizinho for o mesmo
const sameNeighbor = neighborAS(a) === neighborAS(b);

if (
    sameNeighbor &&
    Number.isFinite(a.med) &&
    Number.isFinite(b.med) &&
    a.med !== b.med
) {
    return a.med < b.med ? -1 : 1;
}

  // 4. NEXT_HOP alcançável
const reachableA = a.nextHopReachable !== false;
const reachableB = b.nextHopReachable !== false;

if (reachableA !== reachableB) {
    return reachableA ? -1 : 1;
}

    return 0;
}

function selectBestRoute(routes) {
if (!Array.isArray(routes) || routes.length === 0) {
    return {
        bestRoute: null,
        reason: "Nenhuma rota recebida."
    };
    }

  // Remove rotas cujo próximo salto não é alcançável
    const usable = routes.filter(
    route => route.nextHopReachable !== false
    );

if (usable.length === 0) {
    return {
        bestRoute: null,
        reason: "Todas as rotas possuem NEXT_HOP inalcançável."
    };
}

let best = usable[0];

for (let i = 1; i < usable.length; i++) {
    if (compareRoutes(usable[i], best) < 0) {
        best = usable[i];
    }
}

    return {
    bestRoute: best,
    reason: "Rota selecionada conforme a política de prioridade BGP."
    };
}

// Exemplo de teste
const rotas = [
    {
    id: "A",
    prefix: "192.168.1.0/24",
    localPref: 100,
    asPath: [100, 200],
    med: 50,
    nextHop: "10.0.0.1",
    nextHopReachable: true
    },
    {
    id: "B",
    prefix: "192.168.1.0/24",
    localPref: 200,
    asPath: [400, 500, 600],
    med: 100,
    nextHop: "10.0.0.2",
    nextHopReachable: true
    },
    {
    id: "C",
    prefix: "192.168.1.0/24",
    localPref: 100,
    asPath: [700],
    med: 20,
    nextHop: "10.0.0.3",
    nextHopReachable: true
    }
];

const resultado = selectBestRoute(rotas);

console.log("Melhor rota:", resultado.bestRoute);
console.log("Motivo:", resultado.reason);
