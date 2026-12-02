import math
import os
import tempfile
from datetime import datetime, timedelta

import pytest

os.environ["CONQUISTA_DB"] = os.path.join(tempfile.mkdtemp(), "teste.db")

from fastapi.testclient import TestClient  # noqa: E402
from scipy.optimize import minimize_scalar  # noqa: E402

from app import dados, modelo  # noqa: E402
from app.main import app  # noqa: E402


# ---------- modelo matemático ----------
@pytest.mark.parametrize("r,tau", [(0.5, 0.5), (0.1, 1.0), (2.0, 0.1), (0.05, 3.0)])
def test_lambert_igual_ao_otimizador_numerico(r, tau):
    o = modelo.otimizar(r, tau, 100)
    num = minimize_scalar(lambda x: -modelo.taxa(x, r, tau, 100), bounds=(1e-6, 500), method="bounded")
    assert o["t_critico"] == pytest.approx(num.x, rel=1e-4)


def test_condicao_de_primeira_ordem():
    r, tau = 0.3, 0.8
    t = modelo.otimizar(r, tau, 50)["t_critico"]
    assert r * (t + tau) == pytest.approx(math.exp(r * t) - 1, rel=1e-9)


def test_segunda_derivada_negativa_e_derivada_nula():
    o = modelo.otimizar(0.4, 0.5, 20)
    assert abs(o["derivada_1"]) < 1e-9
    assert o["derivada_2"] < 0 and o["eh_maximo"]


def test_otimo_nao_depende_de_G():
    assert modelo.otimizar(0.4, 0.5, 10)["t_critico"] == pytest.approx(modelo.otimizar(0.4, 0.5, 9999)["t_critico"])


def test_fronteira():
    o = modelo.otimizar(0.05, 2, 30, horas_max=1.0)
    assert o["na_fronteira"] and o["t_recomendado"] == 1.0


def test_sensibilidade_tau_positiva():
    o1 = modelo.otimizar(0.3, 0.5, 10)
    o2 = modelo.otimizar(0.3, 1.0, 10)
    assert o2["t_critico"] > o1["t_critico"] and o1["sensibilidade_tau"] > 0


@pytest.mark.parametrize("args", [(0, 1, 1), (1, 0, 1), (1, 1, -5), (-1, 1, 1)])
def test_parametros_invalidos(args):
    with pytest.raises(modelo.ErroModelo):
        modelo.otimizar(*args)


# ---------- dados ----------
def _conquistas(r=0.4, G=20, n=12):
    inicio = datetime(2026, 11, 1, 20, 0)
    lista, t_ant = [], 0
    for k in range(1, n + 1):
        t = -math.log(1 - k / (G + 0.5)) / r  # instante em que g(t) = k
        lista.append({"desbloqueado_em": inicio + timedelta(hours=t), "xp": 1})
        t_ant = t
    return lista


def test_ajuste_recupera_r_conhecido():
    res = dados.analisar(_conquistas(), 20, 0.5, cap_sessao=10_000)
    assert res["r"] == pytest.approx(0.4, rel=0.15)
    assert res["r2"] > 0.95


def test_poucas_conquistas():
    with pytest.raises(dados.ErroDados):
        dados.analisar(_conquistas()[:2], 20, 0.5)


def test_data_invalida():
    with pytest.raises(dados.ErroDados):
        dados.ler_data("ontem à noite")


# ---------- API ----------
@pytest.fixture(scope="module")
def cliente():
    with TestClient(app) as c:
        yield c


def test_api_lista_dados_reais(cliente):
    jogos = cliente.get("/api/jogos").json()
    assert len(jogos) >= 10


def test_api_analisa_e_persiste(cliente):
    jogo = cliente.get("/api/jogos").json()[0]
    r = cliente.post(f"/api/jogos/{jogo['id']}/analisar", json={"tau": 0.5})
    assert r.status_code == 200 and r.json()["otimo"]["eh_maximo"]
    assert any(a["jogo_id"] == jogo["id"] for a in cliente.get("/api/analises").json())


def test_api_erros(cliente):
    assert cliente.post("/api/jogos/99999/analisar", json={"tau": 0.5}).status_code == 404
    assert cliente.post("/api/simular", json={"r": -1, "tau": 1, "G": 1}).status_code == 422
    novo = {"nome": "X", "xp_total": 10, "conquistas": [{"desbloqueado_em": "2026-01-01 10:00", "xp": 1}]}
    assert cliente.post("/api/jogos", json=novo).status_code == 422  # menos de 3 conquistas


def test_api_criar_exportar_importar(cliente):
    novo = {"nome": "Jogo Teste", "xp_total": 100, "conquistas_total": 10,
            "conquistas": [{"desbloqueado_em": f"2026-11-01 20:{m:02d}", "xp": 5} for m in (0, 10, 25, 50)]}
    assert cliente.post("/api/jogos", json=novo).status_code == 201
    assert cliente.post("/api/jogos", json=novo).status_code == 409  # nome repetido
    csv_txt = cliente.get("/api/exportar").text
    assert "Jogo Teste" in csv_txt
    r = cliente.post("/api/importar", files={"arquivo": ("x.csv", csv_txt.encode(), "text/csv")})
    assert r.status_code == 201 and "Jogo Teste" in r.json()["ignorados_por_ja_existir"]

@pytest.mark.parametrize('payload', [b'\xff', b'jogo,xp\nX,1',
    b'jogo,xp_total,conquistas_total,desbloqueado_em,xp\nX,10,3,2026-01-01 10:00,-1',
    b'jogo,xp_total,conquistas_total,desbloqueado_em,xp\nX,10,3,2026-01-01 10:00,9\nX,10,3,2026-01-01 11:00,9\nX,10,3,2026-01-01 12:00,9',
    b'jogo,xp_total,conquistas_total,desbloqueado_em,xp\nX,10,3,2026-01-01 10:00,1\nX,20,3,2026-01-01 11:00,1'])
def test_csv_invalido(cliente, payload):
    antes = cliente.get('/api/jogos').json()
    r = cliente.post('/api/importar', files={'arquivo': ('x.csv', payload, 'text/csv')})
    assert r.status_code == 422
    assert cliente.get('/api/jogos').json() == antes


def test_janelas_e_sensibilidade():
    res = dados.analisar(_conquistas(), 20, 0.5)
    assert len(res['taxas_janelas']) == 3
    assert sum(res['taxas_janelas']) * res['tempo_estimado'] / 3 == pytest.approx(12)
    assert [s['cap_sessao'] for s in res['sensibilidade_cap']] == [15, 45, 90]
    assert res['sensibilidade_cap'][1]['t_otimo'] == pytest.approx(res['otimo']['t_recomendado'])


def test_concava_vence_ritmo_constante_quando_ha_retorno_decrescente():
    res = dados.analisar(_conquistas(n=18), 20, 0.5, cap_sessao=10_000)
    assert res['comparacao_linear']['concava_melhor'] and res['retorno_decrescente']
    assert res['comparacao_linear']['reducao_sse'] > 0.5


def test_ritmo_constante_vence_quando_conquistas_saem_em_ritmo_fixo():
    inicio = datetime(2026, 11, 1, 20, 0)
    ritmo_fixo = [{"desbloqueado_em": inicio + timedelta(minutes=20 * k), "xp": 1} for k in range(12)]
    res = dados.analisar(ritmo_fixo, 12, 0.5)
    assert not res['comparacao_linear']['concava_melhor'] and not res['retorno_decrescente']


def test_exportar_importar_preserva_tempo_reportado(cliente):
    novo = {"nome": "Jogo Tempo", "xp_total": 50, "conquistas_total": 5, "tempo_reportado": "1h 10m",
            "conquistas": [{"desbloqueado_em": f"2026-11-02 20:{m:02d}", "xp": 5} for m in (0, 15, 40)]}
    jogo_id = cliente.post('/api/jogos', json=novo).json()['id']
    csv_txt = cliente.get('/api/exportar').text
    assert cliente.delete(f'/api/jogos/{jogo_id}').status_code == 200
    linhas = [l for l in csv_txt.splitlines() if l.startswith('jogo,') or l.startswith('Jogo Tempo,')]
    r = cliente.post('/api/importar', files={'arquivo': ('x.csv', '\n'.join(linhas).encode(), 'text/csv')})
    assert r.status_code == 201 and r.json()['importados'] == ['Jogo Tempo']
    j = next(j for j in cliente.get('/api/jogos').json() if j['nome'] == 'Jogo Tempo')
    assert j['tempo_reportado'] == '1h 10m' and j['conquistas_total'] == 5
