"""
Tratamento dos dados reais: reconstrução do tempo jogado e ajuste da curva g(t).

O YGP mostra a data e a hora de cada conquista, mas não o tempo jogado entre elas.
Reconstruímos o tempo de jogo assim:
  * a primeira conquista acontece depois de MIN_ATE_PRIMEIRA minutos de jogo;
  * entre duas conquistas, contamos o intervalo real, limitado a cap_sessao minutos
    (intervalos maiores são truncados por hipótese).
"""
from datetime import datetime

import numpy as np
from scipy.optimize import curve_fit

from . import modelo

MIN_ATE_PRIMEIRA = 15


class ErroDados(ValueError):
    pass


def ler_data(texto):
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(texto.strip(), fmt)
        except ValueError:
            pass
    raise ErroDados(f"Data inválida: '{texto}'. Use AAAA-MM-DD HH:MM")


def tempo_jogado(conquistas, cap_sessao=45):
    """conquistas: lista de dicts com 'desbloqueado_em' (datetime) e 'xp'. Devolve (t_horas, xp_acumulado)."""
    ordenadas = sorted(conquistas, key=lambda c: c["desbloqueado_em"])
    minutos, xp, total_min, total_xp = [], [], MIN_ATE_PRIMEIRA, 0
    anterior = None
    for c in ordenadas:
        if anterior is not None:
            intervalo = (c["desbloqueado_em"] - anterior).total_seconds() / 60
            total_min += min(intervalo, cap_sessao)
        total_xp += c["xp"]
        minutos.append(total_min)
        xp.append(total_xp)
        anterior = c["desbloqueado_em"]
    return np.array(minutos) / 60, np.array(xp, dtype=float)


def ajustar_r(t, y, G):
    """Ajusta r em g(t) = G(1 - e^(-rt)) por mínimos quadrados. G é o XP total do jogo (conhecido)."""
    if len(t) < 3:
        raise ErroDados("São precisas pelo menos 3 conquistas para ajustar a curva")
    f = lambda x, rr: G * (1 - np.exp(-rr * x))
    (r_fit,), cov = curve_fit(f, t, y, p0=[0.2], bounds=(1e-4, 50))
    pred = f(t, r_fit)
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum()) or 1.0
    erro_r = float(np.sqrt(cov[0][0])) if np.isfinite(cov[0][0]) else None
    return float(r_fit), 1 - ss_res / ss_tot, erro_r


def validacao_fora_da_amostra(t, y, G, fracao=0.6):
    """Ajusta r só com as primeiras conquistas e mede o erro ao prever as últimas."""
    n = int(len(t) * fracao)
    if n < 3 or len(t) - n < 2:
        return None
    r_parcial, _, _ = ajustar_r(t[:n], y[:n], G)
    pred = G * (1 - np.exp(-r_parcial * t[n:]))
    validos = y[n:] > 0
    if not np.any(validos):
        return None
    erro = float(np.mean(np.abs(pred[validos] - y[n:][validos]) / y[n:][validos]))
    return {"r_parcial": r_parcial, "pontos_treino": n, "pontos_teste": len(t) - n, "erro_medio_pct": 100 * erro}


def comparar_com_ritmo_constante(t, y, G, r_fit):
    """Teste da hipótese de retorno decrescente (H3).

    Compara a curva côncava g(t) = G(1 - e^(-rt)) com um ritmo constante y = k t.
    Os dois modelos têm um único parâmetro livre (r ou k), então a comparação
    pela soma dos quadrados dos resíduos (SSE) é justa. Se a reta explica os dados
    melhor, o histórico não sustenta o retorno decrescente.
    """
    sse_concava = float(((y - G * (1 - np.exp(-r_fit * t))) ** 2).sum())
    k = float(t @ y / (t @ t))
    sse_linear = float(((y - k * t) ** 2).sum())
    reducao = 1 - sse_concava / sse_linear if sse_linear > 0 else 0.0
    return {"sse_concava": sse_concava, "sse_linear": sse_linear, "ritmo_constante": k,
            "reducao_sse": reducao, "concava_melhor": bool(sse_concava < sse_linear)}


def ganho_real_ate(t, y, instante):
    """Quanto o jogador REALMENTE tinha ganho até um instante (função escada dos dados)."""
    antes = y[t <= instante]
    return float(antes[-1]) if len(antes) else 0.0


def analisar(conquistas, G, tau, horas_max=None, cap_sessao=45, metrica="conquistas"):
    """metrica = 'conquistas' (cada conquista vale 1) ou 'xp' (cada conquista vale o seu XP)."""
    if metrica not in ("conquistas", "xp"):
        raise ErroDados("metrica deve ser 'conquistas' ou 'xp'")
    if metrica == "conquistas":
        conquistas = [{**c, "xp": 1} for c in conquistas]
    t, y = tempo_jogado(conquistas, cap_sessao)
    if len(y) < 3 or y[-1] <= 0:
        raise ErroDados("São necessárias três conquistas e ganho positivo")
    if y[-1] > G:
        raise ErroDados("O total do jogo (G) é menor do que o que já foi obtido")
    r_fit, r2, erro_r = ajustar_r(t, y, G)
    otimo = modelo.otimizar(r_fit, tau, G, horas_max)

    # Referência empírica: em qual conquista real a taxa ganho/(t + tau) foi maior?
    taxas_reais = y / (t + tau)
    i_max = int(np.argmax(taxas_reais))
    t_real = float(t[-1])

    # Validação direta com os dados: se tivesse saído em t*, qual seria a taxa REAL?
    t_rec = otimo["t_recomendado"]
    taxa_dados_no_otimo = ganho_real_ate(t, y, t_rec) / (t_rec + tau) if t_rec <= t_real else None
    taxa_dados_saida = float(y[-1] / (t_real + tau))
    # Hipótese de retorno decrescente (H3): a curva côncava explica os dados melhor que um ritmo constante?
    comparacao = comparar_com_ritmo_constante(t, y, G, r_fit)
    # Indícios descritivos complementares: queda da taxa média após o pico e taxas em três janelas iguais
    queda_taxa_media = bool(taxas_reais[-1] < taxas_reais.max() * 0.98)
    limites = np.linspace(0, t_real, 4)
    taxas_janelas = np.diff([ganho_real_ate(t, y, x) for x in limites]) / np.diff(limites)
    indicio = bool(np.all(np.diff(taxas_janelas) <= 1e-9) and taxas_janelas[0] > taxas_janelas[-1] + 1e-9)
    sens_cap = []
    for cap in sorted({15, 45, 90, cap_sessao}):
        tc, yc = tempo_jogado(conquistas, cap)
        rc, _, _ = ajustar_r(tc, yc, G)
        oc = modelo.otimizar(rc, tau, G, horas_max)
        sens_cap.append({"cap_sessao": cap, "tempo_estimado": float(tc[-1]), "t_otimo": oc["t_recomendado"]})

    sens = []
    for fator in (0.5, 1, 2, 4):
        o = modelo.otimizar(r_fit, tau * fator, G, horas_max)
        sens.append({"tau": tau * fator, "t_otimo": o["t_recomendado"], "taxa": o["taxa_otima"]})

    t_fim = float(np.ceil(max(t_real, otimo["t_critico"]) * 1.3))  # fim do eixo em hora cheia
    return {
        "metrica": metrica,
        "G": G,
        "taxa_dados_no_otimo": taxa_dados_no_otimo,
        "retorno_decrescente": comparacao["concava_melhor"],  # H3 sustentada pelos dados?
        "comparacao_linear": comparacao,
        "queda_taxa_media": queda_taxa_media,
        "indicio_marginal_decrescente": indicio,
        "taxas_janelas": taxas_janelas.tolist(),
        "sensibilidade_cap": sens_cap,
        "tempo_estimado": t_real,
        "r": r_fit,
        "erro_padrao_r": erro_r,
        "r2": r2,
        "otimo": otimo,
        "pontos": [{"t": float(a), "xp": float(b)} for a, b in zip(t, y)],
        "curva": modelo.curva(r_fit, tau, G, t_fim),
        "tempo_real": t_real,
        "taxa_real_modelo": modelo.taxa(t_real, r_fit, tau, G),
        "taxa_real_dados": taxa_dados_saida,
        "referencia_empirica": {"t": float(t[i_max]), "taxa": float(taxas_reais[i_max])},
        "fora_da_amostra": validacao_fora_da_amostra(t, y, G),
        "sensibilidade": sens,
    }
