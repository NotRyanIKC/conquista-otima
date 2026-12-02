import { useEffect, useMemo, useRef, useState } from 'react'
import katex from 'katex'
import {
  CartesianGrid, ComposedChart, Line, ReferenceDot, ReferenceLine, ResponsiveContainer, Scatter, Tooltip, XAxis, YAxis, Legend,
} from 'recharts'
import { api } from './api'

const fmtH = (h) => {
  if (h == null || !isFinite(h)) return '?'
  const hh = Math.floor(h)
  const mm = Math.round((h - hh) * 60)
  return mm === 60 ? `${hh + 1}h 00min` : `${hh}h ${String(mm).padStart(2, '0')}min`
}
const n = (x, c = 2) => (x == null || !isFinite(x) ? '?' : Number(x).toLocaleString('pt-BR', { maximumFractionDigits: c, minimumFractionDigits: c }))
// número no formato pt-BR dentro do KaTeX (vírgula decimal sem espaço extra)
const nt = (x, c = 2) => n(x, c).replace(/,/g, '{,}')
const unidade = (m) => (m === 'xp' ? 'XP' : 'conquistas')

function Tex({ children, bloco = false }) {
  const ref = useRef(null)
  useEffect(() => {
    if (ref.current) katex.render(children, ref.current, { displayMode: bloco, throwOnError: false })
  }, [children, bloco])
  return <span ref={ref} />
}

// ---------------- gráficos ----------------
// Caixa do mouse: mostra só o instante t e os valores daquele ponto
function CaixaGanho({ active, payload, metrica }) {
  if (!active || !payload?.length) return null
  const p = payload[0].payload
  return (
    <div style={{ background: '#151a2e', border: '1px solid #39406a', borderRadius: 8, padding: '8px 12px', fontSize: 14 }}>
      <div>t = {fmtH(p.t)}</div>
      {p.xp != null && <div style={{ color: '#4ade80' }}>dado real: {n(p.xp, metrica === 'xp' ? 0 : 0)} {unidade(metrica)}</div>}
      {p.g != null && <div style={{ color: '#7c9cff' }}>modelo g(t): {n(p.g, 1)}</div>}
    </div>
  )
}

function GraficoGanho({ res, tau }) {
  const { curva, pontos, otimo } = res
  const tEst = otimo.t_recomendado
  const gEst = otimo.xp_no_otimo
  const tFim = curva[curva.length - 1].t
  const yMax = Math.max(res.G, ...pontos.map((p) => p.xp)) * 1.05
  // Reta que sai de (-tau, 0) e tangencia g(t) no ótimo: inclinação = taxa ótima
  const tangente = [
    { t: -tau, tang: 0 },
    { t: Math.min(tFim, yMax / otimo.taxa_otima - tau), tang: Math.min(otimo.taxa_otima * (tFim + tau), yMax) },
  ]
  // Tudo num array só, ordenado por t, para a caixa do mouse mostrar valores do mesmo instante
  const dados = [
    ...curva.map((c) => ({ t: c.t, g: c.g })),
    ...pontos.map((p) => ({ t: p.t, xp: p.xp })),
    ...tangente,
  ].sort((a, b) => a.t - b.t)
  return (
    <ResponsiveContainer width="100%" height={330}>
      <ComposedChart data={dados} margin={{ top: 10, right: 20, bottom: 25, left: 5 }}>
        <CartesianGrid stroke="#2a2f45" />
        <XAxis type="number" dataKey="t" domain={[-tau, tFim]} tickFormatter={(v) => `${n(v, 1)}h`} stroke="#9aa3c7"
          label={{ value: 'horas jogadas (t)', position: 'insideBottom', offset: -12, fill: '#9aa3c7' }} />
        <YAxis domain={[0, yMax]} stroke="#9aa3c7" tickFormatter={(v) => n(v, 0)} />
        <Tooltip content={<CaixaGanho metrica={res.metrica} />} />
        <Legend verticalAlign="top" height={30} />
        <Line dataKey="g" name="modelo g(t)" stroke="#7c9cff" strokeWidth={2.5} dot={false} connectNulls isAnimationActive={false} />
        <Line dataKey="tang" name={`${otimo.na_fronteira ? "secante" : "tangente"} a partir de (-τ, 0)`} stroke="#ffb547" strokeDasharray="6 4" dot={false} connectNulls isAnimationActive={false} />
        <Scatter dataKey="xp" name={`dados reais (${unidade(res.metrica)})`} fill="#4ade80" isAnimationActive={false} />
        <ReferenceLine x={tEst} stroke="#ff5d8f" strokeDasharray="4 4" label={{ value: `t* = ${fmtH(tEst)}`, fill: '#ff5d8f', position: 'insideTopLeft' }} />
        <ReferenceLine x={0} stroke="#555c80" />
        <ReferenceDot x={tEst} y={gEst} r={6} fill="#ff5d8f" stroke="#fff" />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

function GraficoTaxa({ curva, otimo, metrica }) {
  return (
    <ResponsiveContainer width="100%" height={250}>
      <ComposedChart data={curva} margin={{ top: 10, right: 20, bottom: 25, left: 5 }}>
        <CartesianGrid stroke="#2a2f45" />
        <XAxis type="number" dataKey="t" domain={[0, 'dataMax']} tickFormatter={(v) => `${n(v, 1)}h`} stroke="#9aa3c7"
          label={{ value: 'horas jogadas (t)', position: 'insideBottom', offset: -12, fill: '#9aa3c7' }} />
        <YAxis stroke="#9aa3c7" tickFormatter={(v) => n(v, metrica === 'xp' ? 0 : 1)} />
        <Tooltip formatter={(v) => n(v, 2)} labelFormatter={(v) => `t = ${fmtH(v)}`} contentStyle={{ background: '#151a2e', border: '1px solid #39406a' }} />
        <Line dataKey="T" name={`T(t): ${unidade(metrica)} por hora`} stroke="#c084fc" strokeWidth={2.5} dot={false} />
        <ReferenceDot x={otimo.t_recomendado} y={otimo.taxa_otima} r={6} fill="#ff5d8f" stroke="#fff" />
        <ReferenceLine x={otimo.t_recomendado} stroke="#ff5d8f" strokeDasharray="4 4" />
      </ComposedChart>
    </ResponsiveContainer>
  )
}

// ---------------- painéis ----------------
function Recomendacao({ res }) {
  const o = res.otimo
  const u = unidade(res.metrica)
  return (
    <div className="card destaque">
      <div className="rotulo">Recomendação para {res.jogo.nome}</div>
      <div className="grande">{o.na_fronteira ? 'Jogue todas as horas disponíveis: ' : 'Troque de jogo depois de '}<b>{fmtH(o.t_recomendado)}</b></div>
      <div className="linha-metricas">
        <div><span>{n(o.taxa_otima)}</span>{u} por hora no ótimo</div>
        <div><span>{n(o.fracao_do_jogo * 100, 0)}%</span>do total de {u} do jogo nesse ponto</div>
        <div><span>{n(o.xp_no_otimo, res.metrica === 'xp' ? 0 : 1)}</span>{u} esperadas até esse ponto</div>
      </div>
      {o.na_fronteira && <div className="aviso">O ótimo teórico ({fmtH(o.t_critico)}) passa das horas disponíveis, então a melhor escolha fica na fronteira do domínio: jogar todas as horas que você tem.</div>}
      {!res.retorno_decrescente && (
        <div className="aviso forte">
          Atenção: nos seus dados deste jogo, um ritmo constante de {u} explica o histórico melhor do que a curva de retorno decrescente.
          A hipótese do modelo não se confirmou (comum em jogos de história, em que as conquistas saem num ritmo fixo). Use a recomendação com cautela.
        </div>
      )}
    </div>
  )
}

function Validacao({ res, tau }) {
  const o = res.otimo
  const u = unidade(res.metrica)
  const fa = res.fora_da_amostra
  const ganho = res.taxa_dados_no_otimo != null && res.taxa_real_dados > 0 ? (res.taxa_dados_no_otimo / res.taxa_real_dados - 1) * 100 : null
  return (
    <div className="card">
      <h3>Validação com os dados reais</h3>
      <table>
        <tbody>
          <tr><td>Ajuste da curva (R²)</td><td>{n(res.r2)}</td></tr>
          <tr><td>Parâmetro r estimado</td><td>{n(res.r, 4)} por hora {res.erro_padrao_r != null && <small>(± {n(res.erro_padrao_r, 4)})</small>}</td></tr>
          <tr><td>Erro ao prever as últimas conquistas (ajuste só com as primeiras 60%)</td><td>{fa ? `${n(fa.erro_medio_pct, 1)}%` : 'poucos pontos'}</td></tr>
          <tr><td>Tempo estimado até a última conquista</td><td>{fmtH(res.tempo_estimado ?? res.tempo_real)}</td></tr>
          <tr><td>Tempo reportado pela plataforma</td><td>{res.jogo.tempo_reportado || 'não informado'}</td></tr>
          <tr><td>Retorno decrescente: curva côncava × ritmo constante</td>
            <td>{res.comparacao_linear?.concava_melhor
              ? <b className="bom">côncava explica melhor ({n(res.comparacao_linear.reducao_sse * 100, 0)}% menos erro)</b>
              : <b className="ruim">ritmo constante explica melhor</b>}</td></tr>
          <tr><td>Ganho por hora em três janelas iguais do tempo jogado</td><td>{res.taxas_janelas?.map(v => n(v)).join(' → ')}</td></tr>
          <tr><td>Taxa estimada até a última conquista</td><td>{n(res.taxa_real_dados)} {u}/h</td></tr>
          <tr><td>Taxa retrospectiva estimada em t* = {fmtH(o.t_recomendado)}</td>
            <td>{res.taxa_dados_no_otimo != null ? <>{n(res.taxa_dados_no_otimo)} {u}/h <b className={ganho >= 0 ? 'bom' : 'ruim'}>({ganho >= 0 ? '+' : ''}{n(ganho, 1)}%)</b></> : 't* depois do tempo jogado'}</td></tr>
          <tr><td>Referência empírica: melhor taxa observada nos dados</td><td>{n(res.referencia_empirica.taxa)} {u}/h em {fmtH(res.referencia_empirica.t)}</td></tr>
        </tbody>
      </table>
      <p className="nota">Taxas calculadas com custo de troca τ = {fmtH(tau)}. O tempo jogado é reconstruído pelos horários das conquistas (veja o README), por isso tempos e taxas são estimativas. A comparação com o ritmo constante usa o mesmo número de parâmetros nos dois modelos.</p>
    </div>
  )
}

function Sensibilidade({ res }) {
  return (
    <div className="card">
      <h3>Sensibilidade ao custo de troca τ</h3>
      <table>
        <thead><tr><th>τ</th><th>t* recomendado</th><th>taxa ótima</th></tr></thead>
        <tbody>
          {res.sensibilidade.map((s) => (
            <tr key={s.tau}><td>{fmtH(s.tau)}</td><td>{fmtH(s.t_otimo)}</td><td>{n(s.taxa)} {unidade(res.metrica)}/h</td></tr>
          ))}
        </tbody>
      </table>
      <p className="nota">
        Derivada implícita: <Tex>{`\\dfrac{dt^*}{d\\tau} = \\dfrac{1}{e^{r t^*}-1} = ${nt(res.otimo.sensibilidade_tau, 3)}`}</Tex>.
        Localmente, cada hora a mais de custo de troca faz valer a pena ficar cerca de {fmtH(res.otimo.sensibilidade_tau)} a mais no jogo.
      </p>
      <h3 style={{ marginTop: 16 }}>Sensibilidade à reconstrução do tempo</h3>
      <table><thead><tr><th>Pausa máx. (min)</th><th>Tempo estimado</th><th>t* recomendado</th></tr></thead><tbody>
        {res.sensibilidade_cap?.map(s => <tr key={s.cap_sessao}><td>{s.cap_sessao}</td><td>{fmtH(s.tempo_estimado)}</td><td>{fmtH(s.t_otimo)}</td></tr>)}
      </tbody></table>
    </div>
  )
}

function ComoEscolhida({ res, tau, latex }) {
  if (!latex) return null
  const o = res.otimo
  const r = res.r
  return (
    <div className="card como">
      <h3>Como a solução foi escolhida</h3>
      <ol>
        <li>
          <b>Modelo do ganho</b> (retorno decrescente): <Tex>{`g(t) = ${latex.g}`}</Tex>, com G = {n(res.G, 0)} {unidade(res.metrica)} e
          r = {n(r, 4)}/h ajustado aos dados reais por mínimos quadrados (R² = {n(res.r2)}).
        </li>
        <li>
          <b>Função objetivo</b> (Teorema do Valor Marginal, Charnov 1976): maximizar a taxa média contando o tempo de troca τ = {fmtH(tau)}:
          <Tex bloco>{`T(t) = ${latex.T}, \\quad t \\in (0, ${res.parametros?.horas_max ? n(res.parametros.horas_max, 1) : '\\infty'})`}</Tex>
        </li>
        <li>
          <b>Primeira derivada</b> (calculada pelo SymPy): <Tex bloco>{`T'(t) = ${latex.dT}`}</Tex>
          T'(t) = 0 quando o numerador zera: <Tex>{latex.condicao}</Tex>, ou seja, quando o ganho marginal g'(t) iguala a taxa média g(t)/(t + τ).
        </li>
        <li>
          <b>Solução fechada</b> com a função W de Lambert (ramo <Tex>{'W_{-1}'}</Tex>, o único que dá t &gt; 0):
          <Tex bloco>{`t^* = ${latex.t_otimo} = ${nt(o.t_critico, 4)}\\text{ h}`}</Tex>
          Conferência numérica: <Tex>{`T'(t^*) = ${Math.abs(o.derivada_1) < 1e-12 ? '0' : o.derivada_1.toExponential(1).replace(/e([+-]\d+)/, ' \\times 10^{$1}')} \\approx 0`}</Tex>
        </li>
        <li>
          <b>Segunda derivada</b>: no ponto crítico, <Tex>{`T''(t^*) = ${latex.d2T_no_otimo} = ${nt(o.derivada_2, 4)} < 0`}</Tex>,
          pois g é côncava (<Tex>{`g''(t) = ${latex.d2g} < 0`}</Tex>). Logo t* é <b>máximo</b>. Como T cresce antes de t* e decresce depois, é máximo global em t &gt; 0.
        </li>
        <li>
          <b>Fronteira</b>: {o.na_fronteira
            ? <>t* passa das horas disponíveis, então o máximo no domínio fica na fronteira: t = {fmtH(o.t_recomendado)}.</>
            : <>t* está dentro do domínio, então a recomendação é o próprio ponto crítico.</>}
        </li>
        <li>
          <b>Interpretação</b>: em {fmtH(o.t_recomendado)} o ganho marginal do jogo ({n(o.ganho_marginal)} {unidade(res.metrica)}/h) {o.na_fronteira ? 'ainda está acima da' : 'fica igual à'} sua taxa média ({n(o.taxa_otima)} {unidade(res.metrica)}/h).
          {!o.na_fronteira && <> A partir daí cada hora extra rende menos que a média que você consegue trocando de jogo (supondo que os próximos jogos rendam parecido). Por isso compensa trocar nesse momento.</>}
        </li>
      </ol>
    </div>
  )
}

function NovoJogo({ aoCriar, aoErro }) {
  const [nome, setNome] = useState('')
  const [xpTotal, setXpTotal] = useState('')
  const [total, setTotal] = useState('')
  const [tempo, setTempo] = useState('')
  const [linhas, setLinhas] = useState('2026-11-20 21:00; 50\n2026-11-20 21:20; 40\n2026-11-20 22:05; 80')
  const enviar = async (e) => {
    e.preventDefault()
    try {
      const conquistas = linhas.split('\n').map((l) => l.trim()).filter(Boolean).map((l, i) => {
        const [d, x] = l.split(';').map((s) => s.trim())
        if (!d || x === undefined || isNaN(Number(x))) throw new Error(`Linha ${i + 1} fora do formato "AAAA-MM-DD HH:MM; XP"`)
        return { desbloqueado_em: d, xp: Number(x) }
      })
      const r = await api.criarJogo({ nome, xp_total: Number(xpTotal), conquistas_total: total ? Number(total) : null, tempo_reportado: tempo.trim() || null, conquistas })
      aoCriar(r.id)
      setNome('')
      setTempo('')
    } catch (err) {
      aoErro(err.message)
    }
  }
  return (
    <form className="card form" onSubmit={enviar}>
      <h3>Cadastrar jogo</h3>
      <label>Nome<input value={nome} onChange={(e) => setNome(e.target.value)} required /></label>
      <div className="dupla">
        <label>XP total do jogo<input type="number" min="1" value={xpTotal} onChange={(e) => setXpTotal(e.target.value)} required /></label>
        <label>Nº total de conquistas<input type="number" min="1" value={total} onChange={(e) => setTotal(e.target.value)} /></label>
      </div>
      <label>Tempo jogado informado pela plataforma (opcional)<input placeholder="ex.: 5h 39m" value={tempo} onChange={(e) => setTempo(e.target.value)} /></label>
      <label>Conquistas obtidas (uma por linha: data e hora; XP)
        <textarea rows={6} value={linhas} onChange={(e) => setLinhas(e.target.value)} />
      </label>
      <button type="submit">Salvar jogo</button>
    </form>
  )
}

function Simulador({ aoErro }) {
  const [p, setP] = useState({ r: 0.3, tau: 0.5, G: 30, horas_max: '' })
  const [res, setRes] = useState(null)
  useEffect(() => {
    const id = setTimeout(async () => {
      try {
        setRes(await api.simular({ ...p, r: Number(p.r), tau: Number(p.tau), G: Number(p.G), horas_max: p.horas_max ? Number(p.horas_max) : null }))
      } catch (err) { aoErro(err.message); setRes(null) }
    }, 250)
    return () => clearTimeout(id)
  }, [p, aoErro])
  const campo = (k, rot, passo) => (
    <label>{rot}<input type="number" step={passo} value={p[k]} onChange={(e) => setP({ ...p, [k]: e.target.value })} /></label>
  )
  return (
    <div className="card">
      <h3>Simulador (sem dados): escolha os parâmetros</h3>
      <div className="quatro">{campo('r', 'r (por hora)', 0.01)}{campo('tau', 'τ (horas)', 0.1)}{campo('G', 'G (total)', 1)}{campo('horas_max', 'horas disponíveis (opcional)', 0.5)}</div>
      {res && (
        <>
          <div className="grande pequeno">t* = <b>{fmtH(res.otimo.t_recomendado)}</b>, taxa ótima {n(res.otimo.taxa_otima)} por hora, T''(t*) = {n(res.otimo.derivada_2, 4)} {res.otimo.na_fronteira && '(na fronteira)'}</div>
          <GraficoTaxa curva={res.curva} otimo={res.otimo} metrica="conquistas" />
        </>
      )}
    </div>
  )
}

// ---------------- app ----------------
export default function App() {
  const [jogos, setJogos] = useState([])
  const [sel, setSel] = useState(null)
  const [params, setParams] = useState({ tau: 0.5, horas_max: '', cap_sessao: 45, metrica: 'conquistas' })
  const [res, setRes] = useState(null)
  const [latex, setLatex] = useState(null)
  const [erro, setErro] = useState('')
  const [aba, setAba] = useState('analise')
  const [historico, setHistorico] = useState([])
  const [carregando, setCarregando] = useState(false)
  const arquivo = useRef(null)

  const recarregar = async (manter) => {
    try {
      const js = await api.jogos()
      setJogos(js)
      if (manter) setSel(manter)
      else if (!sel && js.length) setSel(js.find((j) => j.nome.startsWith('ReStory'))?.id ?? js[0].id)
    } catch (e) { setErro(e.message) }
  }

  useEffect(() => {
    let ativo = true
    api.jogos()
      .then((js) => {
        if (!ativo) return
        setJogos(js)
        if (js.length) setSel(js.find((j) => j.nome.startsWith('ReStory'))?.id ?? js[0].id)
      })
      .catch((e) => setErro(e.message))
    api.modelo().then(setLatex).catch((e) => setErro(e.message))
    return () => { ativo = false }
  }, [])

  useEffect(() => {
    if (!sel) return
    const id = setTimeout(async () => {
      setCarregando(true)
      try {
        const r = await api.analisar(sel, {
          tau: Number(params.tau), horas_max: params.horas_max ? Number(params.horas_max) : null,
          cap_sessao: Number(params.cap_sessao), metrica: params.metrica,
        })
        setRes(r)
        setErro('')
      } catch (e) { setErro(e.message); setRes(null) } finally { setCarregando(false) }
    }, 250)
    return () => clearTimeout(id)
  }, [sel, params])

  useEffect(() => { if (aba === 'historico') api.analises().then(setHistorico).catch((e) => setErro(e.message)) }, [aba])

  const jogoSel = useMemo(() => jogos.find((j) => j.id === sel), [jogos, sel])

  const importar = async (e) => {
    const f = e.target.files[0]
    if (!f) return
    try {
      const r = await api.importar(f)
      setErro('')
      alertaSuave(`Importados: ${r.importados.length}. Já existiam: ${r.ignorados_por_ja_existir.length}.`)
      recarregar()
    } catch (err) { setErro(err.message) }
    e.target.value = ''
  }
  const [aviso, setAviso] = useState('')
  const alertaSuave = (m) => { setAviso(m); setTimeout(() => setAviso(''), 4000) }

  const apagar = async (id) => {
    if (!window.confirm('Apagar este jogo e todas as suas conquistas e análises?')) return
    try { await api.apagarJogo(id); setSel(null); setRes(null); recarregar() } catch (e) { setErro(e.message) }
  }

  return (
    <div className="app">
      <header>
        <div>
          <h1>Conquista <span>Ótima</span></h1>
          <p>Quanto tempo ficar num jogo caçando conquistas antes de trocar. Teorema do Valor Marginal + SymPy.</p>
        </div>
        <nav>
          {[['analise', 'Análise'], ['simulador', 'Simulador'], ['cadastro', 'Cadastrar'], ['historico', 'Histórico']].map(([k, r]) => (
            <button key={k} className={aba === k ? 'ativo' : ''} onClick={() => setAba(k)}>{r}</button>
          ))}
        </nav>
      </header>

      {erro && <div className="erro" onClick={() => setErro('')}>⚠ {erro} <small>(clique para fechar)</small></div>}
      {aviso && <div className="ok">{aviso}</div>}

      <div className="corpo">
        <aside>
          <h3>Jogos ({jogos.length})</h3>
          <ul>
            {jogos.map((j) => (
              <li key={j.id} className={j.id === sel ? 'sel' : ''} onClick={() => { setSel(j.id); setAba('analise') }}>
                <span>{j.nome}</span>
                <small>{j.conquistas_obtidas}/{j.conquistas_total || '?'} conquistas · {Number(j.xp_obtido).toLocaleString('pt-BR')} XP</small>
              </li>
            ))}
          </ul>
          <div className="acoes">
            <a className="botao" href={api.urlExportar()}>Exportar CSV</a>
            <button onClick={() => arquivo.current.click()}>Importar CSV</button>
            <input ref={arquivo} type="file" accept=".csv" hidden onChange={importar} />
          </div>
          {jogoSel && <button className="perigo" onClick={() => apagar(jogoSel.id)}>Apagar jogo selecionado</button>}
        </aside>

        <main>
          {aba === 'analise' && (
            <>
              <div className="card controles">
                <div className="seg">
                  {['conquistas', 'xp'].map((m) => (
                    <button key={m} className={params.metrica === m ? 'ativo' : ''} onClick={() => setParams({ ...params, metrica: m })}>
                      Ganho em {m === 'xp' ? 'XP' : 'nº de conquistas'}
                    </button>
                  ))}
                </div>
                <label>Custo de troca τ: <b>{fmtH(Number(params.tau))}</b>
                  <input type="range" min="0.1" max="3" step="0.05" value={params.tau} onChange={(e) => setParams({ ...params, tau: e.target.value })} />
                </label>
                <label>Horas disponíveis (opcional)
                  <input type="number" min="0.5" step="0.5" placeholder="sem limite" value={params.horas_max} onChange={(e) => setParams({ ...params, horas_max: e.target.value })} />
                </label>
                <label>Pausa máx. na sessão (min)
                  <input type="number" min="5" max="240" value={params.cap_sessao} onChange={(e) => setParams({ ...params, cap_sessao: e.target.value })} />
                </label>
                {carregando && <span className="carregando">calculando…</span>}
              </div>
              {res && (
                <>
                  <Recomendacao res={res} />
                  <div className="card"><h3>Ganho acumulado g(t) e {res.otimo.na_fronteira ? "secante na fronteira" : "tangente do ótimo"}</h3><GraficoGanho res={res} tau={res.parametros.tau} />
                    <p className="nota">{res.otimo.na_fronteira ? "A secante liga (−τ, 0) ao ponto permitido H; o ganho marginal ainda supera a taxa média." : "No ótimo interior, a reta que sai de (−τ, 0) tangencia a curva."}</p></div>
                  <div className="card"><h3>Taxa média T(t): o ponto mais alto é o ótimo</h3><GraficoTaxa curva={res.curva} otimo={res.otimo} metrica={res.metrica} /></div>
                  <div className="grade2"><Validacao res={res} tau={res.parametros.tau} /><Sensibilidade res={res} /></div>
                  <ComoEscolhida res={res} tau={res.parametros.tau} latex={latex} />
                </>
              )}
            </>
          )}
          {aba === 'simulador' && <Simulador aoErro={setErro} />}
          {aba === 'cadastro' && <NovoJogo aoErro={setErro} aoCriar={(id) => { recarregar(id); setAba('analise'); alertaSuave('Jogo salvo!') }} />}
          {aba === 'historico' && (
            <div className="card">
              <h3>Últimas análises salvas no banco</h3>
              <table>
                <thead><tr><th>#</th><th>Jogo</th><th>τ</th><th>r</th><th>R²</th><th>t*</th><th>taxa ótima</th><th>quando</th></tr></thead>
                <tbody>{historico.map((a) => (
                  <tr key={a.id}><td>{a.id}</td><td>{a.jogo}</td><td>{fmtH(a.tau)}</td><td>{n(a.r, 4)}</td><td>{n(a.r2)}</td><td>{fmtH(a.t_otimo)}</td><td>{n(a.taxa_otima)}</td><td>{a.criado_em}</td></tr>
                ))}</tbody>
              </table>
            </div>
          )}
        </main>
      </div>
      <footer>Ryan Iketani Cavalcanti e Victor de Pinho Sampaio · CESUPA · Res. Diferencial de Problemas · 2026</footer>
    </div>
  )
}
