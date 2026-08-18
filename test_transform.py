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
    """실제 작업전.csv 를 변환한 결과가 작업후.csv 안에 (부분집합으로) 정확히
    존재하는지 3163건 전수 비교한다. 작업후.csv 는 작업전.csv 의 변환 결과를
    포함하는 더 큰 누적 이력 파일이므로, 멀티셋(Counter) 매칭으로 검증한다."""
    df = pd.read_csv("/tmp/work/before.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    header, rows = transform_dataframe(df)
    assert len(header) == 17
    assert len(rows) == len(df)

    after_df = pd.read_csv("/tmp/work/after.csv", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    after_counter = Counter(tuple(r) for r in after_df.itertuples(index=False, name=None))

    ok = 0
    fail_examples = []
    for r in rows:
        # 숫자 셀은 문자열로 맞춰서 비교 (엑셀/csv 로 저장 시 형태를 통일)
        key = tuple(str(x) if not isinstance(x, str) else x for x in r)
        if after_counter.get(key, 0) > 0:
            after_counter[key] -= 1
            ok += 1
        else:
            fail_examples.append(r)

    print(f"\n전수 비교: 총 {len(rows)}행 중 {ok}행 일치, {len(fail_examples)}행 불일치")
    for r in fail_examples[:10]:
        print("MISMATCH:", r)
    assert ok == len(rows), f"{len(fail_examples)}건이 작업후.csv 와 일치하지 않습니다"


if __name__ == "__main__":
    test_unit_cases()
    test_real_file_matches_reference()
    print("\n=== 모든 테스트 통과 ===")
