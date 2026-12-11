import { useState } from 'react'
import type { ScreenEntry } from '../lib/types'

interface Props {
  screen: ScreenEntry
  x: number
  y: number
  width: number
  assetBase: string
  onSelect: (screen: ScreenEntry) => void
}

function resolveAsset(assetBase: string, screenshot: string | null): string | null {
  if (!screenshot) return null
  if (/^https?:\/\//.test(screenshot)) return screenshot
  return assetBase + screenshot.replace(/^\//, '')
}

export default function ScreenNode({ screen, x, y, width, assetBase, onSelect }: Props) {
  const [imgFailed, setImgFailed] = useState(false)
  const img = resolveAsset(assetBase, screen.screenshot)
  const isMobile = screen.viewport === 'mobile'
  const thumbHeight = isMobile ? 320 : 190
  const showImage = screen.status === 'ok' && img && !imgFailed

  return (
    <button
      className={`screen-node ${screen.status}`}
      style={{ left: x, top: y, width }}
      onClick={() => onSelect(screen)}
      title={`Open ${screen.name}`}
      type="button"
    >
      <div className="node-thumb" style={{ height: thumbHeight }}>
        {showImage ? (
          <img src={img} alt={`${screen.name} screenshot`} loading="lazy" onError={() => setImgFailed(true)} />
        ) : (
          <div className="node-thumb-error">
            <div className="node-thumb-error-title">{screen.status === 'failed' ? 'Capture failed' : 'Preview unavailable'}</div>
            <div className="node-thumb-error-detail">{screen.error || (imgFailed ? 'Screenshot could not be loaded.' : 'No screenshot available')}</div>
          </div>
        )}
      </div>
      <div className="node-meta">
        <div className="node-name-row">
          <span className="node-name">{screen.name}</span>
          <span className={`node-viewport ${screen.viewport}`}>{screen.viewport}</span>
        </div>
        <div className="node-path" title={screen.path}>{screen.path}</div>
        {screen.status === 'failed' && <div className="node-fail">Capture failed</div>}
      </div>
    </button>
  )
}
