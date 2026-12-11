import { useEffect, useMemo, useRef, useState } from 'react'
import type { ConnectionEntry, ScreenEntry, ViewportName } from '../lib/types'
import ScreenNode from './ScreenNode'

interface Props {
  screens: ScreenEntry[]
  connections: ConnectionEntry[]
  viewport: ViewportName
  assetBase: string
  onSelect: (screen: ScreenEntry) => void
}

interface LayoutNode {
  screen: ScreenEntry
  x: number
  y: number
  w: number
  h: number
}

interface Edge {
  from: string
  to: string
  label?: string
  points: { x: number; y: number }[]
}

function layoutScreens(screens: ScreenEntry[], viewport: ViewportName): LayoutNode[] {
  const isMobile = viewport === 'mobile'
  const nodeW = isMobile ? 220 : 320
  const nodeH = isMobile ? 420 : 300
  const colGap = isMobile ? 90 : 120
  const rowGap = 90
  const cols = isMobile ? Math.max(2, Math.min(4, Math.ceil(Math.sqrt(screens.length || 1)))) : Math.max(2, Math.min(3, Math.ceil(Math.sqrt(screens.length || 1))))
  const padX = 60
  const padY = 50

  return screens.map((screen, i) => {
    const col = i % cols
    const row = Math.floor(i / cols)
    return {
      screen,
      x: padX + col * (nodeW + colGap),
      y: padY + row * (nodeH + rowGap),
      w: nodeW,
      h: nodeH,
    }
  })
}

function buildEdges(nodes: LayoutNode[], connections: ConnectionEntry[]): Edge[] {
  const byRoute = new Map<string, LayoutNode>()
  for (const n of nodes) byRoute.set(n.screen.routeId, n)

  const edges: Edge[] = []
  const seen = new Set<string>()
  for (const c of connections) {
    const from = byRoute.get(c.from)
    const to = byRoute.get(c.to)
    if (!from || !to || from.screen.routeId === to.screen.routeId) continue
    const key = `${c.from}->${c.to}`
    if (seen.has(key)) continue
    seen.add(key)

    const fromCx = from.x + from.w / 2
    const fromCy = from.y + from.h / 2
    const toCx = to.x + to.w / 2
    const toCy = to.y + to.h / 2
    const dx = toCx - fromCx
    const dy = toCy - fromCy

    let start: { x: number; y: number }
    let end: { x: number; y: number }

    if (Math.abs(dx) > Math.abs(dy)) {
      // horizontal connection
      if (dx >= 0) {
        start = { x: from.x + from.w, y: fromCy }
        end = { x: to.x, y: toCy }
      } else {
        start = { x: from.x, y: fromCy }
        end = { x: to.x + to.w, y: toCy }
      }
      const midX = (start.x + end.x) / 2
      edges.push({ from: c.from, to: c.to, label: c.label, points: [start, { x: midX, y: start.y }, { x: midX, y: end.y }, end] })
    } else {
      // vertical connection
      if (dy >= 0) {
        start = { x: fromCx, y: from.y + from.h }
        end = { x: toCx, y: to.y }
      } else {
        start = { x: fromCx, y: from.y }
        end = { x: toCx, y: to.y + to.h }
      }
      const midY = (start.y + end.y) / 2
      edges.push({ from: c.from, to: c.to, label: c.label, points: [start, { x: start.x, y: midY }, { x: end.x, y: midY }, end] })
    }
  }
  return edges
}

function pointsToPath(points: { x: number; y: number }[]): string {
  if (points.length === 0) return ''
  return points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ')
}

export default function ScreenMap({ screens, connections, viewport, assetBase, onSelect }: Props) {
  const nodes = useMemo(() => layoutScreens(screens, viewport), [screens, viewport])
  const edges = useMemo(() => buildEdges(nodes, connections), [nodes, connections])
  const containerRef = useRef<HTMLDivElement>(null)
  const [scale, setScale] = useState(1)

  const bounds = useMemo(() => {
    const maxX = Math.max(800, ...nodes.map((n) => n.x + n.w + 80))
    const maxY = Math.max(500, ...nodes.map((n) => n.y + n.h + 80))
    return { w: maxX, h: maxY }
  }, [nodes])

  useEffect(() => {
    // reset scale on viewport change
    setScale(1)
  }, [viewport, screens.length])

  const zoomIn = () => setScale((s) => Math.min(1.6, +(s + 0.1).toFixed(2)))
  const zoomOut = () => setScale((s) => Math.max(0.4, +(s - 0.1).toFixed(2)))
  const zoomReset = () => setScale(1)

  return (
    <div className="map-shell">
      <div className="map-toolbar">
        <div className="map-toolbar-left">
          <span className="map-hint">Click a screen to inspect the full capture.</span>
        </div>
        <div className="map-toolbar-right">
          <button className="btn" onClick={zoomOut} aria-label="Zoom out">-</button>
          <button className="btn btn-muted" onClick={zoomReset}>{Math.round(scale * 100)}%</button>
          <button className="btn" onClick={zoomIn} aria-label="Zoom in">+</button>
        </div>
      </div>

      <div className="map-viewport" ref={containerRef}>
        {screens.length === 0 ? (
          <div className="state-msg inline">No screens for this viewport.</div>
        ) : (
          <div
            className="map-canvas"
            style={{ width: bounds.w * scale, height: bounds.h * scale }}
          >
            <div
              className="map-canvas-inner"
              style={{
                width: bounds.w,
                height: bounds.h,
                transform: `scale(${scale})`,
                transformOrigin: 'top left',
              }}
            >
              <svg className="map-arrows" width={bounds.w} height={bounds.h}>
                <defs>
                  <marker id="arrowhead" markerWidth="10" markerHeight="8" refX="9" refY="4" orient="auto" markerUnits="strokeWidth">
                    <path d="M 0 0 L 10 4 L 0 8 z" fill="#64748B" />
                  </marker>
                </defs>
                {edges.map((e, i) => {
                  const d = pointsToPath(e.points)
                  const mid = e.points[Math.floor(e.points.length / 2)]
                  return (
                    <g key={`${e.from}-${e.to}-${i}`}>
                      <path d={d} fill="none" stroke="#94A3B8" strokeWidth="1.8" markerEnd="url(#arrowhead)" />
                      {e.label && mid && (
                        <text x={mid.x + 6} y={mid.y - 6} className="edge-label">{e.label}</text>
                      )}
                    </g>
                  )
                })}
              </svg>

              {nodes.map((n) => (
                <ScreenNode
                  key={n.screen.id}
                  screen={n.screen}
                  x={n.x}
                  y={n.y}
                  width={n.w}
                  assetBase={assetBase}
                  onSelect={onSelect}
                />
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
