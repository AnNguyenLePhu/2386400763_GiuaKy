"""Kiem thu nghiep vu TOEIC tren SQL Server thu nghiem (ToeicExam_Test).

Bao gom: import dung / sai (dem ban ghi truoc-sau), loi giua transaction, phan quyen, sua de,
phien ban, ca thi, dao cau / dap an, khong lo dap an, luu tam + client_seq, cham 73/17/10,
nop kep, tu thu bai bang dong ho gia, thong ke theo sinh vien phan biet.
"""

from __future__ import annotations

import json
import random
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func
from sqlmodel import Session, select

from app.core.config import settings
from app.exam_models import (
    Attempt,
    Exam,
    ExamAsset,
    ExamPart,
    ExamSession,
    Question,
    QuestionGroup,
    QuestionOption,
)
from app.exam_service import MEDIA_ROOT, finalize_expired_attempts, utcnow
from tests.utils.docx_factory import build_exam_docx, find, question_span
from tests.utils.utils import random_lower_string

API = settings.API_V1_STR
SID = settings.STUDENT_ID
TABLES = (Exam, ExamPart, QuestionGroup, Question, QuestionOption, ExamAsset, ExamSession, Attempt)


# ------------------------------------------------------------------ tien ich


def counts(db: Session) -> dict[str, int]:
    db.expire_all()
    return {t.__name__: db.exec(select(func.count()).select_from(t)).one() for t in TABLES}


def upload(client: TestClient, headers: dict[str, str], data: bytes, name: str = "de.docx", **params: Any):
    return client.post(
        f"{API}/admin/exams/import",
        headers=headers,
        params=params,
        files={"file": (name, data, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )


def new_student(client: TestClient) -> dict[str, str]:
    email = f"sv_{random_lower_string()[:10]}@toeic.edu.vn"
    pw = "Test!" + random_lower_string() + "7"
    r = client.post(f"{API}/users/signup", json={"email": email, "password": pw, "full_name": "Sinh Viên Test"})
    assert r.status_code == 200, r.text
    r = client.post(f"{API}/login/access-token", data={"username": email, "password": pw})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def import_publish_open(client: TestClient, admin: dict[str, str], title: str, max_attempts: int = 3) -> str:
    r = upload(client, admin, build_exam_docx(SID, title=title))
    assert r.status_code == 200, r.text
    exam_id = r.json()["exam"]["id"]
    assert client.post(f"{API}/admin/exams/{exam_id}/publish", headers=admin).status_code == 200
    now = utcnow()
    r = client.post(
        f"{API}/admin/exams/{exam_id}/sessions",
        headers=admin,
        json={"name": "Ca 1", "start_at": (now - timedelta(minutes=1)).isoformat(),
              "end_at": (now + timedelta(hours=2)).isoformat(), "max_attempts": max_attempts},
    )
    assert r.status_code == 200, r.text
    return exam_id


def answer_key(client: TestClient, admin: dict[str, str], exam_id: str) -> dict[str, dict[str, Any]]:
    """question_id -> {number, correct option id, a wrong option id}"""
    d = client.get(f"{API}/admin/exams/{exam_id}", headers=admin).json()
    out: dict[str, dict[str, Any]] = {}
    for part in d["parts"]:
        qs = part["questions"] + [q for g in part["groups"] for q in g["questions"]]
        for q in qs:
            by_label = {o["label"]: o["id"] for o in q["options"]}
            wrong = next(lb for lb in "ABCD" if lb != q["correct_label"])
            out[q["id"]] = {"number": q["number"], "right": by_label[q["correct_label"]], "wrong": by_label[wrong]}
    return out


def flat_questions(session_payload: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for part in session_payload["parts"]:
        for item in part["items"]:
            out += [item["question"]] if item["type"] == "question" else item["group"]["questions"]
    return out


# ------------------------------------------------------------------ import


def test_import_valid_full_exam(client: TestClient, superuser_token_headers: dict[str, str], db: Session) -> None:
    before = counts(db)
    r = upload(client, superuser_token_headers, build_exam_docx(SID, title="Import hợp lệ"))
    assert r.status_code == 200, r.text
    body = r.json()
    s = body["summary"]
    assert s["total_questions"] == 100 and s["total_options"] == 400 and s["total_groups"] == 19
    assert (s["first_number"], s["last_number"]) == (101, 200)
    assert [p["questions"] for p in s["parts"]] == [30, 16, 54]
    assert body["exam"]["status"] == "draft" and body["warnings"] == []
    after = counts(db)
    assert after["Question"] - before["Question"] == 100
    assert after["QuestionOption"] - before["QuestionOption"] == 400
    assert after["QuestionGroup"] - before["QuestionGroup"] == 19
    assert after["ExamAsset"] - before["ExamAsset"] == 1
    detail = client.get(f"{API}/admin/exams/{body['exam']['id']}", headers=superuser_token_headers).json()
    p6 = next(p for p in detail["parts"] if p["part_number"] == 6)
    assert 'class="blank" data-q="131"' in p6["groups"][0]["passage_html"]
    assert detail["assets"][0]["url"].startswith("/media/exams/")
    assert client.get(detail["assets"][0]["url"]).status_code == 200  # anh duoc phuc vu
    # kiem tra kho (dry_run) khong ghi gi
    before = counts(db)
    r = upload(client, superuser_token_headers, build_exam_docx(SID), dry_run=True)
    assert r.status_code == 200 and r.json()["dry_run"] is True
    assert counts(db) == before


def _drop(tag: str, n: int = 200):
    def m(lines):
        a, b = question_span(lines, n)
        i = next(i for i in range(a, b + 1) if lines[i][0] == tag)
        del lines[i]
    return m


def _set_q(n: int, new_value: str):
    def m(lines):
        lines[find(lines, "Q", str(n))] = ("Q", new_value)
    return m


def _wrong_sid(lines):
    i = find(lines, "Q", "200")
    lines[i] = ("RAW:[2386400700_Q]", "200")


def _remove_group_tag(lines):
    del lines[find(lines, "GROUP", "196-200 | Document 15")]


ERROR_CASES = {
    "thieu_KEY_cau_cuoi": (_drop("KEY"), "thiếu đáp án", 200),
    "thieu_HINT_cau_cuoi": (_drop("HINT"), "thiếu gợi ý", 200),
    "thieu_lua_chon_D": (_drop("D"), "thiếu lựa chọn", 200),
    "thieu_END_Q": (_drop("END_Q"), "END_Q", 200),
    "sai_MSSV": (_wrong_sid, "sai mã sinh viên", None),
    "nhay_so": (_set_q(200, "201"), "Sai thứ tự", 201),
    "trung_so": (_set_q(200, "199"), "bị trùng", 199),
    "thieu_nhom": (_remove_group_tag, "", None),
    "thieu_END_EXAM": (lambda lines: lines.pop(), "END_EXAM", None),
    "tag_la": (lambda lines: lines.insert(len(lines) - 2, ("ABC", "x")), "Thẻ không hợp lệ", None),
    "SHUFFLE_khong_phai_0_1": (lambda lines: lines.__setitem__(find(lines, "SHUFFLE_A", last=True), ("SHUFFLE_A", "yes")),
                               "0 hoặc 1", 200),
}


@pytest.mark.parametrize("case", list(ERROR_CASES))
def test_import_errors_save_nothing(case: str, client: TestClient, superuser_token_headers: dict[str, str],
                                    db: Session) -> None:
    mutate, needle, qnum = ERROR_CASES[case]
    before = counts(db)
    r = upload(client, superuser_token_headers, build_exam_docx(SID, mutate=mutate))
    assert r.status_code == 422, r.text
    detail = r.json()["detail"]
    assert "Không có dữ liệu nào được lưu" in detail["message"]
    errors = detail["errors"]
    assert errors and all(e["location"] and e["fix"] for e in errors)
    if needle:
        assert any(needle.lower() in e["message"].lower() for e in errors), errors
    if qnum:
        assert any(e["question"] == qnum for e in errors), errors
    assert counts(db) == before


def test_import_rejects_non_docx(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    assert upload(client, superuser_token_headers, b"hello", name="de.txt").status_code == 400
    r = upload(client, superuser_token_headers, b"not a zip")
    assert r.status_code == 422 and "không phải" in r.json()["detail"]["errors"][0]["message"].lower()


def test_failure_mid_transaction_rolls_back(client: TestClient, superuser_token_headers: dict[str, str],
                                            db: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.exam_service as svc

    real = svc._add_question
    created_dirs_before = set((MEDIA_ROOT / "exams").glob("*")) if (MEDIA_ROOT / "exams").exists() else set()

    def boom(session, exam_id, pq, group_id):
        if pq.number == 150:
            raise RuntimeError("Lỗi giả lập khi ghi câu 150")
        return real(session, exam_id, pq, group_id)

    monkeypatch.setattr(svc, "_add_question", boom)
    before = counts(db)
    r = upload(client, superuser_token_headers, build_exam_docx(SID))
    assert r.status_code == 500 and "đã hủy toàn bộ" in r.json()["detail"]
    assert counts(db) == before
    created_dirs_after = set((MEDIA_ROOT / "exams").glob("*")) if (MEDIA_ROOT / "exams").exists() else set()
    assert created_dirs_after == created_dirs_before  # anh tam da duoc don


# ------------------------------------------------------------------ phan quyen


def test_permissions(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    student = new_student(client)
    r = upload(client, superuser_token_headers, build_exam_docx(SID, title="Đề nháp bí mật"))
    draft_id = r.json()["exam"]["id"]
    # sinh vien khong goi duoc API giang vien, ke ca biet ID
    for method, url in [("get", "/admin/exams"), ("get", f"/admin/exams/{draft_id}"),
                        ("post", f"/admin/exams/{draft_id}/publish"), ("get", f"/admin/exams/{draft_id}/stats"),
                        ("get", "/admin/dashboard")]:
        assert getattr(client, method)(f"{API}{url}", headers=student).status_code == 403
    assert upload(client, student, build_exam_docx(SID)).status_code == 403
    # de nhap khong hien va khong bat dau duoc
    assert all(e["id"] != draft_id for e in client.get(f"{API}/exams", headers=student).json()["data"])
    assert client.post(f"{API}/exams/{draft_id}/attempts", headers=student).status_code == 404
    # khong tu nang quyen
    client.patch(f"{API}/users/me", headers=student, json={"is_superuser": True, "full_name": "X"})
    assert client.get(f"{API}/users/me", headers=student).json()["is_superuser"] is False
    # da xuat ban nhung chua mo ca -> khong thi duoc
    client.post(f"{API}/admin/exams/{draft_id}/publish", headers=superuser_token_headers)
    assert client.post(f"{API}/exams/{draft_id}/attempts", headers=student).status_code == 403
    # khong xem bai nguoi khac
    exam_id = import_publish_open(client, superuser_token_headers, "Đề phân quyền")
    other = new_student(client)
    att = client.post(f"{API}/exams/{exam_id}/attempts", headers=student).json()
    for url in [f"/attempts/{att['attempt_id']}", f"/attempts/{att['attempt_id']}/result"]:
        assert client.get(f"{API}{url}", headers=other).status_code == 404
    assert client.post(f"{API}/attempts/{att['attempt_id']}/submit", headers=other).status_code == 404


# ------------------------------------------------------------------ sua de + phien ban


def test_edit_and_versioning(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    admin = superuser_token_headers
    r = upload(client, admin, build_exam_docx(SID, title="Đề sửa"))
    exam_id = r.json()["exam"]["id"]
    d = client.get(f"{API}/admin/exams/{exam_id}", headers=admin).json()
    q101 = d["parts"][0]["questions"][0]
    r = client.patch(f"{API}/admin/questions/{q101['id']}", headers=admin,
                     json={"content": "Câu đã sửa", "correct_label": "C", "explanation": "Gợi ý mới",
                           "shuffle_options": False, "options": {"A": "Lựa chọn A mới"}})
    assert r.status_code == 200 and r.json()["correct_label"] == "C"
    assert r.json()["options"][0]["content"] == "Lựa chọn A mới"
    # kiem tra lai khi luu
    assert client.patch(f"{API}/admin/questions/{q101['id']}", headers=admin, json={"options": {"B": " "}}).status_code == 422
    assert client.patch(f"{API}/admin/questions/{q101['id']}", headers=admin, json={"content": ""}).status_code == 422
    g6 = next(p for p in d["parts"] if p["part_number"] == 6)["groups"][0]
    bad = client.patch(f"{API}/admin/groups/{g6['id']}", headers=admin, json={"passage_html": "<p>mất chỗ trống</p>"})
    assert bad.status_code == 422
    part5 = d["parts"][0]
    assert client.patch(f"{API}/admin/parts/{part5['id']}", headers=admin, json={"shuffle_items": False}).status_code == 200

    # xuat ban, mo ca, sinh vien lam bai -> khong sua truc tiep duoc nua
    client.post(f"{API}/admin/exams/{exam_id}/publish", headers=admin)
    now = utcnow()
    client.post(f"{API}/admin/exams/{exam_id}/sessions", headers=admin,
                json={"name": "Ca", "start_at": (now - timedelta(minutes=1)).isoformat(),
                      "end_at": (now + timedelta(hours=1)).isoformat()})
    student = new_student(client)
    att = client.post(f"{API}/exams/{exam_id}/attempts", headers=student).json()
    r = client.patch(f"{API}/admin/questions/{q101['id']}", headers=admin, json={"content": "Sửa lần 2"})
    assert r.status_code == 409
    # tao phien ban moi -> ban nhap sua duoc, bai cu khong doi
    v2 = client.post(f"{API}/admin/exams/{exam_id}/versions", headers=admin).json()
    assert v2["version"] == 2 and v2["status"] == "draft" and v2["editable"] is True
    d2 = client.get(f"{API}/admin/exams/{v2['id']}", headers=admin).json()
    assert d2["total_questions"] == 100 and len(d2["assets"]) == 1
    q101_v2 = d2["parts"][0]["questions"][0]
    assert client.patch(f"{API}/admin/questions/{q101_v2['id']}", headers=admin,
                        json={"content": "Nội dung phiên bản 2"}).status_code == 200
    old = client.get(f"{API}/attempts/{att['attempt_id']}", headers=student).json()
    assert any(q["content"] == "Câu đã sửa" for q in flat_questions(old))
    # xuat ban v2 -> v1 luu tru, bai dang lam van tiep tuc
    assert client.post(f"{API}/admin/exams/{v2['id']}/publish", headers=admin).status_code == 200
    assert client.get(f"{API}/admin/exams/{exam_id}", headers=admin).json()["status"] == "archived"
    assert client.get(f"{API}/attempts/{att['attempt_id']}", headers=student).json()["status"] == "in_progress"


# ------------------------------------------------------------------ lam bai


def test_shuffle_layout_and_no_key_leak(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    exam_id = import_publish_open(client, superuser_token_headers, "Đề đảo")
    s1 = client.post(f"{API}/exams/{exam_id}/attempts", headers=new_student(client)).json()
    s2 = client.post(f"{API}/exams/{exam_id}/attempts", headers=(st2 := new_student(client))).json()
    raw = json.dumps(s1)
    for leak in ("correct_label", "is_correct", "explanation", "Giải thích câu"):
        assert leak not in raw
    n1 = [q["number"] for q in flat_questions(s1)]
    n2 = [q["number"] for q in flat_questions(s2)]
    assert sorted(n1) == list(range(101, 201)) and n1 != n2
    # Part 5 truoc, roi Part 6, Part 7 (dao trong Part, khong tron giua Part)
    assert [p["part_number"] for p in s1["parts"]] == [5, 6, 7]
    for part in s1["parts"][1:]:
        for item in part["items"]:
            g = item["group"]
            nums = [q["number"] for q in g["questions"]]
            assert nums == list(range(int(g["label"].split("-")[0]), int(g["label"].split("-")[1]) + 1))
    # mo lai bai -> giu nguyen thu tu va thu tu lua chon
    again = client.get(f"{API}/attempts/{s2['attempt_id']}", headers=st2).json()
    assert [(q["id"], [o["id"] for o in q["options"]]) for q in flat_questions(again)] == \
           [(q["id"], [o["id"] for o in q["options"]]) for q in flat_questions(s2)]
    # it nhat mot cau bi dao lua chon
    assert any([o["content"][7] for o in q["options"]] != list("ABCD") for q in flat_questions(s1))


def test_grade_73_17_10_and_stats(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    admin = superuser_token_headers
    exam_id = import_publish_open(client, admin, "Đề chấm điểm", max_attempts=2)
    key = answer_key(client, admin, exam_id)
    stu = new_student(client)
    sess = client.post(f"{API}/exams/{exam_id}/attempts", headers=stu).json()
    qs = sorted(flat_questions(sess), key=lambda q: q["number"])
    plan = ["right"] * 73 + ["wrong"] * 17 + ["skip"] * 10
    random.Random(7).shuffle(plan)
    wrong_numbers = []
    for q, what in zip(qs, plan):
        if what == "skip":
            continue
        if what == "wrong":
            wrong_numbers.append(q["number"])
        r = client.put(f"{API}/attempts/{sess['attempt_id']}/answers", headers=stu,
                       json={"question_id": q["id"], "option_id": key[q["id"]][what]})
        assert r.status_code == 200
    # chon roi bo chon mot cau "skip" -> van la bo qua
    skip_q = qs[plan.index("skip")]
    client.put(f"{API}/attempts/{sess['attempt_id']}/answers", headers=stu,
               json={"question_id": skip_q["id"], "option_id": key[skip_q["id"]]["right"]})
    r = client.put(f"{API}/attempts/{sess['attempt_id']}/answers", headers=stu,
                   json={"question_id": skip_q["id"], "option_id": None})
    assert r.json()["answered_count"] == 90
    res1 = client.post(f"{API}/attempts/{sess['attempt_id']}/submit", headers=stu).json()
    res2 = client.post(f"{API}/attempts/{sess['attempt_id']}/submit", headers=stu).json()  # nop kep
    assert (res1["correct_count"], res1["wrong_count"], res1["skipped_count"], res1["score"]) == (73, 17, 10, 73)
    assert res1 == res2
    assert res1["correct_count"] + res1["wrong_count"] + res1["skipped_count"] == 100
    detail = client.get(f"{API}/attempts/{sess['attempt_id']}/result", headers=stu).json()
    assert sum(p["correct"] for p in detail["by_part"]) == 73
    assert detail["questions"][0]["explanation"]  # goi y chi co sau khi nop
    # sua sau khi nop -> 409
    r = client.put(f"{API}/attempts/{sess['attempt_id']}/answers", headers=stu,
                   json={"question_id": qs[0]["id"], "option_id": None})
    assert r.status_code == 409

    # SV thu 2 sai cau dau tien trong danh sach sai; SV 1 thi lai va sai lai -> van tinh 1 SV
    target = wrong_numbers[0]
    tq = next(q for q in qs if q["number"] == target)
    stu2 = new_student(client)
    s2 = client.post(f"{API}/exams/{exam_id}/attempts", headers=stu2).json()
    client.put(f"{API}/attempts/{s2['attempt_id']}/answers", headers=stu2,
               json={"question_id": tq["id"], "option_id": key[tq["id"]]["wrong"]})
    client.post(f"{API}/attempts/{s2['attempt_id']}/submit", headers=stu2)
    s3 = client.post(f"{API}/exams/{exam_id}/attempts", headers=stu).json()  # thi lai (luot 2)
    client.put(f"{API}/attempts/{s3['attempt_id']}/answers", headers=stu,
               json={"question_id": tq["id"], "option_id": key[tq["id"]]["wrong"]})
    client.post(f"{API}/attempts/{s3['attempt_id']}/submit", headers=stu)
    # het luot trong ca
    assert client.post(f"{API}/exams/{exam_id}/attempts", headers=stu).status_code == 409

    st = client.get(f"{API}/admin/exams/{exam_id}/stats", headers=admin).json()
    assert st["attempt_count"] == 3 and st["student_count"] == 2
    assert st["average_score"] == round((73 + 0 + 0) / 3, 2)
    top = st["top_wrong_questions"]
    assert top[0]["number"] == target and top[0]["wrong_students"] == 2 and top[0]["wrong_answers"] == 3
    assert top[0]["rank"] == 1 and all(t["wrong_students"] == 1 for t in top[1:])
    assert len(top) >= 10 and st["rules"]


def test_client_seq_stale_and_offline_retry(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    exam_id = import_publish_open(client, superuser_token_headers, "Đề đồng bộ")
    stu = new_student(client)
    s = client.post(f"{API}/exams/{exam_id}/attempts", headers=stu).json()
    q = flat_questions(s)[0]
    a, b = q["options"][0]["id"], q["options"][1]["id"]
    url = f"{API}/attempts/{s['attempt_id']}/answers"
    assert client.put(url, headers=stu, json={"question_id": q["id"], "option_id": a, "client_seq": 5}).json()["stale"] is False
    r = client.put(url, headers=stu, json={"question_id": q["id"], "option_id": b, "client_seq": 3}).json()
    assert r["stale"] is True and r["option_id"] == a  # phan hoi cu khong ghi de
    r = client.put(url, headers=stu, json={"question_id": q["id"], "option_id": a, "client_seq": 5}).json()
    assert r["stale"] is False  # gui lai (retry) cung thay doi
    r = client.put(url, headers=stu, json={"question_id": q["id"], "option_id": None, "client_seq": 6}).json()
    assert r["option_id"] is None and r["client_seq"] == 6
    again = client.get(f"{API}/attempts/{s['attempt_id']}", headers=stu).json()
    assert again["answer_seq"][q["id"]] == 6 and q["id"] not in again["answers"]


def test_auto_submit_with_fake_clock(client: TestClient, superuser_token_headers: dict[str, str], db: Session) -> None:
    exam_id = import_publish_open(client, superuser_token_headers, "Đề tự thu")
    key = answer_key(client, superuser_token_headers, exam_id)
    stu = new_student(client)
    s = client.post(f"{API}/exams/{exam_id}/attempts", headers=stu).json()
    q = flat_questions(s)[0]
    client.put(f"{API}/attempts/{s['attempt_id']}/answers", headers=stu,
               json={"question_id": q["id"], "option_id": key[q["id"]]["right"]})
    # thoi gian lam bai van la 75 phut
    att = db.get(Attempt, s["attempt_id"])
    db.refresh(att)
    assert round((att.deadline_at - att.started_at).total_seconds()) == 75 * 60
    # app da dong: khong ai goi API; vong lap server chay voi dong ho gia sau han nop
    assert finalize_expired_attempts(db, now=utcnow() + timedelta(minutes=74)) == 0
    assert finalize_expired_attempts(db, now=utcnow() + timedelta(minutes=76)) >= 1
    db.refresh(att)
    assert att.status == "submitted" and att.auto_submitted and att.correct_count == 1
    assert att.submitted_at <= att.deadline_at
    # sua muon / nop lai sau khi tu thu: khong tao ket qua moi
    r = client.put(f"{API}/attempts/{s['attempt_id']}/answers", headers=stu,
                   json={"question_id": q["id"], "option_id": None})
    assert r.status_code == 409
    res = client.post(f"{API}/attempts/{s['attempt_id']}/submit", headers=stu).json()
    assert res["auto_submitted"] is True and res["correct_count"] == 1


def test_dashboard_and_tag_guide(client: TestClient, superuser_token_headers: dict[str, str]) -> None:
    d = client.get(f"{API}/admin/dashboard", headers=superuser_token_headers).json()
    assert d["exam_count"] >= 1 and "recent_exams" in d
    g = client.get(f"{API}/admin/tag-guide", headers=superuser_token_headers).json()
    assert g["student_id"] == SID and any(t["tag"] == f"[{SID}_END_EXAM]" for t in g["tags"])
