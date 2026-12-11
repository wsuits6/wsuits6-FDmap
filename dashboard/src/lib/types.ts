export type ViewportName = 'desktop' | 'mobile'

export interface ScreenEntry {
  id: string
  routeId: string
  name: string
  path: string
  url: string
  viewport: ViewportName
  status: 'ok' | 'failed'
  screenshot: string | null
  error?: string | null
  title?: string | null
}

export interface ConnectionEntry {
  from: string
  to: string
  label?: string
}

export interface Manifest {
  name: string
  baseUrl: string
  generatedAt: string
  viewports: Record<string, { width: number; height: number }>
  screens: ScreenEntry[]
  connections: ConnectionEntry[]
}
