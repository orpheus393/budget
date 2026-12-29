"""결제대행사 카드 영수증(나이스·KCP·이지페이) 파서와 취소 반영 회귀 테스트."""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import email_parser
import localdb

NICE = ("결제 정보 상품명 샌드위치햄 결제일시 2026-12-22 23:26:10 결제수단 신용카드(KB국민) "
        "승인번호 30038001 주문번호 R_1 안심결제 수수료 0 원 결제금액 17,720 원 (일시불) "
        "상점 정보 상점명 쿠팡(주) 사업자등록번호 1")
NICE_PART = ("결제 정보 상품명 샌드위치햄 결제일시 2026-12-22 23:26:10 취소요청일시 2026-12-24 10:00:00 "
             "결제수단 신용카드 취소(KB국민) 승인번호 30038001 주문번호 R_1 안심결제 수수료 0 원 "
             "취소금액 5,100 원 (일시불) 결제 금액 17,720 원 (일시불) 부분 취소 금액 5,100 원 "
             "잔여 결제 금액 12,620 원 상점 정보 상점명 쿠팡(주) 사업자등록번호 1")
KCP = ("결제일시 2026년 12월 27일 22시 42분 결제금액 17,800 원 카드종류 국민카드 승인번호 30038002 "
       "할부기간 일시불 구매상점명 쿠팡(쿠페이) 주문상품명 우유 12개 사이트주소 coupang.com")
KCP_PART = ("결제일시 2026년 11월 16일 11시 33분 취소요청일시 2026년 12월 07일 11시 02분 "
            "결제금액 44,610 원 부분취소금액 22,950 원 취소가능금액 21,660 원 카드종류 국민카드 "
            "승인번호 30038003 구매상점명 쿠팡(쿠페이) 주문상품명 커피 사이트주소 coupang.com")
EASY = ("상품명 치즈 결제일시 2026/12/26 16:40 결제수단 신용카드 승인번호 30038004 결제기관 국민 "
        "상품금액 4,525원 할부개월 0 상점정보 상점 바로가기 상호 쿠팡(주) 사이트 주소 www")
EASY_OLD_CANCEL = ("상품명 티셔츠 취소일시 2026년 05월 27일 11시 14분 결제수단 신용카드 승인번호 30038005 "
                   "결제기관 국민 상품금액 12,800원 할부개월 일시불 취소금액 5,000원 기 취소금액 800원 "
                   "상점정보 상점 바로가기 상호 쿠팡(주) 사이트 주소 www")


def _p(source, subject, body):
    r = email_parser.parse_pg_receipt(source, subject, body)
    return r["날짜"], r["금액"], r["남은금액"], r["취소"], r["승인번호"]


def test_parse_receipts():
    # '안심결제 수수료 0 원'을 금액으로 읽어 전부 버려지던 메일
    assert _p("나이스정보통신", "결제하신 내역", NICE) == ("2026-12-22", 17720, 17720, False, "30038001")
    assert _p("나이스정보통신", "취소하신 내역", NICE_PART) == ("2026-12-22", 17720, 12620, True, "30038001")
    assert _p("NHN KCP", "결제 내역", KCP) == ("2026-12-27", 17800, 17800, False, "30038002")
    assert _p("NHN KCP", "결제부분취소 내역", KCP_PART) == ("2026-11-16", 44610, 21660, True, "30038003")
    assert _p("이지페이", "결제하신 내역", EASY) == ("2026-12-26", 4525, 4525, False, "30038004")
    assert _p("이지페이", "취소하신 내역", EASY_OLD_CANCEL) == ("2026-05-27", 12800, 7000, True, "30038005")
    assert email_parser.parse_pg_receipt("NHN KCP", "안내", "점검 안내입니다") is None


def _tx(source, subject, body):
    return email_parser.pg_receipt_to_transaction(
        email_parser.parse_pg_receipt(source, subject, body), source)


def test_statement_cards_are_skipped():
    assert _tx("NHN KCP", "결제 내역", KCP.replace("국민카드", "현대카드")) is None
    tx = _tx("NHN KCP", "결제 내역", KCP)
    assert (tx["출처"], tx["내역"], tx["카테고리"]) == ("KB카드", "쿠팡(쿠페이) - 우유 12개", "쇼핑")


def _rows(wb):
    return [(r[0], r[4]) for r in wb.worksheet("거래내역").get_all_values()[1:]]


def test_save_and_cancel(tmp_path, monkeypatch):
    wb = localdb.open_workbook(str(tmp_path / "b.db"))
    wb.add_worksheet("거래내역", rows=10, cols=10).append_row(
        ["날짜", "시간", "출처", "유형", "금액", "내역", "카테고리", "원문", "잔액", "입력경로"])
    monkeypatch.setattr(email_parser, "_open_workbook_backend", lambda: wb)
    pay = _tx("나이스정보통신", "결제하신 내역", NICE)
    kcp = _tx("NHN KCP", "결제 내역", KCP)
    part = _tx("나이스정보통신", "취소하신 내역", NICE_PART)
    full = {**kcp, "취소": True, "남은금액": 0}

    assert email_parser.save_to_sheets([pay, kcp]) == 2
    assert email_parser.save_to_sheets([part]) == 0
    assert _rows(wb) == [("2026-12-22", "12620"), ("2026-12-27", "17800")]
    # 같은 메일을 다시 읽어도 금액이 되돌아가거나 늘지 않는다
    assert email_parser.save_to_sheets([pay, kcp, part]) == 0
    assert _rows(wb) == [("2026-12-22", "12620"), ("2026-12-27", "17800")]
    # 전액취소는 지출에서 빠진다. 결제·취소가 한 번에 와도 같다
    email_parser.save_to_sheets([full])
    assert _rows(wb) == [("2026-12-22", "12620")]
    email_parser.save_to_sheets([kcp, full])
    assert _rows(wb) == [("2026-12-22", "12620")]
