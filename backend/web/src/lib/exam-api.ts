/**
 * Goi API de thi cho website giang vien.
 * Kieu du lieu lay tu client OpenAPI sinh tu dong (src/client); rieng thong ke va
 * huong dan the tra ve dict nen khai bao kieu tai day.
 */
import { AxiosError } from "axios"
import axios from "axios"

import type {
  AttemptAdminItem,
  DashboardOut,
  ExamDetail,
  ExamListItem,
  ExamsOut,
  ExamUpdate,
  GroupUpdate,
  ImportIssueOut,
  ImportResult,
  PartUpdate,
  QuestionAdmin,
  QuestionUpdate,
  SessionCreate,
  SessionOut,
  SessionUpdate,
} from "@/client"

export type {
  AttemptAdminItem,
  DashboardOut,
  ExamDetail,
  ExamListItem,
  ImportIssueOut,
  ImportResult,
  QuestionAdmin,
  SessionOut,
}

export const API_BASE: string = import.meta.env.VITE_API_URL ?? ""
export const http = axios.create({ baseURL: `${API_BASE}/api/v1` })

/** Duong dan anh /media/... trong bai doc tro ve may chu API */
export const mediaUrl = (u: string) => (u.startsWith("/media") ? `${API_BASE}${u}` : u)
export const mediaHtml = (html: string) => html.split('src="/media').join(`src="${API_BASE}/media`)
http.interceptors.request.use((cfg) => {
  const t = localStorage.getItem("access_token")
  if (t) cfg.headers.Authorization = `Bearer ${t}`
  return cfg
})

export interface TopWrong {
  rank: number
  question_id: string
  number: number
  part_number: number
  content: string | null
  correct_label: string
  wrong_students: number
  wrong_answers: number
  answered_students: number
  wrong_rate: number
}

export interface ExamStats {
  exam_id: string
  title: string
  version: number
  total_questions: number
  attempt_count: number
  student_count: number
  average_score: number | null
  max_score: number | null
  min_score: number | null
  score_distribution: { from_percent: number; to_percent: number; count: number }[]
  top_wrong_questions: TopWrong[]
  rules: string[]
}

export interface TagGuide {
  student_id: string
  tags: { tag: string; required: string; description: string }[]
  rules: string[]
}

export interface ImportErrorDetail {
  message: string
  errors: ImportIssueOut[]
  warnings: ImportIssueOut[]
  summary: Record<string, unknown>
}

const d = <T>(p: Promise<{ data: T }>) => p.then((r) => r.data)

export const examApi = {
  dashboard: () => d(http.get<DashboardOut>("/admin/dashboard")),
  tagGuide: () => d(http.get<TagGuide>("/admin/tag-guide")),
  list: () => d(http.get<ExamsOut>("/admin/exams")),
  get: (id: string) => d(http.get<ExamDetail>(`/admin/exams/${id}`)),
  preview: (id: string, seed: number) => d(http.get<Record<string, any>>(`/admin/exams/${id}/preview`, { params: { seed } })),
  importFile: (file: File, dryRun: boolean) => {
    const fd = new FormData()
    fd.append("file", file)
    return d(http.post<ImportResult>("/admin/exams/import", fd, { params: { dry_run: dryRun } }))
  },
  update: (id: string, body: ExamUpdate) => d(http.patch<ExamDetail>(`/admin/exams/${id}`, body)),
  remove: (id: string) => d(http.delete(`/admin/exams/${id}`)),
  updateQuestion: (id: string, body: QuestionUpdate) => d(http.patch<QuestionAdmin>(`/admin/questions/${id}`, body)),
  updateGroup: (id: string, body: GroupUpdate) => d(http.patch(`/admin/groups/${id}`, body)),
  updatePart: (id: string, body: PartUpdate) => d(http.patch(`/admin/parts/${id}`, body)),
  newVersion: (id: string) => d(http.post<ExamListItem>(`/admin/exams/${id}/versions`)),
  publish: (id: string) => d(http.post<ExamListItem>(`/admin/exams/${id}/publish`)),
  unpublish: (id: string) => d(http.post<ExamListItem>(`/admin/exams/${id}/unpublish`)),
  createSession: (id: string, body: SessionCreate) => d(http.post<SessionOut>(`/admin/exams/${id}/sessions`, body)),
  updateSession: (id: string, body: SessionUpdate) => d(http.patch<SessionOut>(`/admin/sessions/${id}`, body)),
  stats: (id: string) => d(http.get<ExamStats>(`/admin/exams/${id}/stats`)),
  attempts: (id: string) => d(http.get<AttemptAdminItem[]>(`/admin/exams/${id}/attempts`)),
}

export function errorMessage(err: unknown): string {
  if (err instanceof AxiosError) {
    if (!err.response) return "Không kết nối được máy chủ API. Kiểm tra backend đang chạy và mạng."
    const det = (err.response.data as any)?.detail
    if (typeof det === "string") return det
    if (Array.isArray(det) && det[0]?.msg) return det.map((x: any) => x.msg).join("; ")
    if (det?.message) return det.message
    return `Lỗi ${err.response.status}`
  }
  return err instanceof Error ? err.message : "Đã có lỗi xảy ra"
}

export const STATUS_TEXT: Record<string, string> = {
  draft: "Bản nháp",
  published: "Đã xuất bản",
  archived: "Lưu trữ",
}

export const SESSION_TEXT: Record<string, string> = {
  upcoming: "Sắp mở",
  open: "Đang mở",
  ended: "Đã hết giờ",
  closed: "Đã đóng",
}

export function fmtDate(v?: string | null): string {
  if (!v) return "—"
  return new Date(v).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" })
}

/** datetime-local (gio may) <-> ISO UTC */
export function toLocalInput(d: Date): string {
  const p = (n: number) => String(n).padStart(2, "0")
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`
}
export const fromLocalInput = (s: string) => new Date(s).toISOString()
