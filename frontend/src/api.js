const BASE = import.meta.env.VITE_API || ''

async function pedir(caminho, opcoes = {}) {
  let resp
  try {
    resp = await fetch(BASE + caminho, opcoes)
  } catch {
    throw new Error('Não consegui falar com o servidor. O back end está rodando na porta 8000?')
  }
  const tipo = resp.headers.get('content-type') || ''
  const corpo = tipo.includes('json') ? await resp.json() : await resp.text()
  if (!resp.ok) {
    const msg = corpo?.erro || (Array.isArray(corpo?.detail) ? corpo.detail.map((d) => d.msg).join('; ') : corpo?.detail)
    throw new Error(msg || `Erro ${resp.status}`)
  }
  return corpo
}

const json = (metodo, dados) => ({ method: metodo, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(dados) })

export const api = {
  jogos: () => pedir('/api/jogos'),
  modelo: () => pedir('/api/modelo'),
  analises: () => pedir('/api/analises'),
  analisar: (id, params) => pedir(`/api/jogos/${id}/analisar`, json('POST', params)),
  simular: (params) => pedir('/api/simular', json('POST', params)),
  criarJogo: (jogo) => pedir('/api/jogos', json('POST', jogo)),
  apagarJogo: (id) => pedir(`/api/jogos/${id}`, { method: 'DELETE' }),
  importar: (arquivo) => {
    const f = new FormData()
    f.append('arquivo', arquivo)
    return pedir('/api/importar', { method: 'POST', body: f })
  },
  urlExportar: () => BASE + '/api/exportar',
}
