# Conquista Ótima

**Quanto tempo ficar num jogo caçando conquistas antes de trocar de jogo?**

Sistema full stack que aplica o **Teorema do Valor Marginal** (Charnov, 1976) a dados reais de conquistas de videogame. A partir do histórico de conquistas de um jogador, o sistema ajusta uma curva de ganho, encontra com **derivadas (SymPy)** o tempo ótimo de permanência em cada jogo e explica a decisão passo a passo.

Projeto do 2º bimestre de **Resolução Diferencial de Problemas** (prof. Pedro Girotto), Ciência da Computação, CESUPA.
Equipe: **Ryan Iketani Cavalcanti** e **Victor de Pinho Sampaio**.

---

## Sumário
1. [Problema e modelo](#1-problema-e-modelo)
2. [Requisitos](#2-requisitos)
3. [Instalação e execução](#3-instalação-e-execução)
4. [Exemplos de uso](#4-exemplos-de-uso)
5. [Reproduzir os experimentos com SymPy](#5-reproduzir-os-experimentos-com-sympy)
6. [Importar e exportar dados](#6-importar-e-exportar-dados)
7. [Estrutura do banco e dos arquivos](#7-estrutura-do-banco-e-dos-arquivos)
8. [API](#8-api)
9. [Testes, logs e tratamento de erros](#9-testes-logs-e-tratamento-de-erros)
10. [Limitações](#10-limitações)
11. [Licença](#11-licença)

---

## 1. Problema e modelo

Um caçador de conquistas quer maximizar quantas conquistas ganha por hora. No começo de um jogo as conquistas saem rápido; depois ficam cada vez mais difíceis (retorno decrescente). Trocar de jogo também custa tempo (baixar, abrir, aprender). A pergunta é: **em que momento vale mais a pena trocar?**

| Símbolo | Significado |
|---|---|
| `t` | horas jogadas no jogo atual (**variável de decisão**) |
| `G` | total de conquistas (ou de XP) disponível no jogo |
| `r` | velocidade com que as conquistas saem (estimada dos dados, por hora) |
| `τ` | custo de troca de jogo, em horas |

**Ganho acumulado:** `g(t) = G·(1 − e^(−rt))`

**Função objetivo (taxa média):** `T(t) = g(t) / (t + τ)`, com domínio `t ∈ (0, H]` (H = horas disponíveis, opcional).

**1ª derivada:** `T'(t) = 0` ⟺ `r(t + τ) = e^(rt) − 1` ⟺ `g'(t) = g(t)/(t + τ)` (ganho marginal = taxa média).

**Solução fechada:** `t* = [−W₋₁(−e^(−(1+rτ))) − 1 − rτ] / r`, onde `W₋₁` é o ramo −1 da função W de Lambert.
Observação: `sympy.solve` devolve o ramo principal `W₀`, que dá `t < 0`; o ramo válido é `W₋₁`.

**2ª derivada:** no ponto crítico `T''(t*) = g''(t*)/(t* + τ) < 0`, porque `g'' = −G r² e^(−rt) < 0`. Logo `t*` é máximo (e global em `t > 0`).

**Fronteira:** se `t* > H`, o máximo no domínio é `t = H`.

**Sensibilidade:** `dt*/dτ = 1 / (e^(r t*) − 1) > 0`: quanto mais caro trocar, mais tempo vale ficar.

## 2. Requisitos

* Python 3.10+ (testado no 3.12)
* Node.js 18+ e npm (testado no Node 22)
* Bibliotecas Python em `requirements.txt` (FastAPI, SymPy, SciPy, NumPy, pandas, matplotlib, pytest)
* Front end: React 19 + Vite, Recharts (gráficos) e KaTeX (fórmulas)

## 3. Instalação e execução

```bash
git clone <url-do-repositorio> conquista-otima
cd conquista-otima

# back end
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# front end
cd frontend
npm install
npm run build                      # gera frontend/dist, servido pelo próprio back end
cd ..

# rodar
uvicorn app.main:app --app-dir backend --port 8000
```

Abra **http://localhost:8000**. Na primeira execução o banco `backend/conquistas.db` é criado e populado com os dados reais de `data/`.

**Modo desenvolvimento** (recarrega o front a cada alteração): em um terminal rode o `uvicorn` acima e, em outro, `cd frontend && npm run dev`, depois abra http://localhost:5173 (o Vite repassa `/api` para a porta 8000).

## 4. Exemplos de uso

1. **Análise de um jogo real:** escolha um jogo na lista da esquerda (ex.: *ReStory*). O sistema mostra a recomendação ("troque de jogo depois de 2h 34min"), os gráficos de `g(t)` com a tangente e de `T(t)`, a validação com os dados reais, a sensibilidade a `τ` e a seção **Como a solução foi escolhida** com cada derivada.
2. **Mudar hipóteses:** arraste o controle de `τ`, informe horas disponíveis (para ver o ótimo na fronteira) ou troque a métrica entre *nº de conquistas* e *XP*.
3. **Simulador:** aba *Simulador*, informe `r`, `τ`, `G` e veja `t*` e `T''(t*)` sem precisar de dados.
4. **Cadastrar um jogo seu:** aba *Cadastrar*, uma conquista por linha no formato `AAAA-MM-DD HH:MM; XP`.
5. **Histórico:** toda análise fica salva no banco e aparece na aba *Histórico*.

Exemplo pela API:

```bash
curl -X POST localhost:8000/api/jogos/8/analisar \
     -H "Content-Type: application/json" \
     -d '{"tau": 0.5, "metrica": "conquistas"}'

curl -X POST localhost:8000/api/simular \
     -H "Content-Type: application/json" \
     -d '{"r": 0.3, "tau": 0.5, "G": 30, "horas_max": 1}'
```

## 5. Reproduzir os experimentos com SymPy

```bash
python experimentos/reproduzir.py
```

O script:
1. imprime a derivação simbólica feita pelo SymPy (`g`, `T`, `T'`, condição de 1ª ordem, o que `sp.solve` devolve e a solução no ramo `W₋₁`, `dt*/dτ`);
2. analisa os 10 jogos reais nas duas métricas e salva `experimentos/resultados.csv`;
3. gera as figuras do relatório em `docs/figuras/`.

A matemática fica isolada em `backend/app/modelo.py` (todas as derivadas são `sp.diff`, nada é escrito à mão) e o ajuste aos dados em `backend/app/dados.py`. O notebook `notebooks/modelo_sympy.ipynb` mostra a mesma derivação passo a passo.

## 6. Importar e exportar dados

* **Exportar:** botão *Exportar CSV* (ou `GET /api/exportar`). Gera um CSV com todas as conquistas do banco.
* **Importar:** botão *Importar CSV* (ou `POST /api/importar` com o arquivo no campo `arquivo`). Jogos com nome já existente são ignorados.
* **Formato do CSV** (o mesmo nos dois sentidos):

```csv
jogo,xp_total,conquistas_total,desbloqueado_em,xp
Shift at Midnight,3887,10,2026-11-18 20:52,117
Shift at Midnight,3887,10,2026-11-18 21:08,130
```

* **Dados de origem:** `data/jogos_ygp.csv` (um jogo por linha) e `data/conquistas_ygp.csv` (uma conquista por linha). Foram coletados em 29/11/2026 do perfil público do integrante Ryan no Your Gamer Profile (yourgamerprofile.com/Ranny), que agrega conquistas de Steam, Xbox e Google Play Games. A soma do XP de cada jogo confere com o total exibido pelo site.
* Para recomeçar do zero basta apagar `backend/conquistas.db`: ele é recriado e repopulado na próxima execução.

## 7. Estrutura do banco e dos arquivos

```
conquista-otima/
├── backend/
│   ├── app/
│   │   ├── modelo.py     # modelo matemático com SymPy (derivadas, Lambert W, sensibilidade)
│   │   ├── dados.py      # reconstrução do tempo jogado, ajuste de r, validação
│   │   ├── db.py         # SQLite
│   │   └── main.py       # API FastAPI, tratamento de erros, logs
│   └── tests/            # pytest (20 testes)
├── frontend/             # React + Vite
├── data/                 # dados reais coletados (CSV)
├── experimentos/         # script que reproduz os resultados do relatório
├── notebooks/            # derivação passo a passo no Jupyter
├── docs/figuras/         # figuras do relatório
└── logs/app.log          # log da aplicação (criado ao rodar)
```

Banco SQLite (`backend/conquistas.db`):

| Tabela | Colunas |
|---|---|
| `jogos` | `id`, `nome` (único), `xp_total` (> 0), `conquistas_total`, `tempo_reportado`, `criado_em` |
| `conquistas` | `id`, `jogo_id` → jogos, `desbloqueado_em`, `xp` (≥ 0) |
| `analises` | `id`, `jogo_id` → jogos, `tau`, `horas_max`, `r`, `r2`, `t_otimo`, `taxa_otima`, `resultado_json`, `criado_em` |

## 8. API

| Método | Rota | O que faz |
|---|---|---|
| GET | `/api/jogos` | lista jogos com conquistas e XP obtidos |
| GET | `/api/jogos/{id}` | detalhes e conquistas de um jogo |
| POST | `/api/jogos` | cadastra jogo (mínimo 3 conquistas) |
| DELETE | `/api/jogos/{id}` | apaga jogo |
| POST | `/api/jogos/{id}/analisar` | ajusta a curva, calcula `t*` e salva a análise. Corpo: `tau`, `horas_max`, `cap_sessao`, `metrica` |
| POST | `/api/simular` | calcula `t*` a partir de `r`, `tau`, `G`, `horas_max` |
| GET | `/api/modelo` | derivação simbólica em LaTeX gerada pelo SymPy |
| GET | `/api/analises` | histórico de análises |
| GET | `/api/exportar` | exporta CSV |
| POST | `/api/importar` | importa CSV |

Documentação interativa automática em **http://localhost:8000/docs**.

## 9. Testes, logs e tratamento de erros

```bash
cd backend && python -m pytest -q
```

Os testes conferem, entre outros: a solução com Lambert W contra um otimizador numérico (SciPy), a condição de 1ª ordem, o sinal da 2ª derivada, o ótimo na fronteira, a sensibilidade, a recuperação de um `r` conhecido, e as respostas de erro da API.

* **Erros de entrada** (parâmetro ≤ 0, data inválida, menos de 3 conquistas, CSV fora do formato) → HTTP 422 com mensagem em português, mostrada no front.
* **Conflito** (jogo com nome repetido) → HTTP 409. **Não encontrado** → 404. **Erro inesperado** → 500 e stack trace no log.
* **Logs** em `logs/app.log` (início do banco, cadastros, importações, cada análise com `r` e `t*`, avisos e erros).

## 10. Limitações

* O site não informa o tempo jogado entre conquistas; ele é reconstruído pelos horários (pausas maiores que 45 min contam como 45 min; ajustável na tela).
* Em **XP** a hipótese de retorno decrescente falha: o YGP dá mais XP às conquistas raras, que saem por último. O modelo funciona em **número de conquistas**.
* Em jogos de **história** (ex.: 1000xResist, Amnesia) as conquistas saem num ritmo quase constante; o sistema detecta isso e avisa.
* `τ` é uma hipótese do usuário, por isso existe a análise de sensibilidade.

Detalhes e trabalhos futuros no relatório.

## 11. Licença

MIT. Veja [LICENSE](LICENSE).

## Referências

* CHARNOV, E. L. Optimal foraging, the marginal value theorem. *Theoretical Population Biology*, v. 9, n. 2, p. 129-136, 1976.
* PIROLLI, P.; CARD, S. Information foraging. *Psychological Review*, v. 106, n. 4, p. 643-675, 1999.
* CORLESS, R. M. et al. On the Lambert W function. *Advances in Computational Mathematics*, v. 5, p. 329-359, 1996.
