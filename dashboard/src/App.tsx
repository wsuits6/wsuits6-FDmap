import { useEffect, useMemo, useState } from 'react'
import type { Manifest, ScreenEntry, ViewportName } from './lib/types'
import ScreenMap from './components/ScreenMap'
import PreviewModal from './components/PreviewModal'

function getManifestUrl(): string {
  const params = new URLSearchParams(window.location.search)
  return params.get('project') || '/project/manifest.json'
}

function deriveAssetBase(manifestUrl: string): string {
  // manifestUrl like /project/manifest.json or http://.../manifest.json
  try {
    const u = new URL(manifestUrl, window.location.origin)
    const p = u.pathname
    const idx = p.lastIndexOf('/')
    const basePath = idx >= 0 ? p.slice(0, idx + 1) : '/'
    return u.origin + basePath
  } catch {
    const idx = manifestUrl.lastIndexOf('/')
    return idx >= 0 ? manifestUrl.slice(0, idx + 1) : '/'
  }
}

function resolveAsset(assetBase: string, screenshot: string | null): string | null {
  if (!screenshot) return null
  if (/^https?:\/\//.test(screenshot)) return screenshot
  return assetBase + screenshot.replace(/^\//, '')
}

export default function App() {
  const [manifest, setManifest] = useState<Manifest | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [viewport, setViewport] = useState<ViewportName>('desktop')
  const [selected, setSelected] = useState<ScreenEntry | null>(null)
  const manifestUrl = useMemo(getManifestUrl, [])
  const assetBase = useMemo(() => deriveAssetBase(manifestUrl), [manifestUrl])

  useEffect(() => {
    let alive = true
    setLoading(true)
    fetch(manifestUrl)
      .then(async (r) => {
        if (!r.ok) throw new Error(`Failed to load manifest (${r.status}) at ${manifestUrl}`)
        return r.json()
      })
      .then((data: Manifest) => {
        if (!alive) return
        setManifest(data)
        // pick default viewport based on available screens
        const hasDesktop = data.screens.some((s) => s.viewport === 'desktop')
        const hasMobile = data.screens.some((s) => s.viewport === 'mobile')
        setViewport(hasDesktop ? 'desktop' : hasMobile ? 'mobile' : 'desktop')
        setError(null)
      })
      .catch((e: unknown) => {
        if (!alive) return
        setError(e instanceof Error ? e.message : String(e))
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [manifestUrl])

  const screens = useMemo(() => {
    if (!manifest) return []
    return manifest.screens.filter((s) => s.viewport === viewport)
  }, [manifest, viewport])

  const stats = useMemo(() => {
    const ok = screens.filter((s) => s.status === 'ok').length
    const failed = screens.filter((s) => s.status === 'failed').length
    return { ok, failed, total: screens.length }
  }, [screens])

  const availableViewports = useMemo(() => {
    if (!manifest) return [] as ViewportName[]
    const set = new Set(manifest.screens.map((s) => s.viewport))
    return (['desktop', 'mobile'] as ViewportName[]).filter((v) => set.has(v))
  }, [manifest])

  return (
    <div className="app">
      <header className="header">
        <div className="brand">
          <div className="brand-mark" aria-hidden="true">
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none">
              <rect x="3" y="4" width="18" height="16" rx="3" stroke="currentColor" strokeWidth="1.6" />
              <path d="M3 8.5h18" stroke="currentColor" strokeWidth="1.2" />
              <rect x="6.2" y="10.5" width="3.8" height="2.6" rx="0.7" stroke="currentColor" strokeWidth="1.1" />
              <rect x="14" y="12.2" width="3.8" height="2.6" rx="0.7" stroke="currentColor" strokeWidth="1.1" />
              <rect x="8.2" y="15.2" width="3.8" height="2.6" rx="0.7" stroke="currentColor" strokeWidth="1.1" />
              <path d="M10 12l4 1.2M15.2 14.2l-2.2 1.4" stroke="currentColor" strokeWidth="1" />
            </svg>
          </div>
          <div>
            <div className="brand-name">FD Map <span className="brand-by">by WSUITS6</span></div>
            <div className="brand-sub">{manifest ? manifest.name : 'Visual frontend screen map'}</div>
          </div>
        </div>
        <div className="header-meta">
          {manifest && <span className="meta-pill" title={manifest.baseUrl}>{manifest.baseUrl}</span>}
          {manifest && <span className="meta-muted">Scanned {new Date(manifest.generatedAt).toLocaleString()}</span>}
        </div>
      </header>

      <div className="toolbar">
        <div className="toolbar-left">
          <span className="toolbar-label">Viewport</span>
          <div className="segmented">
            {(['desktop', 'mobile'] as ViewportName[]).map((v) => {
              const enabled = availableViewports.includes(v)
              return (
                <button
                  key={v}
                  className={`seg-btn ${viewport === v ? 'active' : ''}`}
                  onClick={() => setViewport(v)}
                  disabled={!enabled}
                  title={enabled ? `Show ${v} screens` : `No ${v} captures`}
                >
                  {v === 'desktop' ? 'Desktop' : 'Mobile'}
                </button>
              )
            })}
          </div>
        </div>
        <div className="toolbar-right">
          <span className="stat"><strong>{stats.total}</strong> screens</span>
          <span className="stat ok"><strong>{stats.ok}</strong> ok</span>
          {stats.failed > 0 && <span className="stat fail"><strong>{stats.failed}</strong> failed</span>}
        </div>
      </div>

      <main className="workspace">
        {loading && <div className="state-msg">Loading manifest…</div>}
        {error && (
          <div className="state-msg error">
            <div className="state-title">Could not load project</div>
            <div className="state-detail">{error}</div>
            <div className="state-hint">Run <code>fdmap scan</code> then <code>fdmap open</code>, or pass <code>?project=/project/manifest.json</code>.</div>
          </div>
        )}
        {!loading && !error && manifest && (
          <ScreenMap
            screens={screens}
            connections={manifest.connections}
            viewport={viewport}
            assetBase={assetBase}
            onSelect={setSelected}
          />
        )}
      </main>

      {selected && (
        <PreviewModal
          screen={selected}
          imageUrl={resolveAsset(assetBase, selected.screenshot)}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  )
}
