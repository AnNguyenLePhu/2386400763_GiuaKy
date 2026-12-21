import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { ArrowLeft, CopyPlus, Send, Trash2, Undo2 } from "lucide-react"

import { ConfirmButton } from "@/components/Exam/ConfirmButton"
import { ErrorBox, Loading, PageHeader, StatusBadge } from "@/components/Exam/common"
import { ExamEditor } from "@/components/Exam/ExamEditor"
import { ExamPreview } from "@/components/Exam/ExamPreview"
import { SessionsPanel } from "@/components/Exam/SessionsPanel"
import { StatsPanel } from "@/components/Exam/StatsPanel"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useCustomToast from "@/hooks/useCustomToast"
import { errorMessage, examApi, fmtDate } from "@/lib/exam-api"

export const Route = createFileRoute("/_layout/exams/$examId")({
  component: ExamPage,
  head: () => ({ meta: [{ title: "Chi tiết đề - TOEIC Reading" }] }),
})

function ExamPage() {
  const { examId } = Route.useParams()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const q = useQuery({ queryKey: ["exam", examId], queryFn: () => examApi.get(examId) })

  if (q.isPending) return <Loading />
  if (q.isError) return <ErrorBox message={errorMessage(q.error)} onRetry={() => q.refetch()} />
  const e = q.data

  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try {
      await fn()
      qc.invalidateQueries({ queryKey: ["exam", examId] })
      qc.invalidateQueries({ queryKey: ["exams"] })
      qc.invalidateQueries({ queryKey: ["dashboard"] })
      showSuccessToast(ok)
    } catch (err) {
      showErrorToast(errorMessage(err))
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Link to="/exams" className="text-sm text-muted-foreground hover:underline flex items-center gap-1">
        <ArrowLeft className="size-4" /> Danh sách đề
      </Link>
      <PageHeader
        title={e.title}
        desc={
          <span className="flex flex-wrap items-center gap-2">
            <StatusBadge status={e.status} /> Phiên bản {e.version} · {e.total_questions} câu · {e.duration_minutes} phút ·
            {" "}{e.attempt_count} lượt thi · cập nhật {fmtDate(e.updated_at)}
            {e.source_filename && <> · file <code className="text-xs">{e.source_filename}</code></>}
          </span>
        }
        actions={
          <>
            {e.status === "draft" && (
              <ConfirmButton title="Xuất bản đề này?" confirmText="Xuất bản"
                description={<>Đề sẽ được kiểm tra đủ 100 câu, đáp án và gợi ý. Phiên bản khác cùng họ đang xuất bản (nếu có) sẽ chuyển sang <b>lưu trữ</b> và đóng ca thi. Sau khi xuất bản, hãy tạo ca thi để sinh viên làm bài.</>}
                onConfirm={() => act(() => examApi.publish(examId), "Đã xuất bản đề")}>
                <Send /> Xuất bản
              </ConfirmButton>
            )}
            {e.status === "published" && (
              <ConfirmButton variant="outline" title="Thu hồi xuất bản?" confirmText="Thu hồi"
                description="Mọi ca thi sẽ bị đóng. Đề chưa có lượt thi quay về bản nháp; đề đã có lượt thi chuyển sang lưu trữ (kết quả giữ nguyên)."
                onConfirm={() => act(() => examApi.unpublish(examId), "Đã thu hồi xuất bản")}>
                <Undo2 /> Thu hồi
              </ConfirmButton>
            )}
            <ConfirmButton variant="outline" title="Tạo phiên bản mới?" confirmText="Tạo phiên bản"
              description="Sao chép toàn bộ đề (câu, nhóm, ảnh) thành bản nháp mới để chỉnh sửa. Đề hiện tại và kết quả đã thi không thay đổi."
              onConfirm={async () => {
                try {
                  const v = await examApi.newVersion(examId)
                  qc.invalidateQueries({ queryKey: ["exams"] })
                  showSuccessToast(`Đã tạo phiên bản ${v.version}`)
                  navigate({ to: "/exams/$examId", params: { examId: v.id } })
                } catch (err) {
                  showErrorToast(errorMessage(err))
                }
              }}>
              <CopyPlus /> Tạo phiên bản mới
            </ConfirmButton>
            {e.status !== "published" && e.attempt_count === 0 && (
              <ConfirmButton variant="destructive" title="Xóa đề?" confirmText="Xóa vĩnh viễn"
                description="Xóa đề nháp cùng câu hỏi và ảnh. Không thể hoàn tác."
                onConfirm={async () => {
                  try {
                    await examApi.remove(examId)
                    qc.invalidateQueries({ queryKey: ["exams"] })
                    showSuccessToast("Đã xóa đề")
                    navigate({ to: "/exams" })
                  } catch (err) {
                    showErrorToast(errorMessage(err))
                  }
                }}>
                <Trash2 /> Xóa
              </ConfirmButton>
            )}
          </>
        }
      />
      {!e.editable && (
        <p className="rounded-md border border-amber-500/50 bg-amber-500/10 p-3 text-sm" role="note">
          🔒 {e.status === "archived" ? "Đề đã lưu trữ" : "Đề đã có lượt thi"} nên không sửa trực tiếp để bảo toàn bài làm và kết quả cũ.
          Bấm <b>Tạo phiên bản mới</b> để sửa trên bản nháp rồi xuất bản lại.
        </p>
      )}
      <Tabs defaultValue="content">
        <TabsList>
          <TabsTrigger value="content">Nội dung & chỉnh sửa</TabsTrigger>
          <TabsTrigger value="preview">Xem trước</TabsTrigger>
          <TabsTrigger value="sessions">Ca thi ({e.sessions.length})</TabsTrigger>
          <TabsTrigger value="stats">Thống kê</TabsTrigger>
        </TabsList>
        <TabsContent value="content" className="mt-4"><ExamEditor key={e.updated_at} exam={e} /></TabsContent>
        <TabsContent value="preview" className="mt-4"><ExamPreview examId={examId} /></TabsContent>
        <TabsContent value="sessions" className="mt-4"><SessionsPanel exam={e} /></TabsContent>
        <TabsContent value="stats" className="mt-4"><StatsPanel examId={examId} /></TabsContent>
      </Tabs>
      {e.parent_id && (
        <p className="text-sm text-muted-foreground">
          Tạo từ phiên bản trước:{" "}
          <Link to="/exams/$examId" params={{ examId: e.parent_id }} className="underline">mở phiên bản gốc</Link>
        </p>
      )}
    </div>
  )
}
