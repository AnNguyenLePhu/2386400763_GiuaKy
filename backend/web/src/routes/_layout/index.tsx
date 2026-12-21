import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { FileUp } from "lucide-react"

import { Empty, ErrorBox, Loading, PageHeader, SessionBadge, Stat, StatusBadge } from "@/components/Exam/common"
import { Button } from "@/components/ui/button"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import useAuth from "@/hooks/useAuth"
import { errorMessage, examApi, fmtDate } from "@/lib/exam-api"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({ meta: [{ title: "Tổng quan - TOEIC Reading" }] }),
})

function Dashboard() {
  const { user } = useAuth()
  const q = useQuery({ queryKey: ["dashboard"], queryFn: examApi.dashboard })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Tổng quan"
        desc={`Xin chào ${user?.full_name || user?.email || ""} — quản lý đề TOEIC Reading, ca thi và kết quả.`}
        actions={
          <Button asChild>
            <Link to="/import">
              <FileUp /> Upload đề Word
            </Link>
          </Button>
        }
      />
      {q.isPending && <Loading />}
      {q.isError && <ErrorBox message={errorMessage(q.error)} onRetry={() => q.refetch()} />}
      {q.data && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <Stat label="Tổng số đề" value={q.data.exam_count} hint={`${q.data.draft_count} nháp · ${q.data.published_count} đã xuất bản`} />
            <Stat label="Ca thi đang mở" value={q.data.open_session_count} />
            <Stat label="Lượt thi đã chấm" value={q.data.graded_attempt_count} hint={`${q.data.in_progress_count} lượt đang làm`} />
            <Stat label="Sinh viên" value={q.data.student_count} />
          </div>
          <div className="flex flex-col gap-3">
            <h2 className="text-lg font-semibold">Đề cập nhật gần đây</h2>
            {q.data.recent_exams.length === 0 ? (
              <Empty title="Chưa có đề thi nào">
                Bấm <b>Upload đề Word</b> để nhập đề đầu tiên.
              </Empty>
            ) : (
              <div className="rounded-lg border">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Đề thi</TableHead>
                      <TableHead>Trạng thái</TableHead>
                      <TableHead>Ca thi</TableHead>
                      <TableHead className="text-right">Lượt thi</TableHead>
                      <TableHead>Cập nhật</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {q.data.recent_exams.map((e) => (
                      <TableRow key={e.id}>
                        <TableCell>
                          <Link to="/exams/$examId" params={{ examId: e.id }} className="font-medium hover:underline">
                            {e.title}
                          </Link>
                          <span className="text-xs text-muted-foreground"> · v{e.version}</span>
                        </TableCell>
                        <TableCell><StatusBadge status={e.status} /></TableCell>
                        <TableCell>{e.open_session ? <SessionBadge state={e.open_session.state ?? "open"} /> : "—"}</TableCell>
                        <TableCell className="text-right">{e.attempt_count}</TableCell>
                        <TableCell>{fmtDate(e.updated_at)}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}
