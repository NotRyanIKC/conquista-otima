"""API do Conquista Ótima (FastAPI)."""
import csv
import math
import io
import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import dados, db, modelo

RAIZ = Path(__file__).resolve().parents[2]
(RAIZ / "logs").mkdir(exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.FileHandler(RAIZ / "logs" / "app.log", encoding="utf-8"), logging.StreamHandler()],
)
log = logging.getLogger("conquista")

@asynccontextmanager
async def ciclo_de_vida(_app):
    db.iniciar()
    log.info("Banco pronto em %s", db.CAMINHO)
    yield


app = FastAPI(title="Conquista Ótima", version="1.0", lifespan=ciclo_de_vida)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


# ---------- tratamento de erros ----------
@app.exception_handler(modelo.ErroModelo)
@app.exception_handler(dados.ErroDados)
async def erro_de_entrada(request: Request, exc: Exception):
    log.warning("Entrada inválida em %s: %s", request.url.path, exc)
    return JSONResponse(status_code=422, content={"erro": str(exc)})


@app.exception_handler(sqlite3.IntegrityError)
async def erro_banco(request: Request, exc: Exception):
    log.warning("Conflito no banco em %s: %s", request.url.path, exc)
    return JSONResponse(status_code=409, content={"erro": "Já existe um jogo com esse nome ou os dados violam uma regra do banco"})


@app.exception_handler(Exception)
async def erro_geral(request: Request, exc: Exception):
    log.exception("Erro inesperado em %s", request.url.path)
    return JSONResponse(status_code=500, content={"erro": "Erro interno. Veja logs/app.log"})


# ---------- esquemas ----------
class Conquista(BaseModel):
    desbloqueado_em: str = Field(..., examples=["2026-11-20 21:00"])
    xp: int = Field(..., ge=0)


class NovoJogo(BaseModel):
    nome: str = Field(..., min_length=1, max_length=120)
    xp_total: int = Field(..., gt=0)
    conquistas_total: Optional[int] = Field(None, gt=0)
    tempo_reportado: Optional[str] = None
    conquistas: List[Conquista] = Field(..., min_length=3)


class PedidoAnalise(BaseModel):
    tau: float = Field(0.5, gt=0, le=24, description="custo de troca de jogo, em horas")
    horas_max: Optional[float] = Field(None, gt=0, description="limite de horas disponíveis")
    cap_sessao: int = Field(45, ge=5, le=240, description="intervalo máximo (min) que conta como jogo contínuo")
    metrica: str = Field("conquistas", pattern="^(conquistas|xp)$")


class PedidoSimulacao(BaseModel):
    r: float = Field(..., gt=0)
    tau: float = Field(..., gt=0)
    G: float = Field(..., gt=0)
    horas_max: Optional[float] = Field(None, gt=0)


def validar_jogo(nome, xp_total, conquistas_total, conquistas):
    if not nome or len(nome) > 120:
        raise dados.ErroDados("Nome deve ter entre 1 e 120 caracteres")
    if xp_total <= 0 or any(x < 0 for _, x in conquistas):
        raise dados.ErroDados("XP total deve ser positivo e XP individual não pode ser negativo")
    if len(conquistas) < 3:
        raise dados.ErroDados("São precisas pelo menos 3 conquistas")
    if sum(x for _, x in conquistas) > xp_total:
        raise dados.ErroDados("A soma do XP das conquistas passa do XP total do jogo")
    if conquistas_total is not None and conquistas_total < len(conquistas):
        raise dados.ErroDados("Total de conquistas menor que a quantidade registrada")


# ---------- rotas ----------
@app.get("/api/saude")
def saude():
    return {"ok": True}


@app.get("/api/modelo")
def derivacao():
    return modelo.derivacao_latex()


@app.get("/api/jogos")
def jogos():
    return db.listar_jogos()


@app.get("/api/jogos/{jogo_id}")
def jogo(jogo_id: int):
    j = db.buscar_jogo(jogo_id)
    if not j:
        raise HTTPException(404, "Jogo não encontrado")
    return j


@app.post("/api/jogos", status_code=201)
def criar_jogo(novo: NovoJogo):
    conq = [(dados.ler_data(c.desbloqueado_em).strftime("%Y-%m-%d %H:%M:%S"), c.xp) for c in novo.conquistas]
    validar_jogo(novo.nome.strip(), novo.xp_total, novo.conquistas_total, conq)
    jogo_id = db.salvar_jogo(novo.nome.strip(), novo.xp_total, novo.conquistas_total, novo.tempo_reportado, conq)
    log.info("Jogo criado: %s (%d conquistas)", novo.nome, len(conq))
    return {"id": jogo_id}


@app.delete("/api/jogos/{jogo_id}")
def apagar(jogo_id: int):
    if not db.apagar_jogo(jogo_id):
        raise HTTPException(404, "Jogo não encontrado")
    log.info("Jogo %d apagado", jogo_id)
    return {"ok": True}


@app.post("/api/jogos/{jogo_id}/analisar")
def analisar(jogo_id: int, pedido: PedidoAnalise):
    j = db.buscar_jogo(jogo_id)
    if not j:
        raise HTTPException(404, "Jogo não encontrado")
    conq = [{"desbloqueado_em": dados.ler_data(c["desbloqueado_em"]), "xp": c["xp"]} for c in j["conquistas"]]
    if pedido.metrica == "conquistas":
        G = j["conquistas_total"] or len(conq)
    else:
        G = j["xp_total"]
    resultado = dados.analisar(conq, G, pedido.tau, pedido.horas_max, pedido.cap_sessao, pedido.metrica)
    resultado["jogo"] = {k: j[k] for k in ("id", "nome", "xp_total", "conquistas_total", "tempo_reportado")}
    resultado["parametros"] = pedido.model_dump()
    resultado["analise_id"] = db.salvar_analise(jogo_id, pedido.tau, pedido.horas_max, resultado)
    log.info("Análise %s: r=%.4f t*=%.2fh", j["nome"], resultado["r"], resultado["otimo"]["t_recomendado"])
    return resultado


@app.post("/api/simular")
def simular(p: PedidoSimulacao):
    otimo = modelo.otimizar(p.r, p.tau, p.G, p.horas_max)
    return {"otimo": otimo, "curva": modelo.curva(p.r, p.tau, p.G, math.ceil(otimo["t_critico"] * 2.5))}


@app.get("/api/analises")
def analises():
    return db.listar_analises()


@app.get("/api/exportar")
def exportar():
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["jogo", "xp_total", "conquistas_total", "tempo_reportado", "desbloqueado_em", "xp"])
    w.writeheader()
    w.writerows(db.exportar_tudo())
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=conquistas_export.csv"})


@app.post("/api/importar", status_code=201)
async def importar(arquivo: UploadFile = File(...)):
    """CSV com colunas: jogo, xp_total, conquistas_total, tempo_reportado, desbloqueado_em, xp (o mesmo formato do exportar).
    conquistas_total e tempo_reportado são opcionais."""
    grupos = {}
    try:
        texto = (await arquivo.read()).decode("utf-8-sig")
        leitor = csv.DictReader(io.StringIO(texto), strict=True)
        obrigatorias = {"jogo", "xp_total", "desbloqueado_em", "xp"}
        if not obrigatorias.issubset(leitor.fieldnames or []):
            raise ValueError("colunas obrigatórias ausentes")
        for linha in leitor:
            if None in linha or any(linha[k] is None for k in obrigatorias):
                raise ValueError("linha incompleta ou com colunas extras")
            nome = linha["jogo"].strip()
            xp_total = int(linha["xp_total"])
            total = int(linha["conquistas_total"]) if linha.get("conquistas_total") else None
            g = grupos.setdefault(nome, {"xp_total": xp_total, "conquistas_total": total, "tempo": None, "c": []})
            g["tempo"] = g["tempo"] or (linha.get("tempo_reportado") or "").strip() or None
            if (g["xp_total"], g["conquistas_total"]) != (xp_total, total):
                raise ValueError(f"totais inconsistentes para {nome}")
            g["c"].append((dados.ler_data(linha["desbloqueado_em"]).strftime("%Y-%m-%d %H:%M:%S"), int(linha["xp"])))
    except (KeyError, ValueError, TypeError, csv.Error) as e:
        raise dados.ErroDados(f"CSV fora do formato esperado: {e}") from e
    if not grupos:
        raise dados.ErroDados("CSV vazio")
    for nome, g in grupos.items():
        validar_jogo(nome, g["xp_total"], g["conquistas_total"], g["c"])
    existentes = {j["nome"] for j in db.listar_jogos()}
    criados = []
    for nome, g in grupos.items():
        if nome in existentes:
            continue
        db.salvar_jogo(nome, g["xp_total"], g["conquistas_total"], g["tempo"], g["c"])
        criados.append(nome)
    log.info("Importados %d jogos", len(criados))
    return {"importados": criados, "ignorados_por_ja_existir": sorted(set(grupos) - set(criados))}


# ---------- front end compilado (opcional) ----------
DIST = RAIZ / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{caminho:path}")
    def spa(caminho: str):
        return FileResponse(DIST / "index.html")
