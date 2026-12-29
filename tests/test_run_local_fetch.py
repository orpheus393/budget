"""로컬 수집 러너 — 거른 날 만회 범위, 오래 빈 출처 점검."""

import json
import os
import sqlite3
import sys
from datetime import date, datetime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import run_local_fetch as rlf


def test_catch_up_covers_skipped_days():
    now = datetime(2026, 11, 16, 9, 0)
    assert rlf.catch_up_hours([(datetime(2026, 11, 15, 9), "완료!")], now) == 27
    # 11-14·15 PC 꺼짐 → 13일 성공분부터
    assert rlf.catch_up_hours([(datetime(2026, 11, 13, 9), "완료!")], now) == 75
    # 실패한 실행은 성공으로 치지 않는다
    assert rlf.catch_up_hours([(datetime(2026, 11, 15, 9), "Traceback"),
                               (datetime(2026, 11, 13, 9), "완료!")], now) == 75
    assert rlf.catch_up_hours([], now) == 26
    assert rlf.catch_up_hours([(datetime(2026, 1, 1), "완료!")], now) == 720


def _db(tmp_path):
    p = str(tmp_path / "b.db")
    con = sqlite3.connect(p)
    con.execute("CREATE TABLE worksheets (name TEXT PRIMARY KEY, data TEXT NOT NULL)")
    rows = [["날짜", "시간", "출처"], ["2026-05-31", "", "카카오뱅크"],
            ["2026-12-03", "", "현대카드"], ["2026-06-03", "", "현대카드"]]
    con.execute("INSERT INTO worksheets VALUES ('거래내역', ?)", (json.dumps(rows),))
    con.commit()
    con.close()
    return p


def test_find_stale_sources(tmp_path):
    assert rlf.find_stale_sources(_db(tmp_path), date(2026, 12, 29)) == [
        ("카카오뱅크", "2026-05-31")]


def test_stale_alert_once_a_week(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(rlf, "_toast", lambda *a: sent.append(a) or True)
    monkeypatch.setattr(rlf, "_mail", lambda *a: True)
    env = {"DB_PATH": _db(tmp_path)}
    first = rlf.notify_stale([], env)
    assert "카카오뱅크" in first and len(sent) == 1
    assert rlf.notify_stale([(datetime.now(), first)], env) == ""
    assert len(sent) == 1
