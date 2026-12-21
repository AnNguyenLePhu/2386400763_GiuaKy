"""Doc file Word (.docx) de thi TOEIC Reading co gan the (tags).

Dac ta day du: tai lieu "Dac ta tag" trong ho so nop bai va GET /api/v1/admin/tag-guide.
M = MSSV (STUDENT_ID trong .env), vi du M = 2386400763 -> the [2386400763_EXAM].

Moi the nam o DAU mot doan van (paragraph); gia tri cua the la phan con lai cua doan do
cong cac doan khong co the ngay sau no, cho den the ke tiep. Doan van duoc doc tron
ven (python-docx noi moi run), nen Word tach chu thanh nhieu run cung khong sao.

    [M_EXAM] ten de                       bat buoc, the dau tien
    [M_DURATION] 75                       tuy chon, so phut (1-300), mac dinh 75
    [M_DESCRIPTION] mo ta                 tuy chon
    [M_PART] 5|6|7                        bat dau mot Part; cac doan sau la Directions
    [M_SHUFFLE_Q] 0|1                     ngay sau PART: dao cau (Part 5) / dao nguyen nhom (Part 6, 7)
                                          ngay sau GROUP: dao cau trong nhom
    [M_GROUP] 131-134 | tieu de           mo nhom (chi Part 6, 7)
    [M_TEXT] tieu de tai lieu             mot tai lieu cua nhom: van ban, bang
    [M_IMAGE] chu thich                   mot hinh anh (anh nam trong doan nay hoac doan ke tiep)
    [M_BLANK_131]                         (viet BEN TRONG doan van cua TEXT) vi tri cho trong cau 131
    [M_Q] 101                             mo cau hoi
    [M_STEM] noi dung                     noi dung cau hoi (bat buoc Part 5, 7; Part 6 tuy chon)
    [M_A] .. [M_D]                        4 lua chon, dung thu tu A, B, C, D
    [M_KEY] B                             dap an dung
    [M_HINT] goi y                        goi y / giai thich, bat buoc
    [M_SHUFFLE_A] 0|1                     cho phep dao 4 lua chon cua cau
    [M_END_Q]                             dong cau hoi
    [M_END_GROUP]                         dong nhom
    [M_END_EXAM]                          ket thuc de, bat buoc

Thoat ky tu: doan van ban that su bat dau bang "[M_" thi viet "\\[M_" (them dau "\\").
Cac moc [1] [2] [3] [4] cua Part 7 KHONG phai the (the luon co dang [M_TEN]).

parse_docx() KHONG ghi gi vao CSDL: tra ve ParsedExam cung danh sach loi / canh bao;
chi khi khong co loi nao thi tang service moi luu trong mot transaction.
"""

from __future__ import annotations

import html
import io
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph

TAG_RE = re.compile(r"^\s*\[([0-9A-Za-z]+)_([A-Z][A-Z0-9_]*)\]\s*(.*)$", re.DOTALL)
GROUP_LABEL_RE = re.compile(r"^(\d+)\s*-\s*(\d+)\s*(?:\|\s*(.*))?$")

STRUCT_TAGS = {
    "EXAM", "DURATION", "DESCRIPTION", "PART", "SHUFFLE_Q", "GROUP", "TEXT", "IMAGE",
    "Q", "STEM", "A", "B", "C", "D", "KEY", "HINT", "SHUFFLE_A", "END_Q", "END_GROUP", "END_EXAM",
}
OPTION_LABELS = ("A", "B", "C", "D")
# Pham vi so cau cua de TOEIC Reading
STANDARD_RANGES = {5: (101, 130), 6: (131, 146), 7: (147, 200)}

MAX_UNZIPPED_BYTES = 100 * 1024 * 1024  # chong file nen bat thuong (zip bomb)
MAX_IMAGE_BYTES = 10 * 1024 * 1024

IMG_PLACEHOLDER = "{{IMG:%d}}"
IMAGE_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "png": (b"\x89PNG\r\n\x1a\n",),
    "jpg": (b"\xff\xd8\xff",),
    "jpeg": (b"\xff\xd8\xff",),
    "gif": (b"GIF87a", b"GIF89a"),
    "bmp": (b"BM",),
}
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "bmp": "image/bmp"}


# ------------------------------------------------------------------ ket qua


@dataclass
class ImportIssue:
    location: str
    message: str
    fix: str | None = None
    part: int | None = None
    group: str | None = None
    question: int | None = None
    snippet: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "location": self.location,
            "part": self.part,
            "group": self.group,
            "question": self.question,
            "message": self.message,
            "fix": self.fix,
            "snippet": self.snippet,
        }


@dataclass
class ParsedImage:
    index: int
    data: bytes
    ext: str
    caption: str | None = None
    group_label: str | None = None

    @property
    def media_type(self) -> str:
        return MEDIA_TYPES.get(self.ext, "application/octet-stream")


@dataclass
class ParsedQuestion:
    number: int
    part_number: int
    location: str
    stem_lines: list[str] = field(default_factory=list)
    has_stem_tag: bool = False
    options: dict[str, str] = field(default_factory=dict)
    answer: str | None = None
    hint_lines: list[str] = field(default_factory=list)
    has_hint_tag: bool = False
    shuffle_options: bool = False
    has_shuffle_tag: bool = False
    closed: bool = False

    @property
    def content(self) -> str:
        return "\n".join(self.stem_lines).strip()

    @property
    def hint(self) -> str | None:
        text = "\n".join(self.hint_lines).strip()
        return text or None


@dataclass
class ParsedGroup:
    label: str
    title: str | None
    part_number: int
    location: str
    start: int | None
    end: int | None
    passage_html: list[str] = field(default_factory=list)
    blanks: list[int] = field(default_factory=list)
    documents: int = 0
    shuffle_questions: bool = False
    questions: list[ParsedQuestion] = field(default_factory=list)
    closed: bool = False


@dataclass
class ParsedPart:
    number: int
    location: str
    directions_lines: list[str] = field(default_factory=list)
    shuffle_items: bool = False
    # Part 5: ParsedQuestion; Part 6/7: ParsedGroup
    items: list[Any] = field(default_factory=list)

    @property
    def directions(self) -> str | None:
        text = "\n".join(self.directions_lines).strip()
        return text or None


@dataclass
class ParsedExam:
    title: str | None = None
    duration_minutes: int = 75
    description_lines: list[str] = field(default_factory=list)
    parts: list[ParsedPart] = field(default_factory=list)
    images: list[ParsedImage] = field(default_factory=list)
    ended: bool = False
    errors: list[ImportIssue] = field(default_factory=list)
    warnings: list[ImportIssue] = field(default_factory=list)

    @property
    def description(self) -> str | None:
        text = "\n".join(self.description_lines).strip()
        return text or None

    @property
    def questions(self) -> list[ParsedQuestion]:
        out: list[ParsedQuestion] = []
        for part in self.parts:
            for item in part.items:
                if isinstance(item, ParsedGroup):
                    out.extend(item.questions)
                else:
                    out.append(item)
        return out

    @property
    def groups(self) -> list[ParsedGroup]:
        return [i for p in self.parts for i in p.items if isinstance(i, ParsedGroup)]

    def summary(self) -> dict[str, Any]:
        qs = self.questions
        return {
            "title": self.title,
            "duration_minutes": self.duration_minutes,
            "total_questions": len(qs),
            "total_options": sum(len(q.options) for q in qs),
            "total_groups": len(self.groups),
            "first_number": qs[0].number if qs else None,
            "last_number": qs[-1].number if qs else None,
            "parts": [
                {
                    "part_number": p.number,
                    "questions": sum(
                        len(i.questions) if isinstance(i, ParsedGroup) else 1 for i in p.items
                    ),
                    "groups": sum(1 for i in p.items if isinstance(i, ParsedGroup)),
                    "shuffle_items": p.shuffle_items,
                }
                for p in self.parts
            ],
            "images": len(self.images),
        }


# ------------------------------------------------------------------ tien ich docx


def _run_html(run: Any) -> str:
    text = html.escape(run.text or "", quote=False).replace("\t", "&emsp;").replace("\n", "<br>")
    if not text:
        return ""
    if run.bold:
        text = f"<b>{text}</b>"
    if run.italic:
        text = f"<i>{text}</i>"
    if run.underline:
        text = f"<u>{text}</u>"
    return text


def _paragraph_images(par: Paragraph) -> list[tuple[bytes, str]]:
    out: list[tuple[bytes, str]] = []
    for rid in par._element.xpath(".//a:blip/@r:embed"):
        part = par.part.related_parts.get(rid)
        if part is None:
            out.append((b"", "missing"))
            continue
        ext = (part.partname.ext or "png").lower()
        out.append((part.blob, ext))
    return out


def _table_html(table: Table) -> str:
    rows: list[str] = []
    for r_idx, row in enumerate(table.rows):
        cells: list[str] = []
        seen: set[int] = set()
        tag = "th" if r_idx == 0 else "td"
        for cell in row.cells:
            key = id(cell._tc)
            if key in seen:  # o da gop (merged) bi lap lai
                continue
            seen.add(key)
            text = "<br>".join(html.escape(p.text, quote=False) for p in cell.paragraphs)
            cells.append(f"<{tag}>{text}</{tag}>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return '<table class="passage-table">' + "".join(rows) + "</table>"


def _snippet(text: str, n: int = 80) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def check_docx_container(data: bytes) -> str | None:
    """Kiem tra file la goi .docx hop le va khong bung qua lon. Tra ve thong bao loi hoac None."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = zf.namelist()
            if "word/document.xml" not in names:
                return "File không phải tài liệu Word .docx (thiếu word/document.xml)"
            total = sum(i.file_size for i in zf.infolist())
            if total > MAX_UNZIPPED_BYTES:
                return f"Nội dung sau giải nén quá lớn ({total // (1024 * 1024)} MB > 100 MB)"
    except zipfile.BadZipFile:
        return "File không phải .docx hợp lệ (không đọc được gói ZIP)"
    return None


def _image_ok(data: bytes, ext: str) -> bool:
    sigs = IMAGE_SIGNATURES.get(ext)
    return bool(sigs) and any(data.startswith(s) for s in sigs) and len(data) <= MAX_IMAGE_BYTES


# ------------------------------------------------------------------ parser


class _Parser:
    def __init__(self, student_id: str) -> None:
        self.sid = student_id
        self.exam = ParsedExam()
        self.part: ParsedPart | None = None
        self.group: ParsedGroup | None = None
        self.question: ParsedQuestion | None = None
        # truong dang nhan cac doan noi tiep:
        # description | directions | text | image | stem | option:X | hint | None
        self.target: str | None = None
        self.pending_image_caption: str | None = None
        self.pending_image_loc: str | None = None
        self.seen_exam_tag = False
        self.question_numbers: set[int] = set()
        self.last_number: int | None = None
        self.blank_re = re.compile(r"\[" + re.escape(student_id) + r"_BLANK_(\d+)\]")

    def t(self, name: str) -> str:
        return f"[{self.sid}_{name}]"

    # -- bao loi kem ngu canh hien tai
    def error(self, loc: str, msg: str, fix: str | None = None, snippet: str | None = None,
              q: int | None = None) -> None:
        if q is None and self.question is not None:
            q = self.question.number
        self.exam.errors.append(ImportIssue(
            loc, msg, fix,
            part=self.part.number if self.part else None,
            group=self.group.label if self.group else None,
            question=q, snippet=snippet,
        ))

    def warn(self, loc: str, msg: str, fix: str | None = None, q: int | None = None) -> None:
        self.exam.warnings.append(ImportIssue(
            loc, msg, fix,
            part=self.part.number if self.part else None,
            group=self.group.label if self.group else None,
            question=q,
        ))

    # -- dong cau hoi / nhom / part, kiem tra day du
    def close_question(self, loc: str, *, explicit: bool) -> None:
        q = self.question
        if q is None:
            return
        if not explicit:
            self.error(loc, f"Câu {q.number} thiếu thẻ kết thúc {self.t('END_Q')}",
                       f"Thêm đoạn {self.t('END_Q')} sau phần gợi ý của câu {q.number}", q=q.number)
        missing = [lb for lb in OPTION_LABELS if lb not in q.options]
        if missing:
            self.error(q.location, f"Câu {q.number} thiếu lựa chọn: {', '.join(missing)}",
                       f"Thêm các thẻ {', '.join(self.t(m) for m in missing)}", q=q.number)
        for lb, txt in q.options.items():
            if not txt.strip():
                self.error(q.location, f"Câu {q.number}: lựa chọn ({lb}) để trống",
                           f"Nhập nội dung sau thẻ {self.t(lb)}", q=q.number)
        if q.answer is None:
            self.error(q.location, f"Câu {q.number} thiếu đáp án đúng",
                       f"Thêm {self.t('KEY')} A/B/C/D trước {self.t('HINT')}", q=q.number)
        if q.part_number in (5, 7) and not q.content:
            self.error(q.location, f"Câu {q.number} (Part {q.part_number}) thiếu nội dung câu hỏi",
                       f"Thêm {self.t('STEM')} kèm nội dung ngay sau {self.t('Q')} {q.number}", q=q.number)
        if q.hint is None:
            self.error(q.location, f"Câu {q.number} thiếu gợi ý",
                       f"Thêm {self.t('HINT')} kèm lời giải thích cụ thể (không chỉ ghi chữ cái)", q=q.number)
        q.closed = True
        self.question = None
        self.target = None

    def close_group(self, loc: str, *, explicit: bool) -> None:
        if self.question is not None:
            self.close_question(loc, explicit=False)
        g = self.group
        if g is None:
            return
        if not explicit:
            self.error(loc, f"Nhóm {g.label} thiếu thẻ kết thúc {self.t('END_GROUP')}",
                       f"Thêm {self.t('END_GROUP')} sau câu cuối của nhóm {g.label}")
        if g.documents == 0 or not "".join(g.passage_html).strip():
            self.error(g.location, f"Nhóm {g.label} không có tài liệu (văn bản / hình ảnh)",
                       f"Thêm {self.t('TEXT')} hoặc {self.t('IMAGE')} ngay sau {self.t('GROUP')}")
        if not g.questions:
            self.error(g.location, f"Nhóm {g.label} không có câu hỏi nào", f"Thêm các câu {self.t('Q')} vào nhóm")
        elif g.start is not None and g.end is not None:
            nums = [q.number for q in g.questions]
            expected = list(range(g.start, g.end + 1))
            if nums != expected:
                self.error(
                    g.location,
                    f"Nhóm {g.label} khai báo câu {g.start}-{g.end} nhưng chứa {len(nums)} câu {nums[0]}-{nums[-1]}",
                    "Sửa phạm vi trong thẻ GROUP cho khớp số câu thực tế",
                )
        if g.part_number == 6:
            nums_set = {q.number for q in g.questions}
            for n in sorted(nums_set - set(g.blanks)):
                self.error(g.location, f"Câu {n} (Part 6) không có vị trí chỗ trống trong bài",
                           f"Chèn {self.t(f'BLANK_{n}')} vào đúng vị trí trong đoạn văn của {self.t('TEXT')}", q=n)
        for n in g.blanks:
            if n not in {q.number for q in g.questions}:
                self.error(g.location, f"Chỗ trống {self.t(f'BLANK_{n}')} không thuộc câu nào của nhóm {g.label}",
                           "Xóa chỗ trống thừa hoặc sửa số câu")
        if len(g.blanks) != len(set(g.blanks)):
            self.error(g.location, f"Nhóm {g.label} có chỗ trống bị lặp", "Mỗi câu chỉ có một chỗ trống")
        g.closed = True
        self.group = None
        self.target = None

    def close_part(self, loc: str) -> None:
        if self.group is not None:
            self.close_group(loc, explicit=False)
        elif self.question is not None:
            self.close_question(loc, explicit=False)
        if self.part is not None and not self.part.items:
            self.error(self.part.location, f"Part {self.part.number} không có câu hỏi nào",
                       "Thêm câu hỏi hoặc xóa thẻ PART thừa")
        self.part = None

    # -- doan khong co the: noi vao truong hien tai
    def add_continuation(self, loc: str, text: str, html_fragment: str, images: list[tuple[bytes, str]]) -> None:
        if images:
            if self.target != "image" or self.group is None:
                self.error(loc, "Hình ảnh nằm ngoài thẻ IMAGE",
                           f"Đặt hình ngay sau {self.t('IMAGE')} trong một nhóm (GROUP)")
            else:
                self.add_images(loc, images)
                self.target = "image_done"
        if self.target in ("text",) and self.group is not None:
            if html_fragment.strip():
                self.group.passage_html.append(f"<p>{self.render_blanks(loc, text, html_fragment)}</p>")
            return
        if not text.strip():
            return
        if self.target in ("image", "image_done") and self.group is not None:
            self.error(loc, "Văn bản nằm sau thẻ IMAGE", f"Dùng {self.t('TEXT')} cho phần văn bản")
            return
        if self.target == "description":
            self.exam.description_lines.append(text)
        elif self.target == "directions" and self.part is not None:
            self.part.directions_lines.append(text)
        elif self.target == "stem" and self.question is not None:
            self.question.stem_lines.append(text)
        elif self.target and self.target.startswith("option:") and self.question is not None:
            lb = self.target.split(":")[1]
            self.question.options[lb] = (self.question.options[lb] + "\n" + text).strip()
        elif self.target == "hint" and self.question is not None:
            self.question.hint_lines.append(text)
        else:
            self.error(loc, "Nội dung nằm ngoài thẻ hợp lệ (không biết thuộc phần nào)",
                       "Đặt nội dung sau một thẻ phù hợp hoặc xóa đoạn thừa", _snippet(text))

    def add_images(self, loc: str, images: list[tuple[bytes, str]]) -> None:
        assert self.group is not None
        for data, ext in images:
            if ext == "missing" or not _image_ok(data, ext):
                self.error(loc, f"Hình ảnh hỏng hoặc không hỗ trợ (.{ext})",
                           "Chèn lại ảnh PNG/JPG/GIF/BMP, dung lượng ≤ 10 MB (Insert > Pictures)")
                continue
            idx = len(self.exam.images)
            self.exam.images.append(ParsedImage(idx, data, "jpg" if ext == "jpeg" else ext,
                                                self.pending_image_caption, self.group.label))
            cap = self.pending_image_caption
            fig = f'<figure class="passage-img">{IMG_PLACEHOLDER % idx}'
            if cap:
                fig += f"<figcaption>{html.escape(cap, quote=False)}</figcaption>"
            self.group.passage_html.append(fig + "</figure>")

    def render_blanks(self, loc: str, text: str, frag: str) -> str:
        """Thay [M_BLANK_n] bang the span giu dung vi tri cho trong."""
        assert self.group is not None
        found = [int(n) for n in self.blank_re.findall(text)]
        if not found:
            return frag
        self.group.blanks.extend(found)
        if self.blank_re.search(frag) is None or len(self.blank_re.findall(frag)) != len(found):
            # the bi tach boi dinh dang khac nhau -> dung van ban thuan cua doan
            frag = html.escape(text, quote=False)
        return self.blank_re.sub(
            lambda m: f'<span class="blank" data-q="{m.group(1)}">({m.group(1)}) ________</span>', frag
        )

    # -- xu ly mot the
    def handle_tag(self, loc: str, prefix: str, tag: str, value: str, raw: str) -> bool:
        """Tra ve False neu doan nay KHONG phai the (de xu ly nhu van ban)."""
        sid = self.sid
        if prefix != sid:
            if prefix.isdigit():
                self.error(loc, f"Thẻ [{prefix}_{tag}] sai mã sinh viên",
                           f"Đổi thành [{sid}_{tag}]", _snippet(raw))
                return True
            return False  # vd "[Note_ABC]" la van ban binh thuong
        if tag.startswith("BLANK_") and self.target == "text":
            return False  # cho trong dung dau doan van
        if tag not in STRUCT_TAGS:
            self.error(loc, f"Thẻ không hợp lệ: [{prefix}_{tag}]",
                       "Xem danh sách thẻ trong đặc tả; chỗ trống chỉ đặt bên trong văn bản TEXT", _snippet(raw))
            return True
        if self.exam.ended:
            self.error(loc, f"Thẻ {self.t(tag)} nằm sau {self.t('END_EXAM')}", "Xóa nội dung sau END_EXAM")
            return True
        if not self.seen_exam_tag and tag != "EXAM":
            self.error(loc, f"Thẻ đầu tiên của file phải là {self.t('EXAM')}", f"Thêm {self.t('EXAM')} Tên đề ở đầu file")
            self.seen_exam_tag = True

        if self.target == "image":
            self.error(self.pending_image_loc or loc, "Thẻ IMAGE không có hình ảnh",
                       "Chèn ảnh vào cùng đoạn với thẻ IMAGE hoặc đoạn ngay sau")
            self.target = None

        value = value.strip()
        q = self.question
        g = self.group

        if tag == "EXAM":
            if self.exam.title is not None:
                self.error(loc, "Thẻ EXAM bị lặp lại", "Chỉ giữ một thẻ EXAM ở đầu file")
            self.seen_exam_tag = True
            if not value:
                self.error(loc, "Thẻ EXAM phải có tên đề thi", f"Ví dụ: {self.t('EXAM')} ETS TOEIC Reading Test 10")
            self.exam.title = value or None
            self.target = None
        elif tag == "DURATION":
            if self.part is not None:
                self.error(loc, "Thẻ DURATION phải đặt trước Part đầu tiên", "Chuyển thẻ lên đầu file")
            if not value.isdigit() or not (1 <= int(value) <= 300):
                self.error(loc, f"DURATION phải là số phút từ 1 đến 300, nhận được '{value}'", "Ví dụ: 75")
            else:
                self.exam.duration_minutes = int(value)
            self.target = None
        elif tag == "DESCRIPTION":
            if self.part is not None:
                self.error(loc, "Thẻ DESCRIPTION phải đặt trước Part đầu tiên", "Chuyển thẻ lên đầu file")
            if value:
                self.exam.description_lines.append(value)
            self.target = "description"
        elif tag == "PART":
            self.close_part(loc)
            if value not in ("5", "6", "7"):
                self.error(loc, f"PART phải là 5, 6 hoặc 7, nhận được '{value}'", "Ví dụ: [M_PART] 5")
                return True
            num = int(value)
            prev = [p.number for p in self.exam.parts]
            if num in prev:
                self.error(loc, f"Part {num} bị khai báo hai lần", "Gộp các câu vào một PART")
            elif prev and num < prev[-1]:
                self.error(loc, f"Part {num} đặt sau Part {prev[-1]} (sai thứ tự)", "Sắp xếp Part 5 → 6 → 7")
            self.part = ParsedPart(number=num, location=loc)
            self.exam.parts.append(self.part)
            self.target = "directions"
        elif tag == "SHUFFLE_Q":
            flag = self.flag(loc, tag, value)
            if self.part is None:
                self.error(loc, "SHUFFLE_Q phải đặt sau thẻ PART hoặc GROUP", "Đặt ngay dưới PART/GROUP")
            elif g is not None and not g.questions and q is None:
                g.shuffle_questions = flag
                if flag and g.part_number == 6:
                    self.warn(loc, f"Nhóm {g.label} (Part 6) đảo câu trong nhóm có thể làm sai thứ tự chỗ trống",
                              "Nên đặt 0 cho Part 6")
            elif g is None and not self.part.items and q is None:
                self.part.shuffle_items = flag
            else:
                self.error(loc, "SHUFFLE_Q phải đặt ngay sau PART hoặc GROUP (trước câu hỏi đầu tiên)",
                           "Di chuyển thẻ lên ngay dưới PART/GROUP")
        elif tag == "GROUP":
            if g is not None:
                self.close_group(loc, explicit=False)
            elif q is not None:
                self.close_question(loc, explicit=False)
            if self.part is None:
                self.error(loc, "GROUP phải nằm trong một PART", "Thêm [M_PART] 6 hoặc 7 phía trước")
                return True
            if self.part.number == 5:
                self.error(loc, "Part 5 không dùng GROUP (câu hỏi độc lập)", "Xóa thẻ GROUP hoặc chuyển sang Part 6/7")
            m = GROUP_LABEL_RE.match(value)
            start = end = None
            title = None
            if not m:
                self.error(loc, f"GROUP phải có dạng 'số đầu-số cuối', nhận được '{value}'", "Ví dụ: 131-134 | E-mail")
                label = value or "?"
            else:
                start, end = int(m.group(1)), int(m.group(2))
                title = (m.group(3) or "").strip() or None
                label = f"{start}-{end}"
                if end < start:
                    self.error(loc, f"GROUP {label}: số cuối nhỏ hơn số đầu", "Đổi lại thứ tự hai số")
            self.group = ParsedGroup(label=label, title=title, part_number=self.part.number,
                                     location=loc, start=start, end=end)
            self.part.items.append(self.group)
            self.target = None
        elif tag in ("TEXT", "IMAGE"):
            if g is None:
                self.error(loc, f"{tag} phải nằm trong một GROUP", f"Thêm {self.t('GROUP')} phía trước")
                return True
            if g.questions or q is not None:
                self.error(loc, f"{tag} phải đặt trước câu hỏi đầu tiên của nhóm",
                           "Chuyển tài liệu lên ngay sau thẻ GROUP")
            g.documents += 1
            if tag == "TEXT":
                if g.documents > 1:
                    g.passage_html.append('<hr class="doc-sep">')
                if value:
                    g.passage_html.append(f'<p class="doc-title"><b>{html.escape(value, quote=False)}</b></p>')
                self.target = "text"
            else:
                self.pending_image_caption = value or None
                self.pending_image_loc = loc
                self.target = "image"
        elif tag == "Q":
            if q is not None:
                self.close_question(loc, explicit=False)
            if self.part is None:
                self.error(loc, "Câu hỏi phải nằm trong một PART", "Thêm [M_PART] phía trước", _snippet(raw))
                return True
            if self.part.number in (6, 7) and g is None:
                self.error(loc, f"Câu hỏi Part {self.part.number} phải nằm trong một GROUP", "Thêm [M_GROUP] phía trước")
            m = re.match(r"^(\d+)\s*$", value)
            if not m:
                self.error(loc, f"Thẻ Q chỉ chứa số câu, nhận được '{_snippet(value, 30)}'",
                           f"Ví dụ: {self.t('Q')} 101, nội dung câu đặt sau {self.t('STEM')}")
                return True
            num = int(m.group(1))
            if num in self.question_numbers:
                self.error(loc, f"Số câu {num} bị trùng", "Đánh lại số câu liên tục", q=num)
            elif self.last_number is None and num != 101:
                self.error(loc, f"Câu đầu tiên phải là 101, gặp {num}", "Đánh số câu từ 101", q=num)
            elif self.last_number is not None and num != self.last_number + 1:
                self.error(loc, f"Sai thứ tự câu: mong đợi {self.last_number + 1} nhưng gặp {num}",
                           "Đánh số liên tục, không bỏ hoặc lặp số", q=num)
            self.question_numbers.add(num)
            self.last_number = num
            lo, hi = STANDARD_RANGES[self.part.number]
            if not (lo <= num <= hi):
                self.error(loc, f"Câu {num} không thuộc Part {self.part.number} ({lo}-{hi})",
                           "Chuyển câu sang đúng Part", q=num)
            nq = ParsedQuestion(number=num, part_number=self.part.number, location=loc)
            self.question = nq
            if g is not None:
                g.questions.append(nq)
            else:
                self.part.items.append(nq)
            self.target = None
        elif tag in ("STEM", "A", "B", "C", "D", "KEY", "HINT", "SHUFFLE_A", "END_Q"):
            if q is None:
                self.error(loc, f"Thẻ {self.t(tag)} không thuộc câu hỏi nào",
                           f"Đặt sau {self.t('Q')} và trước {self.t('END_Q')}", _snippet(raw))
                return True
            self.handle_question_tag(loc, tag, value, q)
        elif tag == "END_GROUP":
            if g is None:
                self.error(loc, "END_GROUP không có GROUP tương ứng", "Xóa thẻ thừa")
                return True
            self.close_group(loc, explicit=True)
        elif tag == "END_EXAM":
            self.close_part(loc)
            self.exam.ended = True
            self.target = None
        return True

    def flag(self, loc: str, tag: str, value: str) -> bool:
        if value not in ("0", "1"):
            self.error(loc, f"{tag} chỉ nhận 0 hoặc 1, nhận được '{value}'", f"Ví dụ: {self.t(tag)} 1")
            return False
        return value == "1"

    def handle_question_tag(self, loc: str, tag: str, value: str, q: ParsedQuestion) -> None:
        if tag == "STEM":
            if q.has_stem_tag:
                self.error(loc, f"Câu {q.number} có hai thẻ STEM", "Gộp nội dung vào một thẻ")
            if q.options:
                self.error(loc, f"Câu {q.number}: STEM phải đặt trước các lựa chọn", "Chuyển STEM lên ngay sau Q")
            q.has_stem_tag = True
            if value:
                q.stem_lines.append(value)
            self.target = "stem"
        elif tag in OPTION_LABELS:
            if tag in q.options:
                self.error(loc, f"Câu {q.number}: lựa chọn ({tag}) bị lặp lại", "Xóa lựa chọn trùng")
            expected = OPTION_LABELS[len(q.options)] if len(q.options) < 4 else None
            if expected and tag != expected and tag not in q.options:
                self.error(loc, f"Câu {q.number}: lựa chọn ({tag}) sai thứ tự, mong đợi ({expected})",
                           "Sắp xếp A, B, C, D")
            if q.answer is not None:
                self.error(loc, f"Câu {q.number}: lựa chọn ({tag}) phải đặt trước KEY", "Chuyển KEY xuống dưới (D)")
            q.options[tag] = value
            self.target = f"option:{tag}"
        elif tag == "KEY":
            ans = value.strip("() .").upper()
            if q.answer is not None:
                self.error(loc, f"Câu {q.number} có nhiều hơn một KEY", "Chỉ giữ một đáp án đúng")
            if ans not in OPTION_LABELS:
                self.error(loc, f"Câu {q.number}: KEY phải là A, B, C hoặc D, nhận được '{value}'", "Ví dụ: [M_KEY] B")
            else:
                q.answer = ans
            self.target = None
        elif tag == "HINT":
            if q.has_hint_tag:
                self.error(loc, f"Câu {q.number} có hai thẻ HINT", "Gộp gợi ý vào một thẻ")
            q.has_hint_tag = True
            if value:
                q.hint_lines.append(value)
            self.target = "hint"
        elif tag == "SHUFFLE_A":
            if q.has_shuffle_tag:
                self.error(loc, f"Câu {q.number} có hai thẻ SHUFFLE_A", "Xóa thẻ trùng")
            q.has_shuffle_tag = True
            q.shuffle_options = self.flag(loc, tag, value)
            self.target = None
        elif tag == "END_Q":
            self.close_question(loc, explicit=True)

    def finish(self) -> ParsedExam:
        sid = self.sid
        if not self.exam.ended:
            self.close_part("Cuối file")
            self.error("Cuối file", f"Thiếu thẻ kết thúc [{sid}_END_EXAM]", f"Thêm [{sid}_END_EXAM] ở cuối file")
        if self.exam.title is None and not any("EXAM" in e.message for e in self.exam.errors):
            self.error("Đầu file", f"Thiếu thẻ [{sid}_EXAM] (tên đề thi)", f"Thêm [{sid}_EXAM] Tên đề ở đầu file")
        if not self.exam.parts:
            self.error("Toàn file", f"Không tìm thấy thẻ [{sid}_PART] nào", "Thêm [M_PART] 5, 6, 7")
        if not self.exam.questions:
            self.error("Toàn file", "File không có câu hỏi nào", "Thêm câu hỏi bằng thẻ Q")
        return self.exam


def parse_docx(data: bytes, student_id: str) -> ParsedExam:
    problem = check_docx_container(data)
    if problem:
        exam = ParsedExam()
        exam.errors.append(ImportIssue("Toàn file", problem, "Lưu lại file bằng Word dạng .docx"))
        return exam
    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:  # file hong
        exam = ParsedExam()
        exam.errors.append(ImportIssue("Toàn file", f"Không đọc được file Word (.docx): {exc}",
                                       "Mở và lưu lại file bằng Microsoft Word"))
        return exam

    p = _Parser(student_id)
    for idx, block in enumerate(document.iter_inner_content(), start=1):
        loc = f"Đoạn {idx}"
        if isinstance(block, Table):
            if p.target == "text" and p.group is not None:
                p.group.passage_html.append(_table_html(block))
            else:
                p.error(loc, "Bảng (table) chỉ được đặt trong tài liệu của nhóm",
                        f"Đặt bảng sau {p.t('TEXT')} trong một GROUP")
            continue

        text = block.text or ""
        images = _paragraph_images(block)
        m = TAG_RE.match(text)
        if m and p.handle_tag(loc, m.group(1), m.group(2), m.group(3), text):
            if images:
                p.add_continuation(loc, "", "", images)
            continue
        if not text.strip() and not images:
            continue
        stripped = text.lstrip()
        if stripped.startswith("\\["):  # thoat ky tu: \[M_... la van ban
            text = stripped[1:]
            frag = html.escape(text, quote=False)
        else:
            frag = "".join(_run_html(r) for r in block.runs) or html.escape(text, quote=False)
        p.add_continuation(loc, text, frag, images)

    return p.finish()
