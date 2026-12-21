import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { AxiosError } from "axios"
import { CheckCircle2, FileSearch, FileUp, XCircle } from "lucide-react"
import { useRef, useState } from "react"

import { ErrorBox, Loading, PageHeader, Stat } from "@/components/Exam/common"
import { Button } from "@/components/ui/button"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"
import { errorMessage, examApi, type ImportErrorDetail, type ImportResult } from "@/lib/exam-api"

export const Route = createFileRoute("/_layout/import")({
  component: ImportPage,
  head: () => ({ meta: [{ title: "Upload đề Word - TOEIC Reading" }] }),
})

type Outcome =
  | { kind: "ok"; result: ImportResult }
  | { kind: "invalid"; detail: ImportErrorDetail }
  | { kind: "error"; message: string }

function ImportPage() {
  const [file, setFile] = useState<File | null>(null)
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { showSuccessToast } = useCustomToast()

  const run = useMutation({
    mutationFn: ({ dry }: { dry: boolean }) => examApi.importFile(file!, dry),
    onMutate: () => setOutcome(null),
    onSuccess: (result) => {
      setOutcome({ kind: "ok", result })
      if (!result.dry_run && result.exam) {
        qc.invalidateQueries({ queryKey: ["exams"] })
        qc.invalidateQueries({ queryKey: ["dashboard"] })
        showSuccessToast(`Đã tạo bản nháp "${result.exam.title}"`)
      }
    },
    onError: (err) => {
      if (err instanceof AxiosError && err.response?.status === 422 && (err.response.data as any)?.detail?.errors) {
        setOutcome({ kind: "invalid", detail: (err.response.data as any).detail })
      } else {
        setOutcome({ kind: "error", message: errorMessage(err) })
      }
    },
  })

  const pick = (f: File | undefined) => {
    setOutcome(null)
    setFile(f ?? null)
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Upload đề thi từ Word"
        desc="File .docx được kiểm tra toàn bộ trước khi lưu. Chỉ file hợp lệ mới tạo bản nháp; có lỗi thì không lưu bất kỳ phần nào."
      />
      <Tabs defaultValue="upload">
        <TabsList>
          <TabsTrigger value="upload">Upload</TabsTrigger>
          <TabsTrigger value="guide">Đặc tả thẻ</TabsTrigger>
        </TabsList>
        <TabsContent value="upload" className="flex flex-col gap-4 mt-4">
          <div
            className="flex flex-col items-center gap-3 rounded-lg border-2 border-dashed p-8 text-center"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              pick(e.dataTransfer.files[0])
            }}
          >
            <FileUp className="size-8 text-muted-foreground" />
            <p>Kéo thả file .docx vào đây hoặc</p>
            <input
              ref={inputRef}
              type="file"
              accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
              className="hidden"
              data-testid="docx-input"
              onChange={(e) => pick(e.target.files?.[0])}
            />
            <Button variant="outline" onClick={() => inputRef.current?.click()}>Chọn file</Button>
            {file && (
              <p className="text-sm">
                Đã chọn: <b>{file.name}</b> ({(file.size / 1024).toFixed(0)} KB)
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" disabled={!file || run.isPending} onClick={() => run.mutate({ dry: true })}>
              <FileSearch /> Kiểm tra (không lưu)
            </Button>
            <Button disabled={!file || run.isPending} onClick={() => run.mutate({ dry: false })}>
              <FileUp /> Kiểm tra và lưu bản nháp
            </Button>
          </div>
          {run.isPending && <Loading text="Đang đọc và kiểm tra file Word…" />}
          {outcome?.kind === "error" && <ErrorBox message={outcome.message} />}
          {outcome?.kind === "invalid" && <InvalidReport detail={outcome.detail} />}
          {outcome?.kind === "ok" && (
            <div className="flex flex-col gap-4 rounded-lg border border-green-600/40 bg-green-600/5 p-5">
              <p className="flex items-center gap-2 font-semibold">
                <CheckCircle2 className="size-5 text-green-600" />
                {outcome.result.dry_run ? "File hợp lệ — chưa lưu (chế độ kiểm tra)" : "Đã lưu bản nháp"}
              </p>
              <SummaryView summary={outcome.result.summary} />
              {outcome.result.warnings.length > 0 && <IssueTable title="Cảnh báo" issues={outcome.result.warnings} />}
              {outcome.result.exam && (
                <div className="flex gap-2">
                  <Button onClick={() => navigate({ to: "/exams/$examId", params: { examId: outcome.result.exam!.id } })}>
                    Xem trước / chỉnh sửa
                  </Button>
                  <Button variant="outline" asChild><Link to="/exams">Về danh sách đề</Link></Button>
                </div>
              )}
            </div>
          )}
        </TabsContent>
        <TabsContent value="guide" className="mt-4">
          <TagGuideView />
        </TabsContent>
      </Tabs>
    </div>
  )
}

function SummaryView({ summary }: { summary: Record<string, any> }) {
  const parts: { part_number: number; questions: number; groups: number }[] = summary.parts ?? []
  return (
    <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
      <div className="col-span-2 md:col-span-5">
        <Stat label="Tên đề" value={<span className="text-base">{summary.title ?? "—"}</span>} />
      </div>
      <Stat label="Thời gian" value={`${summary.duration_minutes ?? "—"} phút`} />
      <Stat label="Số câu" value={summary.total_questions ?? 0} hint={`${summary.first_number ?? "?"}–${summary.last_number ?? "?"}`} />
      <Stat label="Lựa chọn / nhóm" value={`${summary.total_options ?? 0} / ${summary.total_groups ?? 0}`} />
      <Stat label="Hình ảnh" value={summary.images ?? 0} />
      {parts.map((p) => (
        <Stat key={p.part_number} label={`Part ${p.part_number}`} value={`${p.questions} câu`} hint={`${p.groups ?? 0} nhóm`} />
      ))}
    </div>
  )
}

function InvalidReport({ detail }: { detail: ImportErrorDetail }) {
  return (
    <div className="flex flex-col gap-4 rounded-lg border border-destructive/50 bg-destructive/5 p-5" role="alert">
      <p className="flex items-center gap-2 font-semibold">
        <XCircle className="size-5 text-destructive" /> {detail.message}
      </p>
      <IssueTable title={`Lỗi (${detail.errors.length})`} issues={detail.errors} />
      {detail.warnings.length > 0 && <IssueTable title="Cảnh báo" issues={detail.warnings} />}
    </div>
  )
}

function IssueTable({ title, issues }: { title: string; issues: ImportErrorDetail["errors"] }) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">{title}</h3>
      <div className="rounded-md border overflow-x-auto max-h-[480px] overflow-y-auto bg-background">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Vị trí</TableHead>
              <TableHead>Part</TableHead>
              <TableHead>Nhóm</TableHead>
              <TableHead>Câu</TableHead>
              <TableHead>Nguyên nhân</TableHead>
              <TableHead>Cách sửa</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {issues.map((e, i) => (
              <TableRow key={i}>
                <TableCell className="whitespace-nowrap">{e.location}</TableCell>
                <TableCell>{e.part ?? "—"}</TableCell>
                <TableCell>{e.group ?? "—"}</TableCell>
                <TableCell>{e.question ?? "—"}</TableCell>
                <TableCell className="whitespace-normal min-w-64">
                  {e.message}
                  {e.snippet && <div className="text-xs text-muted-foreground mt-1 font-mono break-all">“{e.snippet}”</div>}
                </TableCell>
                <TableCell className="whitespace-normal min-w-56 text-sm">{e.fix ?? "—"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

function TagGuideView() {
  const q = useQuery({ queryKey: ["tag-guide"], queryFn: examApi.tagGuide })
  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox message={errorMessage(q.error)} onRetry={() => q.refetch()} />
  return (
    <div className="flex flex-col gap-4">
      <ul className="list-disc pl-6 text-sm space-y-1">
        {q.data.rules.map((r) => <li key={r}>{r}</li>)}
      </ul>
      <div className="rounded-md border overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Thẻ</TableHead>
              <TableHead>Bắt buộc</TableHead>
              <TableHead>Ý nghĩa</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {q.data.tags.map((t) => (
              <TableRow key={t.tag}>
                <TableCell className="font-mono whitespace-nowrap">{t.tag}</TableCell>
                <TableCell>{t.required}</TableCell>
                <TableCell className="whitespace-normal">{t.description}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}
