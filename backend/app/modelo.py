"""
Modelo matemático: Teorema do Valor Marginal (Charnov, 1976) aplicado a conquistas.

g(t) = G * (1 - e^(-r t))      XP acumulado depois de t horas no jogo
T(t) = g(t) / (t + tau)        taxa média de XP por hora, contando o custo de troca tau

Tudo que é derivada é feito pelo SymPy.
"""
import sympy as sp

# Símbolos (todos positivos, isso ajuda o SymPy a simplificar)
t, tau, r, G = sp.symbols("t tau r G", positive=True)

g = G * (1 - sp.exp(-r * t))
T = g / (t + tau)

dg = sp.diff(g, t)            # ganho marginal
d2g = sp.diff(g, t, 2)        # concavidade do ganho
dT = sp.simplify(sp.diff(T, t))
d2T = sp.diff(T, t, 2)

# Condição de 1a ordem: numerador de T'(t) = 0  ->  r(t + tau) = e^(rt) - 1
condicao = sp.Eq(r * (t + tau), sp.exp(r * t) - 1)

# Solução fechada com a função W de Lambert.
# Atenção: sp.solve devolve o ramo principal W0, que dá t < 0.
# O ramo certo (t > 0) é o W_{-1}.
a = 1 + r * tau
t_otimo_expr = (-sp.LambertW(-sp.exp(-a), -1) - a) / r

# Sensibilidade por derivação implícita: dt*/dtau = 1 / (e^(r t*) - 1) > 0
dt_dtau_expr = 1 / (sp.exp(r * t) - 1)

_t_otimo_num = sp.lambdify((r, tau), t_otimo_expr, "mpmath")
_T_num = sp.lambdify((t, r, tau, G), T, "math")
_dT_num = sp.lambdify((t, r, tau, G), dT, "math")
_d2T_num = sp.lambdify((t, r, tau, G), d2T, "math")
_g_num = sp.lambdify((t, r, G), g, "math")


class ErroModelo(ValueError):
    pass


def validar(r_val, tau_val, G_val, horas_max=None):
    if r_val is None or r_val <= 0:
        raise ErroModelo("r precisa ser maior que zero")
    if tau_val is None or tau_val <= 0:
        raise ErroModelo("tau (custo de troca) precisa ser maior que zero")
    if G_val is None or G_val <= 0:
        raise ErroModelo("G (XP total do jogo) precisa ser maior que zero")
    if horas_max is not None and horas_max <= 0:
        raise ErroModelo("horas disponíveis precisa ser maior que zero")


def otimizar(r_val, tau_val, G_val, horas_max=None):
    """Calcula o ponto ótimo e devolve tudo que o front precisa para justificar."""
    validar(r_val, tau_val, G_val, horas_max)

    t_crit = float(_t_otimo_num(r_val, tau_val).real)
    d1 = _dT_num(t_crit, r_val, tau_val, G_val)
    d2 = _d2T_num(t_crit, r_val, tau_val, G_val)

    # Fronteira: T cresce em (0, t*) e decresce depois. Se t* passa do limite,
    # o máximo no domínio (0, horas_max] fica na própria fronteira.
    na_fronteira = horas_max is not None and t_crit > horas_max
    t_rec = horas_max if na_fronteira else t_crit

    return {
        "t_critico": t_crit,
        "t_recomendado": t_rec,
        "na_fronteira": na_fronteira,
        "taxa_otima": _T_num(t_rec, r_val, tau_val, G_val),
        "xp_no_otimo": _g_num(t_rec, r_val, G_val),
        "fracao_do_jogo": _g_num(t_rec, r_val, G_val) / G_val,
        "derivada_1": d1,
        "derivada_2": d2,
        "eh_maximo": d2 < 0,
        "sensibilidade_tau": float(dt_dtau_expr.subs({r: r_val, t: t_crit})),
        "ganho_marginal": float(dg.subs({G: G_val, r: r_val, t: t_rec})),
    }


def curva(r_val, tau_val, G_val, t_fim, pontos=120):
    """Pontos de g(t) e T(t) para desenhar no gráfico."""
    passo = t_fim / (pontos - 1)
    lista = []
    for i in range(pontos):
        x = max(i * passo, 1e-6)
        lista.append({"t": x, "g": _g_num(x, r_val, G_val), "T": _T_num(x, r_val, tau_val, G_val)})
    return lista


def taxa(t_val, r_val, tau_val, G_val):
    return _T_num(t_val, r_val, tau_val, G_val)


def derivacao_latex():
    """Passo a passo simbólico, gerado pelo próprio SymPy, para a seção 'Como a solução foi escolhida'."""
    return {
        "g": sp.latex(g),
        "T": sp.latex(T),
        "dg": sp.latex(dg),
        "d2g": sp.latex(d2g),
        "dT": sp.latex(dT),
        "condicao": sp.latex(condicao),
        "t_otimo": sp.latex(t_otimo_expr),
        "d2T_no_otimo": r"\frac{g''(t^*)}{t^*+\tau}",
        "dt_dtau": sp.latex(dt_dtau_expr.subs(t, sp.Symbol("t^*"))),
    }
