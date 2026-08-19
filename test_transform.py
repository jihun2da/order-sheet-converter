# -*- coding: utf-8 -*-
"""transform.py 검증 스크립트.

python3 test_transform.py 로 실행.
"""
import re
from collections import Counter

import pandas as pd

from transform import (
    build_recipient,
    clean_item_name,
    compute_total_sale_price,
    extract_addr_keyword,
    parse_option,
    pick_phone,
    transform_dataframe,
    validate_columns,
)


def check(desc, got, expected):
    status = "OK" if got == expected else "FAIL"
    print(f"[{status}] {desc}: got={got!r} expected={expected!r}")
    assert got == expected, f"{desc} FAILED: got={got!r} expected={expected!r}"


def test_unit_cases():
    # 수령인 + 주소 키워드
    check(
        "recipient basic",
        build_recipient("K846 김지혜", "인천 서구 한들로 33 검암역로열파크씨티푸르지오1단지 110동 1901호"),
        "K846 김지혜(한들로)",
    )
    check(
        "recipient number word",
        build_recipient("정혜민", "세종특별자치시 대평1길 27 해들마을1단지 106동 1202호"),
        "정혜민(27)",
    )
    check("addr keyword", extract_addr_keyword("경기 수원시 권선구 세화로168번길 15 센트라우스 104동 101호"), "권선구")

    # 주문자명(B열)과 수령인(C열)이 같은 행(본인 주문)은 괄호를 붙이지 않는다
    check(
        "recipient same as orderer -> no paren",
        build_recipient(
            "K846 김지혜",
            "인천 서구 한들로 33 검암역로열파크씨티푸르지오1단지 110동 1901호",
            orderer_name="K846 김지혜",
        ),
        "K846 김지혜",
    )
    check(
        "recipient differs from orderer -> paren kept",
        build_recipient(
            "이소라",
            "경북 영천시 망정1길 171 한신THE휴영천퍼스트 112동2102호",
            orderer_name="C447 이슬기",
        ),
        "이소라(망정1길)",
    )
    check(
        "recipient same after stripping whitespace -> no paren",
        build_recipient(
            " K846 김지혜 ",
            "인천 서구 한들로 33 검암역로열파크씨티푸르지오1단지 110동 1901호",
            orderer_name="K846 김지혜",
        ),
        "K846 김지혜",
    )

    # 상품명 분리
    check("item split basic", clean_item_name("CONKC 블랙홀팬츠*1~4*"), ("CON", "블랙홀팬츠"))
    check(
        "item split long",
        clean_item_name("디그린KC 카모캡*ONESIZE(둘레54기준)*"),
        ("디그린", "카모캡"),
    )
    check(
        "item split multi star",
        clean_item_name("오누KC 동글주름바지*오누KC 동글주름바지*BABY(12M)~XL*"),
        ("오누", "동글주름바지"),
    )
    check("item split no star", clean_item_name("직배KC 직배택배비"), ("직배", "직배택배비"))
    check("item split lower kc", clean_item_name("위탁kc 위탁택배비"), ("위탁", "위탁택배비"))
    check(
        "item split bracket no kc",
        clean_item_name("[ss착한사은품] 발치수자"),
        ("[ss착한사은품]", "발치수자"),
    )

    # 옵션 분리 (사이즈의 괄호 설명은 제거, 색상의 괄호는 유지)
    check("option basic", parse_option("색상=블랙, 사이즈=4"), ("블랙", "4"))
    check("option plus price strips size paren", parse_option("색상=데님, 사이즈=JL(+3000)"), ("데님", "JL"))
    check("option age paren stripped", parse_option("색상=보라, 사이즈=S(3~4세)"), ("보라", "S"))
    check("option color paren kept", parse_option("색상=아이보리(Ivory), 사이즈=Free"), ("아이보리(Ivory)", "Free"))
    check("option empty", parse_option(""), ("", ""))

    # 전화번호 우선순위: D열 우선, 플레이스홀더면 E열
    check("phone prefers mobile", pick_phone("010-1234-5678", "02-111-2222"), "010-1234-5678")
    check("phone falls back on placeholder", pick_phone("010-0000-0000", "0502-2898-4394"), "0502-2898-4394")
    check("phone falls back on empty", pick_phone("", "02-111-2222"), "02-111-2222")

    # 가격 계산
    check("price mul", compute_total_sale_price("9000", "2"), 18000)
    check("price mul float", compute_total_sale_price(9000, 1), 9000)
    check("price mul string comma", compute_total_sale_price("1,000", "3"), 3000)

    # 컬럼 검증
    check("validate ok", validate_columns(["주문자ID", "주문자명", "수령인", "수령인 휴대전화", "수령인 전화번호", "수령인 주소(전체)", "주문상품명", "상품옵션", "수량", "모델명", "옵션+판매가", "공급원가", "옵션추가 가격", "배송메시지"]), [])
    missing = validate_columns(["주문자ID"])
    assert len(missing) > 0
    print("[OK] validate missing detects missing columns:", missing)


def test_real_file_matches_reference():
    """실제 작업전.csv 를 변환한 결과를 검증한다.

    - 주문자명(B) != 수령인(C) 인 행: 작업후.csv 안에 (부분집합으로) 정확히 존재해야
      한다 (기존과 동일한 규칙이므로 100% 일치해야 함).
    - 주문자명(B) == 수령인(C) 인 행(본인 주문): 괄호가 붙지 않은 새 규칙이 적용되므로
      작업후.csv(과거 규칙 기준)와는 다를 수 있다 - 대신 수령인 값에 괄호가 없는지,
      즉 정확히 B열 값 그대로인지 별도로 검증한다.
    """
    df = pd.read_csv("/tmp/work/before.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    header, rows = transform_dataframe(df)
    assert len(header) == 17
    assert len(rows) == len(df)

    after_df = pd.read_csv("/tmp/work/after.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    after_counter = Counter(tuple(r) for r in after_df.itertuples(index=False, name=None))

    same_rows = [
        (src, out) for src, out in zip(df.to_dict("records"), rows)
        if str(src["주문자명"]).strip() == str(src["수령인"]).strip()
    ]
    diff_rows = [
        (src, out) for src, out in zip(df.to_dict("records"), rows)
        if str(src["주문자명"]).strip() != str(src["수령인"]).strip()
    ]
    print(f"\n본인 주문(B==C) 행: {len(same_rows)}건, 대리 수령(B!=C) 행: {len(diff_rows)}건")

    # 1) B != C 행은 작업후.csv 와 100% 일치해야 한다 (기존 규칙 그대로)
    ok = 0
    fail_examples = []
    for _, r in diff_rows:
        key = tuple(str(x) if not isinstance(x, str) else x for x in r)
        if after_counter.get(key, 0) > 0:
            after_counter[key] -= 1
            ok += 1
        else:
            fail_examples.append(r)
    print(f"대리 수령 행 비교: {ok}/{len(diff_rows)}행 일치")
    for r in fail_examples[:10]:
        print("MISMATCH:", r)
    assert ok == len(diff_rows), f"{len(fail_examples)}건이 작업후.csv 와 일치하지 않습니다"

    # 2) B == C 행은 괄호 없이 B열(=C열) 값 그대로여야 한다
    paren_fail = []
    for src, r in same_rows:
        expected = str(src["주문자명"]).strip()
        if r[2] != expected:
            paren_fail.append((src["주문자명"], src["수령인"], r[2]))
    print(f"본인 주문 행 괄호 미포함 검증: {len(same_rows) - len(paren_fail)}/{len(same_rows)}건 통과")
    for f in paren_fail[:10]:
        print("PAREN MISMATCH:", f)
    assert not paren_fail, f"{len(paren_fail)}건이 괄호 없이 나오지 않았습니다"


if __name__ == "__main__":
    test_unit_cases()
    test_real_file_matches_reference()
    print("\n=== 모든 테스트 통과 ===")
