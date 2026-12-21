import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Check, Pencil } from "lucide-react"
import { useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import useCustomToast from "@/hooks/useCustomToast"
import type { GroupAdmin, PartAdmin } from "@/client"
import { type ExamDetail, errorMessage, examApi, mediaHtml, type QuestionAdmin } from "@/lib/exam-api"
import { textareaCls } from "./common"

type Group = GroupAdmin
type Part = Omit<PartAdmin, "questions" | "groups"> & { questions: QuestionAdmin[]; groups: Group[] }

function useSaver(examId: string) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  return {
    done: (msg: string) => {
      qc.invalidateQueries({ queryKey: ["exam", examId] })
      showSuccessToast(msg)
    },
    fail: (e: unknown) => showErrorToast(errorMessage(e)),
  }
}

export function ExamEditor({ exam }: { exam: ExamDetail }) {
  const editable = exam.editable ?? true
  const parts: Part[] = exam.parts.map((p) => ({ ...p, questions: p.questions ?? [], groups: p.groups ?? [] }))
  return (
    <div className="flex flex-col gap-6">
      <ExamInfoForm exam={exam} editable={editable} />
      {parts.map((p) => (
        <section key={p.id} className="flex flex-col gap-3">
          <PartHeader part={p} examId={exam.id} editable={editable} />
          {p.questions.map((q) => <QuestionCard key={q.id} q={q} examId={exam.id} editable={editable} />)}
          {p.groups.map((g) => <GroupCard key={g.id} g={g} examId={exam.id} editable={editable} />)}
        </section>
      ))}
    </div>
  )
}

function ExamInfoForm({ exam, editable }: { exam: ExamDetail; editable: boolean }) {
  const s = useSaver(exam.id)
  const [title, setTitle] = useState(exam.title)
  const [duration, setDuration] = useState(String(exam.duration_minutes))
  const m = useMutation({
    mutationFn: () => examApi.update(exam.id, { title, duration_minutes: Number(duration) }),
    onSuccess: () => s.done("Đã lưu thông tin đề"),
    onError: s.fail,
  })
  return (
    <div className="grid gap-3 rounded-lg border p-4 md:grid-cols-[1fr_160px_auto] items-end">
      <label className="text-sm">Tên đề
        <Input value={title} onChange={(e) => setTitle(e.target.value)} disabled={!editable} />
      </label>
      <label className="text-sm">Thời gian (phút)
        <Input type="number" min={1} max={300} value={duration} onChange={(e) => setDuration(e.target.value)} disabled={!editable} />
      </label>
      <Button disabled={!editable || m.isPending} onClick={() => m.mutate()}>Lưu</Button>
    </div>
  )
}

function PartHeader({ part, examId, editable }: { part: Part; examId: string; editable: boolean }) {
  const s = useSaver(examId)
  const m = useMutation({
    mutationFn: (v: boolean) => examApi.updatePart(part.id, { shuffle_items: v }),
    onSuccess: () => s.done(`Đã cập nhật cờ đảo Part ${part.part_number}`),
    onError: s.fail,
  })
  const count = part.questions.length + part.groups.reduce((a, g) => a + g.questions.length, 0)
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-muted px-4 py-2">
      <h2 className="font-semibold">Part {part.part_number} · {count} câu{part.groups.length ? ` · ${part.groups.length} nhóm` : ""}</h2>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={part.shuffle_items} disabled={!editable || m.isPending}
          onChange={(e) => m.mutate(e.target.checked)} />
        {part.part_number === 5 ? "Đảo thứ tự câu" : "Đảo thứ tự nhóm"}
      </label>
    </div>
  )
}

function GroupCard({ g, examId, editable }: { g: Group; examId: string; editable: boolean }) {
  const s = useSaver(examId)
  const [editing, setEditing] = useState(false)
  const [html, setHtml] = useState(g.passage_html)
  const [title, setTitle] = useState(g.title ?? "")
  const [shuffle, setShuffle] = useState(g.shuffle_questions)
  const m = useMutation({
    mutationFn: () => examApi.updateGroup(g.id, { passage_html: html, title, shuffle_questions: shuffle }),
    onSuccess: () => {
      setEditing(false)
      s.done(`Đã lưu nhóm ${g.label}`)
    },
    onError: s.fail,
  })
  return (
    <details className="rounded-lg border" open={false}>
      <summary className="cursor-pointer select-none px-4 py-3 flex flex-wrap items-center gap-2">
        <b>Nhóm {g.label}</b> <span className="text-muted-foreground">{g.title}</span>
        {g.shuffle_questions && <Badge variant="outline">đảo câu trong nhóm</Badge>}
      </summary>
      <div className="border-t p-4 flex flex-col gap-4">
        {editing ? (
          <div className="flex flex-col gap-2">
            <label className="text-sm">Tiêu đề nhóm <Input value={title} onChange={(e) => setTitle(e.target.value)} /></label>
            <label className="text-sm">Bài đọc (HTML; Part 6 phải giữ đủ các thẻ chỗ trống)
              <textarea className={`${textareaCls} min-h-64 font-mono text-xs`} value={html} onChange={(e) => setHtml(e.target.value)} />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={shuffle} onChange={(e) => setShuffle(e.target.checked)} /> Đảo thứ tự câu trong nhóm
            </label>
            <div className="flex gap-2">
              <Button size="sm" disabled={m.isPending} onClick={() => m.mutate()}><Check /> Lưu nhóm</Button>
              <Button size="sm" variant="outline" onClick={() => { setEditing(false); setHtml(g.passage_html) }}>Hủy</Button>
            </div>
          </div>
        ) : (
          <div className="flex flex-col gap-2">
            <div className="passage prose-sm max-w-none rounded-md bg-muted/40 p-3" dangerouslySetInnerHTML={{ __html: mediaHtml(g.passage_html) }} />
            {editable && <Button size="sm" variant="outline" className="self-start" onClick={() => setEditing(true)}><Pencil /> Sửa bài đọc</Button>}
          </div>
        )}
        {g.questions.map((q: QuestionAdmin) => <QuestionCard key={q.id} q={q} examId={examId} editable={editable} />)}
      </div>
    </details>
  )
}

function QuestionCard({ q, examId, editable }: { q: QuestionAdmin; examId: string; editable: boolean }) {
  const s = useSaver(examId)
  const [editing, setEditing] = useState(false)
  const [content, setContent] = useState(q.content ?? "")
  const [opts, setOpts] = useState<Record<string, string>>(Object.fromEntries(q.options.map((o) => [o.label, o.content])))
  const [key, setKey] = useState(q.correct_label)
  const [hint, setHint] = useState(q.explanation ?? "")
  const [shuffle, setShuffle] = useState(q.shuffle_options)
  const m = useMutation({
    mutationFn: () =>
      examApi.updateQuestion(q.id, {
        content, explanation: hint, correct_label: key as any, shuffle_options: shuffle, options: opts as any,
      }),
    onSuccess: () => {
      setEditing(false)
      s.done(`Đã lưu câu ${q.number}`)
    },
    onError: s.fail,
  })

  if (editing) {
    return (
      <div className="rounded-lg border-2 border-primary/40 p-4 flex flex-col gap-3" data-testid={`q-edit-${q.number}`}>
        <b>Sửa câu {q.number}</b>
        <label className="text-sm">Nội dung câu hỏi
          <textarea className={textareaCls} value={content} onChange={(e) => setContent(e.target.value)} />
        </label>
        <fieldset className="grid gap-2 md:grid-cols-2">
          <legend className="text-sm mb-1">Lựa chọn (chọn nút tròn cho đáp án đúng)</legend>
          {"ABCD".split("").map((lb) => (
            <label key={lb} className="flex items-center gap-2 text-sm">
              <input type="radio" name={`key-${q.id}`} checked={key === lb} onChange={() => setKey(lb)} aria-label={`Đáp án đúng ${lb}`} />
              <b className="w-4">{lb}</b>
              <Input value={opts[lb] ?? ""} onChange={(e) => setOpts({ ...opts, [lb]: e.target.value })} />
            </label>
          ))}
        </fieldset>
        <label className="text-sm">Gợi ý / giải thích (bắt buộc)
          <textarea className={textareaCls} value={hint} onChange={(e) => setHint(e.target.value)} />
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={shuffle} onChange={(e) => setShuffle(e.target.checked)} /> Cho phép đảo thứ tự lựa chọn
        </label>
        <div className="flex gap-2">
          <Button size="sm" disabled={m.isPending || !hint.trim()} onClick={() => m.mutate()}><Check /> Lưu câu</Button>
          <Button size="sm" variant="outline" onClick={() => setEditing(false)}>Hủy</Button>
        </div>
      </div>
    )
  }
  return (
    <div className="rounded-lg border p-4 flex flex-col gap-2" data-testid={`q-${q.number}`}>
      <div className="flex items-start justify-between gap-2">
        <p><b>{q.number}.</b> {q.content || <i className="text-muted-foreground">(chỗ trống trong bài đọc)</i>}</p>
        <div className="flex items-center gap-2 shrink-0">
          {!q.shuffle_options && <Badge variant="outline">không đảo lựa chọn</Badge>}
          {editable && <Button size="sm" variant="ghost" onClick={() => setEditing(true)} aria-label={`Sửa câu ${q.number}`}><Pencil /> Sửa</Button>}
        </div>
      </div>
      <ul className="grid gap-1 md:grid-cols-2 text-sm">
        {q.options.map((o) => (
          <li key={o.id} className={o.label === q.correct_label ? "font-semibold" : ""}>
            ({o.label}) {o.content} {o.label === q.correct_label && <span className="text-green-700 dark:text-green-400">✓ đáp án</span>}
          </li>
        ))}
      </ul>
      <p className="text-sm text-muted-foreground"><b>Gợi ý:</b> {q.explanation}</p>
    </div>
  )
}
