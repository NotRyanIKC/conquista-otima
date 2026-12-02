"""Persistência em SQLite (arquivo backend/conquistas.db)."""
import csv
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
CAMINHO = Path(os.environ.get("CONQUISTA_DB", RAIZ / "backend" / "conquistas.db"))

ESQUEMA = """
CREATE TABLE IF NOT EXISTS jogos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL UNIQUE,
    xp_total INTEGER NOT NULL CHECK (xp_total > 0),
    conquistas_total INTEGER,
    tempo_reportado TEXT,
    criado_em TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS conquistas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jogo_id INTEGER NOT NULL REFERENCES jogos(id) ON DELETE CASCADE,
    desbloqueado_em TEXT NOT NULL,
    xp INTEGER NOT NULL CHECK (xp >= 0)
);
CREATE TABLE IF NOT EXISTS analises (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jogo_id INTEGER REFERENCES jogos(id) ON DELETE CASCADE,
    tau REAL NOT NULL,
    horas_max REAL,
    r REAL NOT NULL,
    r2 REAL,
    t_otimo REAL NOT NULL,
    taxa_otima REAL NOT NULL,
    resultado_json TEXT NOT NULL,
    criado_em TEXT DEFAULT CURRENT_TIMESTAMP
);
"""


@contextmanager
def conexao():
    con = sqlite3.connect(CAMINHO)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    finally:
        con.close()


def iniciar(carregar_exemplo=True):
    CAMINHO.parent.mkdir(parents=True, exist_ok=True)
    with conexao() as con:
        con.executescript(ESQUEMA)
        vazio = con.execute("SELECT COUNT(*) FROM jogos").fetchone()[0] == 0
    if vazio and carregar_exemplo:
        importar_csv_pasta(RAIZ / "data")


def importar_csv_pasta(pasta):
    jogos_csv, conq_csv = Path(pasta) / "jogos_ygp.csv", Path(pasta) / "conquistas_ygp.csv"
    if not jogos_csv.exists() or not conq_csv.exists():
        return 0
    conq = {}
    with open(conq_csv, encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            conq.setdefault(linha["jogo"], []).append((linha["desbloqueado_em"], int(linha["xp"])))
    n = 0
    with open(jogos_csv, encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            salvar_jogo(linha["jogo"], int(linha["xp_total"]), int(linha["conquistas_total"]) if linha.get("conquistas_total") else None,
                        linha.get("tempo_reportado") or None, conq.get(linha["jogo"], []))
            n += 1
    return n


def salvar_jogo(nome, xp_total, conquistas_total, tempo_reportado, conquistas):
    with conexao() as con:
        cur = con.execute(
            "INSERT INTO jogos (nome, xp_total, conquistas_total, tempo_reportado) VALUES (?,?,?,?)",
            (nome, xp_total, conquistas_total, tempo_reportado),
        )
        jogo_id = cur.lastrowid
        con.executemany(
            "INSERT INTO conquistas (jogo_id, desbloqueado_em, xp) VALUES (?,?,?)",
            [(jogo_id, d, x) for d, x in conquistas],
        )
        return jogo_id


def listar_jogos():
    with conexao() as con:
        linhas = con.execute(
            """SELECT j.*, COUNT(c.id) AS conquistas_obtidas, COALESCE(SUM(c.xp),0) AS xp_obtido
               FROM jogos j LEFT JOIN conquistas c ON c.jogo_id = j.id
               GROUP BY j.id ORDER BY j.nome"""
        ).fetchall()
        return [dict(l) for l in linhas]


def buscar_jogo(jogo_id):
    with conexao() as con:
        jogo = con.execute("SELECT * FROM jogos WHERE id = ?", (jogo_id,)).fetchone()
        if not jogo:
            return None
        conq = con.execute(
            "SELECT desbloqueado_em, xp FROM conquistas WHERE jogo_id = ? ORDER BY desbloqueado_em", (jogo_id,)
        ).fetchall()
        return {**dict(jogo), "conquistas": [dict(c) for c in conq]}


def apagar_jogo(jogo_id):
    with conexao() as con:
        return con.execute("DELETE FROM jogos WHERE id = ?", (jogo_id,)).rowcount > 0


def salvar_analise(jogo_id, tau, horas_max, resultado):
    with conexao() as con:
        cur = con.execute(
            """INSERT INTO analises (jogo_id, tau, horas_max, r, r2, t_otimo, taxa_otima, resultado_json)
               VALUES (?,?,?,?,?,?,?,?)""",
            (jogo_id, tau, horas_max, resultado["r"], resultado.get("r2"),
             resultado["otimo"]["t_recomendado"], resultado["otimo"]["taxa_otima"], json.dumps(resultado)),
        )
        return cur.lastrowid


def listar_analises(limite=50):
    with conexao() as con:
        linhas = con.execute(
            """SELECT a.id, a.jogo_id, j.nome AS jogo, a.tau, a.horas_max, a.r, a.r2, a.t_otimo, a.taxa_otima, a.criado_em
               FROM analises a LEFT JOIN jogos j ON j.id = a.jogo_id ORDER BY a.id DESC LIMIT ?""",
            (limite,),
        ).fetchall()
        return [dict(l) for l in linhas]


def exportar_tudo():
    with conexao() as con:
        linhas = con.execute(
            """SELECT j.nome AS jogo, j.xp_total, j.conquistas_total, j.tempo_reportado, c.desbloqueado_em, c.xp
               FROM conquistas c JOIN jogos j ON j.id = c.jogo_id ORDER BY j.nome, c.desbloqueado_em"""
        ).fetchall()
        return [dict(l) for l in linhas]
