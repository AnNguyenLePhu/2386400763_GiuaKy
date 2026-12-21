import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { FileUp } from "lucide-react"
import { useState } from "react"

import { Empty, ErrorBox, Loading, PageHeader, SessionBadge, StatusBadge } from "@/components/Exam/common"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { errorMessage, examApi, fmtDate } from "@/lib/exam-api"

export const Route = createFileRoute("/_layout/exams/")({
  component: ExamList,
  head: () => ({ meta: [{ title: "Danh sách đề - TOEIC Reading" }] }),
})

function ExamList() {
  const q = useQuery({ queryKey: ["exams"], queryFn: examApi.list })
  const [kw, setKw] = useState("")
  const [status, setStatus] = useState("all")
  const rows = (q.data?.data ?? []).filter(
    (e) => (status === "all" || e.status === status) && e.title.toLowerCase().includes(kw.toLowerCase()),
  )

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Danh sách đề thi"
        desc="Mỗi lần sửa đề đã có người thi sẽ tạo phiên bản mới; kết quả cũ được giữ nguyên."
        actions={
          <Button asChild>
            <Link to="/import"><FileUp /> Upload đề Word</Link>
          </Button>
        }
      />
      <div className="flex flex-wrap gap-3">
        <Input placeholder="Tìm theo tên đề…" value={kw} onChange={(e) => setKw(e.target.value)} className="max-w-xs" aria-label="Tìm đề" />
        <select
          className="h-9 rounded-md border bg-transparent px-3 text-sm"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          aria-label="Lọc trạng thái"
        >
          <option value="all">Tất cả trạng thái</option>
          <option value="draft">Bản nháp</option>
          <option value="published">Đã xuất bản</option>
          <option value="archived">Lưu trữ</option>
        </select>
      </div>
      {q.isPending && <Loading />}
      {q.isError && <ErrorBox message={errorMessage(q.error)} onRetry={() => q.refetch()} />}
      {q.data && rows.length === 0 && (
        <Empty title={q.data.count === 0 ? "Chưa có đề thi" : "Không có đề phù hợp bộ lọc"}>
          {q.data.count === 0 && "Upload file Word có gắn thẻ để tạo đề nháp."}
        </Empty>
      )}
      {rows.length > 0 && (
        <div className="rounded-lg border overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Đề thi</TableHead>
                <TableHead>Phiên bản</TableHead>
                <TableHead>Trạng thái</TableHead>
                <TableHead>Ca thi</TableHead>
                <TableHead className="text-right">Số câu</TableHead>
                <TableHead className="text-right">Lượt thi</TableHead>
                <TableHead>Tạo lúc</TableHead>
                <TableHead />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((e) => (
                <TableRow key={e.id}>
                  <TableCell className="font-medium max-w-72 truncate" title={e.title}>{e.title}</TableCell>
                  <TableCell>v{e.version}</TableCell>
                  <TableCell><StatusBadge status={e.status} /></TableCell>
                  <TableCell>{e.open_session ? <SessionBadge state={e.open_session.state ?? "open"} /> : <span className="text-muted-foreground">Chưa mở</span>}</TableCell>
                  <TableCell className="text-right">{e.total_questions}</TableCell>
                  <TableCell className="text-right">{e.attempt_count}</TableCell>
                  <TableCell>{fmtDate(e.created_at)}</TableCell>
                  <TableCell className="text-right">
                    <Button variant="outline" size="sm" asChild>
                      <Link to="/exams/$examId" params={{ examId: e.id }}>Mở</Link>
                    </Button>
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
