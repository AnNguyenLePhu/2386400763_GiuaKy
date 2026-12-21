"""Sinh file Word de thi TONG HOP (noi dung tu viet, cung cau truc de TOEIC Reading:
100 cau 101-200, Part 5: 30 cau doc lap, Part 6: 4 nhom x 4 cau co cho trong, Part 7: 15 nhom)
de kiem thu import ma khong can dua noi dung de ETS vao ma nguon.

    data = build_exam_docx("2386400763")                       # file hop le
    data = build_exam_docx(sid, mutate=lambda lines: ...)      # chen loi co chu dich

Moi phan tu cua `lines` la (tag | None, gia tri). Dap an dung cua cau n: KEYS[n].
"""

from __future__ import annotations

import io
import struct
import zlib
from collections.abc import Callable

from docx import Document
from docx.shared import Cm

P7_GROUPS = [(147, 148), (149, 150), (151, 152), (153, 154), (155, 157), (158, 160), (161, 163),
             (164, 167), (168, 171), (172, 175), (176, 180), (181, 185), (186, 190), (191, 195), (196, 200)]
P6_GROUPS = [(131, 134), (135, 138), (139, 142), (143, 146)]
KEYS = {n: "ABCD"[(n * 7) % 4] for n in range(101, 201)}

Line = tuple[str | None, str]


def tiny_png() -> bytes:
    """Anh PNG 2x2 hop le (khong can thu vien anh)."""
    raw = b"".join(b"\x00" + b"\xff\x00\x00" * 2 for _ in range(2))

    def chunk(t: bytes, d: bytes) -> bytes:
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


def _question(n: int, stem: str | None, shuffle_a: int = 1) -> list[Line]:
    out: list[Line] = [("Q", str(n))]
    if stem is not None:
        out.append(("STEM", stem))
    out += [(lb, f"Option {lb} of question {n}") for lb in "ABCD"]
    out += [("KEY", KEYS[n]), ("HINT", f"Giải thích câu {n}: đáp án {KEYS[n]} phù hợp ngữ cảnh."),
            ("SHUFFLE_A", str(shuffle_a)), ("END_Q", "")]
    return out


def exam_lines(title: str = "Đề kiểm thử tổng hợp", with_image: bool = True) -> list[Line]:
    lines: list[Line] = [("EXAM", title), ("DURATION", "75"), ("DESCRIPTION", "Đề sinh tự động cho kiểm thử."),
                         ("PART", "5"), (None, "Directions: choose the best answer."), ("SHUFFLE_Q", "1")]
    for n in range(101, 131):
        lines += _question(n, f"Sentence number {n} with a ------- blank.")
    lines += [("PART", "6"), (None, "Directions: read the texts."), ("SHUFFLE_Q", "1")]
    for a, b in P6_GROUPS:
        lines += [("GROUP", f"{a}-{b} | E-mail"), ("SHUFFLE_Q", "0"), ("TEXT", "E-mail")]
        lines.append((None, " ".join(f"Sentence with blank [SID_BLANK_{n}] here." for n in range(a, b + 1))))
        for n in range(a, b + 1):
            lines += _question(n, None)
        lines.append(("END_GROUP", ""))
    lines += [("PART", "7"), (None, "Directions: read the documents."), ("SHUFFLE_Q", "1")]
    for i, (a, b) in enumerate(P7_GROUPS):
        lines += [("GROUP", f"{a}-{b} | Document {i + 1}"), ("SHUFFLE_Q", "0"), ("TEXT", "Notice"),
                  (None, f"Document for questions {a}-{b}. — [1] —. Text with Vietnamese: Tiếng Việt có dấu."),
                  ("TABLE", "")]
        if with_image and a == 147:
            lines.append(("IMAGE", "Ảnh minh họa"))
        if b - a >= 4:  # nhom nhieu tai lieu
            lines += [("TEXT", "E-mail"), (None, "Second document.")]
        for n in range(a, b + 1):
            lines += _question(n, f"What is stated in document {i + 1} (question {n})?")
        lines.append(("END_GROUP", ""))
    lines.append(("END_EXAM", ""))
    return lines


def build_exam_docx(sid: str, mutate: Callable[[list[Line]], None] | None = None,
                    title: str = "Đề kiểm thử tổng hợp", split_runs: bool = True) -> bytes:
    lines = exam_lines(title)
    if mutate:
        mutate(lines)
    doc = Document()
    for tag, value in lines:
        value = value.replace("[SID_", f"[{sid}_")
        if tag == "TABLE":
            t = doc.add_table(rows=2, cols=2)
            t.cell(0, 0).text, t.cell(0, 1).text = "Item", "Price"
            t.cell(1, 0).text, t.cell(1, 1).text = "Coffee", "$2.25"
            continue
        p = doc.add_paragraph()
        if tag is None:
            p.add_run(value)
            continue
        if tag.startswith("RAW:"):
            p.add_run(tag[4:] + (" " + value if value else ""))
            continue
        text = f"[{sid}_{tag}]"
        if split_runs:  # mo phong Word tach the thanh nhieu run
            p.add_run(text[:4]).bold = True
            p.add_run(text[4:]).bold = True
        else:
            p.add_run(text)
        if value:
            p.add_run(" " + value)
        if tag == "IMAGE":
            p.add_run().add_picture(io.BytesIO(tiny_png()), width=Cm(1))
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def find(lines: list[Line], tag: str, value: str | None = None, last: bool = False) -> int:
    idx = [i for i, (t, v) in enumerate(lines) if t == tag and (value is None or v == value)]
    return idx[-1] if last else idx[0]


def question_span(lines: list[Line], n: int) -> tuple[int, int]:
    start = find(lines, "Q", str(n))
    end = next(i for i in range(start, len(lines)) if lines[i][0] == "END_Q")
    return start, end
