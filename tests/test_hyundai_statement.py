"""현대카드 이메일 명세서(JS 배열) 파서 + 결제 메일 유형 판정 회귀 테스트."""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import email_parser


def _row(date, who, merchant, used, months, nth, principal):
    return (f"arUseDesc[loop++] = new UseDesc(loop, '{date}','{who}', "
            f"gf_Convert2ByteChar2('X3 Edition2'),gf_Convert2ByteChar2('{merchant}'),"
            f"'{used}','{months}','{nth}','{principal}','0','0','','0','123456789', 'N','210113');")


ROWS = [
    _row("261018", "본인", "토스페이먼츠-(주)가게", "499,400", 3, 2, "166,400"),
    _row("261104", "본인", "식당", "8,500", 0, 0, "8,415"),
    _row("261104", "가족", "KCP-Apple", "11,000", 0, 0, "10,890"),
    _row("261104", "가족", "KCP-Apple", "11,000", 0, 0, "10,890"),
    _row("261107", "본인", "맛나제과", "16,300", 0, 0, "-163"),
    _row("261107", "본인", "온누리상품권사용(청구할인)", "0", 0, 0, "0"),
    _row("", "", "본인소계3건", "0", 0, 0, "196,432"),
]
TOTAL = _row("", "", "총합계5건", "0", 0, 0, "196,432")


def test_parses_billed_amounts():
    txs = email_parser.parse_hyundai_statement_html("\n".join(ROWS + [TOTAL]))
    assert [(t["날짜"], t["유형"], t["금액"], t["내역"]) for t in txs] == [
        ("2026-10-18", "출금", 166400, "토스페이먼츠-(주)가게 (할부 2/3)"),
        ("2026-11-04", "출금", 8415, "식당"),
        ("2026-11-04", "출금", 10890, "KCP-Apple"),
        ("2026-11-04", "출금", 10890, "KCP-Apple (2번째)"),
        ("2026-11-07", "입금", 163, "맛나제과"),
    ]
    assert txs[-1]["카테고리"] == "환불/캐시백"  # 할인은 수입이 아니다
    assert {t["출처"] for t in txs} == {"현대카드"}


def test_total_mismatch_returns_nothing():
    """포맷이 바뀌어 일부만 읽히면 틀린 금액을 넣지 않는다."""
    assert email_parser.parse_hyundai_statement_html("\n".join(ROWS[1:] + [TOTAL])) == []
    assert email_parser.parse_hyundai_statement_html("\n".join(ROWS)) == []


def test_payment_mail_footer_is_not_income():
    """정상 결제 메일 하단의 '취소/환불 문의' 안내 때문에 34건이 수입이 됐다."""
    body = "주문금액 65,900 원\n상품의 배송/반품/교환/취소/환불 문의는 판매자에게"
    f = email_parser.parse_transaction_type
    assert f("[네이버페이] 구매를 확정 부탁드립니다.\n" + body, "네이버페이") == "출금"
    assert f("가게에서 결제한 내역이 도착했어요.\n" + body, "토스페이먼츠") == "출금"
    assert f("[네이버페이] 주문이 취소되었습니다.\n" + body, "네이버페이") == "입금"


def test_dedup_key_ignores_spaces():
    k = email_parser._dedup_key
    assert k("2026-06-03", "현대카드", "10989", "KCP - Apple") == \
        k("2026-06-03", "현대카드", 10989, "KCP-Apple")
