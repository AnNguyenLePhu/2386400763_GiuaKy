import { useQuery } from "@tanstack/react-query"
import { Shuffle } from "lucide-react"
import { useState } from "react"

import { Button } from "@/components/ui/button"
import { errorMessage, examApi, mediaHtml } from "@/lib/exam-api"
import { ErrorBox, Loading } from "./common"

/** Xem truoc dung nhu sinh vien thay (khong co dap an); seed khac -> thu tu dao khac */
export function ExamPreview({ examId }: { examId: string }) {
  const [seed, setSeed] = useState(1)
  const q = useQuery({ queryKey: ["preview", examId, seed], queryFn: () => examApi.preview(examId, seed) })
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3 text-sm">
        <span>Mã xáo trộn (seed): <b>{seed}</b></span>
        <Button size="sm" variant="outline" onClick={() => setSeed(Math.floor(Math.random() * 100000))}>
          <Shuffle /> Xem một thứ tự đảo khác
        </Button>
        <span className="text-muted-foreground">Mỗi lượt thi của sinh viên có một thứ tự riêng, được lưu lại khi mở lại bài.</span>
      </div>
      {q.isPending && <Loading />}
      {q.isError && <ErrorBox message={errorMessage(q.error)} onRetry={() => q.refetch()} />}
      {q.data?.parts?.map((p: any) => (
        <section key={p.part_number} className="flex flex-col gap-3">
          <h2 className="font-semibold rounded-md bg-muted px-4 py-2">Part {p.part_number}</h2>
          {p.directions && <p className="text-sm text-muted-foreground whitespace-pre-line">{p.directions}</p>}
          {p.items.map((it: any) =>
            it.type === "question" ? (
              <PreviewQuestion key={it.question.id} q={it.question} />
            ) : (
              <div key={it.group.id} className="rounded-lg border p-4 flex flex-col gap-3">
                <b>Câu {it.group.label} · {it.group.title}</b>
                <div className="passage rounded-md bg-muted/40 p-3 text-sm" dangerouslySetInnerHTML={{ __html: mediaHtml(it.group.passage_html) }} />
                {it.group.questions.map((qq: any) => <PreviewQuestion key={qq.id} q={qq} />)}
              </div>
            ),
          )}
        </section>
      ))}
    </div>
  )
}

function PreviewQuestion({ q }: { q: any }) {
  return (
    <div className="rounded-md border p-3 text-sm">
      <p><b>{q.number}.</b> {q.content}</p>
      <ul className="mt-1 grid md:grid-cols-2 gap-1">
        {q.options.map((o: any) => <li key={o.id}>({o.display_label}) {o.content}</li>)}
      </ul>
    </div>
  )
}
