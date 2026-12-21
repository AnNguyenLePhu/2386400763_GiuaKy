import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Play, Plus, Square } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import useCustomToast from "@/hooks/useCustomToast"
import { type ExamDetail, errorMessage, examApi, fmtDate, fromLocalInput, toLocalInput } from "@/lib/exam-api"
import { ConfirmButton } from "./ConfirmButton"
import { Empty, SessionBadge } from "./common"

export function SessionsPanel({ exam }: { exam: ExamDetail }) {
  const qc = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const now = new Date()
  const [name, setName] = useState(`Ca thi ${now.toLocaleDateString("vi-VN")}`)
  const [start, setStart] = useState(toLocalInput(now))
  const [end, setEnd] = useState(toLocalInput(new Date(now.getTime() + 3 * 3600_000)))
  const [maxAttempts, setMaxAttempts] = useState("1")
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["exam", exam.id] })
    qc.invalidateQueries({ queryKey: ["exams"] })
    qc.invalidateQueries({ queryKey: ["dashboard"] })
  }
  const create = useMutation({
    mutationFn: () =>
      examApi.createSession(exam.id, {
        name, start_at: fromLocalInput(start), end_at: fromLocalInput(end), max_attempts: Number(maxAttempts),
      }),
    onSuccess: () => { refresh(); showSuccessToast("Đã tạo ca thi") },
    onError: (e) => showErrorToast(errorMessage(e)),
  })
  const toggle = (id: string, is_open: boolean) =>
    examApi.updateSession(id, { is_open }).then(
      () => { refresh(); showSuccessToast(is_open ? "Đã mở lại ca thi" : "Đã đóng ca thi") },
      (e) => showErrorToast(errorMessage(e)),
    )

  return (
    <div className="flex flex-col gap-5">
      {exam.status !== "published" ? (
        <p className="rounded-md border border-amber-500/50 bg-amber-500/10 p-3 text-sm">
          ⚠ Đề đang ở trạng thái <b>{exam.status === "draft" ? "bản nháp" : "lưu trữ"}</b>. Chỉ đề <b>đã xuất bản</b> mới tạo được ca thi; sinh viên chỉ thấy đề khi có ca đang mở.
        </p>
      ) : (
        <div className="flex flex-wrap gap-3 rounded-lg border p-4 items-end">
          <label className="text-sm flex-1 min-w-56">Tên ca <Input value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label className="text-sm w-56">Bắt đầu <Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} /></label>
          <label className="text-sm w-56">Kết thúc <Input type="datetime-local" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
          <label className="text-sm w-28">Số lượt / SV <Input type="number" min={1} max={10} value={maxAttempts} onChange={(e) => setMaxAttempts(e.target.value)} /></label>
          <Button disabled={create.isPending} onClick={() => create.mutate()}><Plus /> Tạo ca</Button>
          <p className="basis-full text-xs text-muted-foreground">
            Sinh viên được bắt đầu lượt trong khoảng thời gian của ca; mỗi lượt vẫn có {exam.duration_minutes} phút tính theo giờ máy chủ.
            Thi lại: số lượt/SV &gt; 1; thống kê tính mọi lượt đã chấm, Top câu sai đếm theo sinh viên phân biệt.
          </p>
        </div>
      )}
      {exam.sessions.length === 0 ? (
        <Empty title="Chưa có ca thi" />
      ) : (
        <div className="rounded-lg border overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Ca thi</TableHead><TableHead>Trạng thái</TableHead><TableHead>Bắt đầu</TableHead>
                <TableHead>Kết thúc</TableHead><TableHead className="text-right">Lượt/SV</TableHead>
                <TableHead className="text-right">Lượt thi</TableHead><TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {exam.sessions.map((s) => (
                <TableRow key={s.id}>
                  <TableCell className="font-medium">{s.name}</TableCell>
                  <TableCell><SessionBadge state={s.state ?? "open"} /></TableCell>
                  <TableCell>{fmtDate(s.start_at)}</TableCell>
                  <TableCell>{fmtDate(s.end_at)}</TableCell>
                  <TableCell className="text-right">{s.max_attempts}</TableCell>
                  <TableCell className="text-right">{s.attempt_count}</TableCell>
                  <TableCell className="text-right">
                    {s.is_open ? (
                      <ConfirmButton size="sm" variant="outline" title="Đóng ca thi?" confirmText="Đóng ca"
                        description="Sinh viên sẽ không bắt đầu lượt mới. Lượt đang làm vẫn được làm tiếp đến hết giờ và tự thu bài."
                        onConfirm={() => toggle(s.id, false)}>
                        <Square /> Đóng
                      </ConfirmButton>
                    ) : (
                      <Button size="sm" variant="outline" disabled={exam.status !== "published"} onClick={() => toggle(s.id, true)}>
                        <Play /> Mở lại
                      </Button>
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </div>
  )
}
