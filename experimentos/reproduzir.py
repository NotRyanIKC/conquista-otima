"""
Reproduz todos os experimentos do relatório.

Uso (na raiz do projeto):
    python experimentos/reproduzir.py

Gera:
    experimentos/resultados.csv      tabela de validação dos 10 jogos (métricas conquistas e XP)
    docs/figuras/*.png               figuras usadas no relatório
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import sympy as sp  # noqa: E402

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))
from app import dados, modelo  # noqa: E402

TAU = 0.5          # custo de troca padrão (h)
CAP = 45           # pausa máxima que conta como jogo contínuo (min)
FIG = RAIZ / "docs" / "figuras"
FIG.mkdir(parents=True, exist_ok=True)
plt.rcParams.update({"figure.dpi": 150, "font.size": 10, "axes.grid": True, "grid.alpha": 0.3})

# ---------------------------------------------------------------- 1. derivação simbólica
print("=== 1. Derivação com SymPy ===")
print("g(t)  =", modelo.g)
print("T(t)  =", modelo.T)
print("T'(t) =", modelo.dT)
print("Condição de 1a ordem:", modelo.condicao)
print("sp.solve devolve:", sp.solve(modelo.condicao, modelo.t), " <- ramo W0, dá t < 0")
print("Ramo correto W_{-1}: t* =", modelo.t_otimo_expr)
print("dt*/dtau =", modelo.dt_dtau_expr)

# ---------------------------------------------------------------- 2. dados reais
conq = pd.read_csv(RAIZ / "data" / "conquistas_ygp.csv")
jogos = pd.read_csv(RAIZ / "data" / "jogos_ygp.csv").set_index("jogo")
linhas, cache = [], {}
for nome, d in conq.groupby("jogo"):
    lista = [{"desbloqueado_em": dados.ler_data(x), "xp": int(v)} for x, v in zip(d.desbloqueado_em, d.xp)]
    for metrica in ("conquistas", "xp"):
        G = jogos.loc[nome, "conquistas_total"] if metrica == "conquistas" else jogos.loc[nome, "xp_total"]
        res = dados.analisar(lista, float(G), TAU, None, CAP, metrica)
        cache[(nome, metrica)] = res
        o, fa = res["otimo"], res["fora_da_amostra"]
        ganho = (res["taxa_dados_no_otimo"] / res["taxa_real_dados"] - 1) * 100 if res["taxa_dados_no_otimo"] is not None else None
        linhas.append({
            "jogo": nome, "metrica": metrica, "G": G, "r": round(res["r"], 4), "R2": round(res["r2"], 3),
            "erro_fora_amostra_pct": round(fa["erro_medio_pct"], 1) if fa else None,
            "t_otimo_h": round(o["t_critico"], 2), "d2T": round(o["derivada_2"], 4),
            "t_real_h": round(res["tempo_real"], 2),
            "taxa_otima_modelo": round(o["taxa_otima"], 3),
            "taxa_real_saida": round(res["taxa_real_dados"], 3),
            "taxa_real_em_t_otimo": round(res["taxa_dados_no_otimo"], 3) if res["taxa_dados_no_otimo"] is not None else None,
            "ganho_pct": round(ganho, 1) if ganho is not None else None,
            "retorno_decrescente": res["retorno_decrescente"],
            "reducao_sse_vs_ritmo_constante": round(res["comparacao_linear"]["reducao_sse"], 3),
            "queda_taxa_media": res["queda_taxa_media"],
            "indicio_marginal_decrescente": res["indicio_marginal_decrescente"],
            **{f"taxa_janela_{i+1}": round(v, 3) for i,v in enumerate(res["taxas_janelas"])},
            **{f"t_otimo_cap_{v['cap_sessao']}": round(v["t_otimo"], 3) for v in res["sensibilidade_cap"]},
        })
tab = pd.DataFrame(linhas)
tab.to_csv(RAIZ / "experimentos" / "resultados.csv", index=False)
print("\n=== 2. Validação (métrica: conquistas) ===")
print(tab[tab.metrica == "conquistas"].drop(columns="metrica").to_string(index=False))

c = tab[tab.metrica == "conquistas"]
dec = c[c.retorno_decrescente]
nao = c[~c.retorno_decrescente]
x = tab[tab.metrica == "xp"]
print(f"\nR² médio conquistas: {c.R2.mean():.2f} | XP: {x.R2.mean():.2f}")
print(f"Curva côncava melhor que ritmo constante (conquistas): {len(dec)}/{len(c)} | (XP): {int(x.retorno_decrescente.sum())}/{len(x)}")
print(f"Taxa média observada cai após o pico (critério fraco): {int(c.queda_taxa_media.sum())}/{len(c)}")
print("Variação (%) ao sair em t*, jogos COM retorno decrescente:", sorted(dec.ganho_pct.dropna().tolist()),
      "| mediana:", dec.ganho_pct.dropna().median())
print("Variação (%) ao sair em t*, jogos SEM retorno decrescente:", sorted(nao.ganho_pct.dropna().tolist()))

# ---------------------------------------------------------------- 3. figuras
def fig_tangente(nome, arquivo):
    res = cache[(nome, "conquistas")]
    cv = pd.DataFrame(res["curva"]); pts = pd.DataFrame(res["pontos"]); o = res["otimo"]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(cv.t, cv.g, label="modelo g(t)", lw=2)
    ax.scatter(pts.t, pts.xp, s=14, color="tab:green", label="dados reais", zorder=3)
    xs = np.array([-TAU, cv.t.max()])
    ax.plot(xs, o["taxa_otima"] * (xs + TAU), "--", color="tab:orange", label="tangente a partir de (−τ, 0)")
    ax.axvline(o["t_critico"], color="crimson", ls=":", label=f"t* = {o['t_critico']:.2f} h")
    ax.scatter([o["t_critico"]], [o["xp_no_otimo"]], color="crimson", zorder=4)
    ax.set_xlim(-TAU, cv.t.max()); ax.set_ylim(0, res["G"] * 1.05)
    ax.set_xlabel("horas estimadas t"); ax.set_ylabel("conquistas acumuladas")
    ax.set_title(f"{nome}: construção gráfica do Teorema do Valor Marginal")
    ax.legend(loc="lower right"); fig.tight_layout(); fig.savefig(FIG / arquivo); plt.close(fig)


def fig_taxa(nome, arquivo):
    res = cache[(nome, "conquistas")]
    cv = pd.DataFrame(res["curva"]); o = res["otimo"]; pts = pd.DataFrame(res["pontos"])
    fig, ax = plt.subplots(figsize=(7, 3.6))
    ax.plot(cv.t, cv["T"], lw=2, color="tab:purple", label="T(t) do modelo")
    ax.scatter(pts.t, pts.xp / (pts.t + TAU), s=12, color="tab:green", label="taxa estimada g/(t+τ)")
    ax.scatter([o["t_critico"]], [o["taxa_otima"]], color="crimson", zorder=4, label="máximo (T' = 0, T'' < 0)")
    ax.set_xlabel("horas estimadas t"); ax.set_ylabel("conquistas por hora"); ax.legend()
    ax.set_title(f"{nome}: taxa média e ponto ótimo"); fig.tight_layout(); fig.savefig(FIG / arquivo); plt.close(fig)


def fig_xp_vs_conquistas(nome, arquivo):
    fig, axs = plt.subplots(1, 2, figsize=(9, 3.5))
    for ax, m, rot in zip(axs, ("conquistas", "xp"), ("nº de conquistas", "XP")):
        res = cache[(nome, m)]; cv = pd.DataFrame(res["curva"]); pts = pd.DataFrame(res["pontos"])
        ax.plot(cv.t, cv.g, lw=2, label="modelo"); ax.scatter(pts.t, pts.xp, s=12, color="tab:green", label="dados")
        ax.set_title(f"Ganho em {rot} (R² = {res['r2']:.2f})"); ax.set_xlabel("horas estimadas t"); ax.legend()
    fig.suptitle(f"{nome}: a hipótese de retorno decrescente depende da métrica"); fig.tight_layout()
    fig.savefig(FIG / arquivo); plt.close(fig)


def fig_sensibilidade(arquivo):
    taus = np.linspace(0.1, 3, 60)
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for nome in ("ReStory: Chill Electronics Repairs", "Shift at Midnight", "Shinobi: Art of Vengeance"):
        r = cache[(nome, "conquistas")]["r"]
        ax.plot(taus, [modelo.otimizar(r, tt, 1)["t_critico"] for tt in taus], label=f"{nome.split(':')[0]} (r = {r:.3f})")
    ax.set_xlabel("custo de troca τ (h)"); ax.set_ylabel("t* (h)"); ax.legend()
    ax.set_title("Sensibilidade: quanto maior o custo de troca, mais vale ficar"); fig.tight_layout()
    fig.savefig(FIG / arquivo); plt.close(fig)


def fig_validacao(arquivo):
    d = c.set_index("jogo")
    fig, ax = plt.subplots(figsize=(8, 3.8))
    x = np.arange(len(d)); w = 0.38
    ax.bar(x - w / 2, d.taxa_real_saida, w, label="taxa estimada ao sair até última conquista")
    ax.bar(x + w / 2, d.taxa_real_em_t_otimo, w, label="taxa estimada se saísse em t*")
    rotulos = [j.split(":")[0][:14] + ("" if d.loc[j, "retorno_decrescente"] else "*") for j in d.index]
    ax.set_xticks(x, rotulos, rotation=35, ha="right")
    ax.set_ylabel("conquistas por hora"); ax.legend()
    ax.set_title("Validação com dados reais (τ = 30 min; * = ritmo constante explica melhor)")
    fig.tight_layout(); fig.savefig(FIG / arquivo); plt.close(fig)


fig_tangente("ReStory: Chill Electronics Repairs", "fig1_tangente_restory.png")
fig_taxa("ReStory: Chill Electronics Repairs", "fig2_taxa_restory.png")
fig_xp_vs_conquistas("1000xResist", "fig3_xp_vs_conquistas.png")
fig_sensibilidade("fig4_sensibilidade.png")
fig_validacao("fig5_validacao.png")
print("\nFiguras salvas em", FIG)
