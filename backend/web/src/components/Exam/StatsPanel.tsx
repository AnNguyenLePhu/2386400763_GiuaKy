import { useQuery } from "@tanstack/react-query"

import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { errorMessage, examApi, fmtDate } from "@/lib/exam-api"
import { Empty, ErrorBox, Loading, Stat } from "./common"

export function StatsPanel({ examId }: { examId: string }) {
  const st = useQuery({ queryKey: ["stats", examId], queryFn: () => examApi.stats(examId) })
  const at = useQuery({ queryKey: ["attempts", examId], queryFn: () => examApi.attempts(examId) })
  if (st.isPending) return <Loading />
  if (st.isError) return <ErrorBox message={errorMessage(st.error)} onRetry={() => st.refetch()} />
  const s = st.data
  const maxBucket = Math.max(1, ...s.score_distribution.map((b) => b.count))
  return (
    <div className="flex flex-col gap-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Stat label="Lượt thi đã chấm" value={s.attempt_count} hint={`${s.student_count} sinh viên`} />
        <Stat label="Điểm trung bình" value={s.average_score ?? "—"} hint={`trên ${s.total_questions} câu (số câu đúng)`} />
        <Stat label="Cao nhất" value={s.max_score ?? "—"} />
        <Stat label="Thấp nhất" value={s.min_score ?? "—"} />
      </div>
      {s.attempt_count === 0 ? (
        <Empty title="Chưa có lượt thi nào được chấm" />
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <h3 className="font-semibold">Phân bố điểm (% câu đúng)</h3>
            <div className="flex items-end gap-1 h-40 rounded-lg border p-3" role="img" aria-label="Biểu đồ phân bố điểm">
              {s.score_distribution.map((b) => (
                <div key={b.from_percent} className="flex-1 flex flex-col items-center justify-end gap-1 h-full">
                  <span className="text-xs">{b.count || ""}</span>
                  <div className="w-full rounded-t bg-primary" style={{ height: `${(b.count / maxBucket) * 100}%`, minHeight: b.count ? 4 : 0 }} />
                  <span className="text-[10px] text-muted-foreground">{b.from_percent}</span>
                </div>
              ))}
            </div>
          </div>
          <div className="flex flex-col gap-2">
            <h3 className="font-semibold">Top 10 câu nhiều sinh viên làm sai nhất</h3>
            <div className="rounded-lg border overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Hạng</TableHead><TableHead>Câu</TableHead><TableHead>Part</TableHead>
                    <TableHead>Nội dung</TableHead><TableHead>Đáp án</TableHead>
                    <TableHead className="text-right">SV sai</TableHead><TableHead className="text-right">Lượt sai</TableHead>
                    <TableHead className="text-right">Tỉ lệ SV sai</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {s.top_wrong_questions.map((t) => (
                    <TableRow key={t.question_id}>
                      <TableCell>#{t.rank}</TableCell>
                      <TableCell className="font-medium">{t.number}</TableCell>
                      <TableCell>{t.part_number}</TableCell>
                      <TableCell className="max-w-80 truncate" title={t.content ?? ""}>{t.content || "(chỗ trống Part 6)"}</TableCell>
                      <TableCell>{t.correct_label}</TableCell>
                      <TableCell className="text-right">{t.wrong_students}</TableCell>
                      <TableCell className="text-right">{t.wrong_answers}</TableCell>
                      <TableCell className="text-right">{(t.wrong_rate * 100).toFixed(0)}%</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </div>
        </>
      )}
      <details className="rounded-lg border p-4 text-sm">
        <summary className="cursor-pointer font-semibold">Quy tắc thống kê</summary>
        <ul className="list-disc pl-6 mt-2 space-y-1">{s.rules.map((r) => <li key={r}>{r}</li>)}</ul>
      </details>
      <div className="flex flex-col gap-2">
        <h3 className="font-semibold">Danh sách lượt thi</h3>
        {at.isPending && <Loading />}
        {at.isError && <ErrorBox message={errorMessage(at.error)} />}
        {at.data && at.data.length === 0 && <Empty title="Chưa có lượt thi" />}
        {at.data && at.data.length > 0 && (
          <div className="rounded-lg border overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Sinh viên</TableHead><TableHead>Trạng thái</TableHead><TableHead>Bắt đầu</TableHead>
                  <TableHead>Nộp</TableHead><TableHead className="text-right">Đúng</TableHead>
                  <TableHead className="text-right">Sai</TableHead><TableHead className="text-right">Bỏ qua</TableHead>
                  <TableHead className="text-right">Điểm</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {at.data.map((a) => (
                  <TableRow key={a.id}>
                    <TableCell>{a.full_name || a.email}<div className="text-xs text-muted-foreground">{a.email}</div></TableCell>
                    <TableCell>{a.status === "submitted" ? (a.auto_submitted ? "Tự thu khi hết giờ" : "Đã nộp") : "Đang làm"}</TableCell>
                    <TableCell>{fmtDate(a.started_at)}</TableCell>
                    <TableCell>{fmtDate(a.submitted_at)}</TableCell>
                    <TableCell className="text-right">{a.correct_count}</TableCell>
                    <TableCell className="text-right">{a.wrong_count}</TableCell>
                    <TableCell className="text-right">{a.skipped_count}</TableCell>
                    <TableCell className="text-right font-medium">{a.status === "submitted" ? `${a.correct_count}/${a.total_questions}` : "—"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </div>
  )
}
