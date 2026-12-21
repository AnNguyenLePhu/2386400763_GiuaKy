import { AlertCircle, Inbox, Loader2, RefreshCw } from "lucide-react"
import type { ReactNode } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { SESSION_TEXT, STATUS_TEXT } from "@/lib/exam-api"

export function PageHeader({ title, desc, actions }: { title: string; desc?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{title}</h1>
        {desc && <p className="text-muted-foreground mt-1">{desc}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

export function Loading({ text = "Đang tải dữ liệu…" }: { text?: string }) {
  return (
    <div className="flex items-center gap-2 py-12 justify-center text-muted-foreground" role="status">
      <Loader2 className="size-5 animate-spin" /> {text}
    </div>
  )
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-lg border border-destructive/40 bg-destructive/5 p-6 text-center" role="alert">
      <AlertCircle className="size-6 text-destructive" />
      <p className="font-medium">Không tải được dữ liệu</p>
      <p className="text-sm text-muted-foreground">{message}</p>
      {onRetry && (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw /> Thử lại
        </Button>
      )}
    </div>
  )
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed p-10 text-center">
      <Inbox className="size-8 text-muted-foreground" />
      <p className="font-medium">{title}</p>
      {children && <div className="text-sm text-muted-foreground">{children}</div>}
    </div>
  )
}

/** Trang thai luon co CHU + bieu tuong, khong chi dua vao mau */
export function StatusBadge({ status }: { status: string }) {
  const icon = status === "published" ? "●" : status === "draft" ? "✎" : "▣"
  const variant = status === "published" ? "default" : status === "draft" ? "secondary" : "outline"
  return (
    <Badge variant={variant as any}>
      <span aria-hidden>{icon}</span> {STATUS_TEXT[status] ?? status}
    </Badge>
  )
}

export function SessionBadge({ state }: { state: string }) {
  const icon = state === "open" ? "▶" : state === "upcoming" ? "◷" : "■"
  return (
    <Badge variant={state === "open" ? "default" : "outline"}>
      <span aria-hidden>{icon}</span> {SESSION_TEXT[state] ?? state}
    </Badge>
  )
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="rounded-lg border bg-card p-4">
      <p className="text-sm text-muted-foreground">{label}</p>
      <p className="text-2xl font-semibold mt-1">{value}</p>
      {hint && <p className="text-xs text-muted-foreground mt-1">{hint}</p>}
    </div>
  )
}

export const textareaCls =
  "w-full min-h-20 rounded-md border bg-transparent px-3 py-2 text-sm shadow-xs outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
