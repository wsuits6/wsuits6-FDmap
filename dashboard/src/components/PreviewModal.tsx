import { useEffect } from 'react'
import type { ScreenEntry } from '../lib/types'

interface Props {
  screen: ScreenEntry
  imageUrl: string | null
  onClose: () => void
}

export default function PreviewModal({ screen, imageUrl, onClose }: Props) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', onKey)
    return () => {
      document.body.style.overflow = prev
      window.removeEventListener('keydown', onKey)
    }
  }, [onClose])

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={`${screen.name} preview`} onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title-wrap">
            <div className="modal-title">{screen.name}</div>
            <div className="modal-sub">
              <span className="modal-path">{screen.path}</span>
              <span className="modal-dot">·</span>
              <span className="modal-viewport">{screen.viewport}</span>
              <span className="modal-dot">·</span>
              <span className={`modal-status ${screen.status}`}>{screen.status}</span>
            </div>
          </div>
          <div className="modal-actions">
            {imageUrl && (
              <a className="btn" href={imageUrl} target="_blank" rel="noreferrer">Open image</a>
            )}
            <button className="btn primary" onClick={onClose}>Close</button>
          </div>
        </div>

        <div className="modal-body">
          {imageUrl ? (
            <div className="preview-scroll">
              <img src={imageUrl} alt={`${screen.name} full screenshot`} className="preview-image" />
            </div>
          ) : (
            <div className="preview-empty">
              <div className="preview-empty-title">No screenshot available</div>
              <div className="preview-empty-detail">{screen.error || 'This capture did not produce an image.'}</div>
              <div className="preview-empty-detail muted">URL: {screen.url}</div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
