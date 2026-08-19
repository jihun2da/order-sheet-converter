# -*- coding: utf-8 -*-
"""
주문장 변환 핵심 로직

'작업전' 형식의 엑셀/CSV 데이터를 '작업후' 형식으로 변환한다.
컬럼 위치가 아니라 '컬럼명'을 기준으로 데이터를 찾기 때문에,
업로드되는 파일의 파일명이나 컬럼 순서가 달라도 컬럼명만 동일하면 동작한다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

import pandas as pd

# ---------------------------------------------------------------------------
# 기준(작업전) 컬럼 정의
# ---------------------------------------------------------------------------

# 실제 변환 로직에서 사용하는 컬럼들 (필수)
COL_ORDERER_ID = "주문자ID"
COL_ORDERER_NAME = "주문자명"
COL_RECIPIENT = "수령인"
COL_RECIPIENT_PHONE = "수령인 휴대전화"
COL_RECIPIENT_ADDR = "수령인 주소(전체)"
COL_ITEM_NAME = "주문상품명"
COL_ITEM_OPTION = "상품옵션"
COL_QTY = "수량"
COL_MODEL = "모델명"
COL_SALE_PRICE = "옵션+판매가"
COL_SUPPLY_PRICE = "공급원가"
COL_OPTION_EXTRA_PRICE = "옵션추가 가격"
COL_DELIVERY_MSG = "배송메시지"

# 위 컬럼들 외에 '작업전' 원본 파일에 존재하지만 변환에는 사용하지 않는 컬럼들
# (컬럼 검증 시에는 필수 컬럼만 확인한다 - 아래 REQUIRED_COLUMNS 참고)
COL_RECIPIENT_TEL = "수령인 전화번호"
COL_SAFE_NUMBER = "0504 안심번호"
COL_ZIPCODE = "수령인 우편번호"
COL_ITEM_NAME_BASE = "주문상품명(기본)"
COL_RECIPIENT_TEL_USED = COL_RECIPIENT_TEL  # 아래 참고

# 수령인 휴대전화(D열) 값이 아래 플레이스홀더인 경우, 실제 연락 가능한 번호인
# 수령인 전화번호(E열) 값을 대신 사용한다. (원본 데이터 상 D열이 비어있을 때
# '010-0000-0000' 으로 채워지는 경우가 있어 이를 감지해 대체한다.)
PLACEHOLDER_PHONE = "010-0000-0000"

# 변환에 실제로 필요한(=반드시 있어야 하는) 컬럼 목록
REQUIRED_COLUMNS: List[str] = [
    COL_ORDERER_ID,
    COL_ORDERER_NAME,
    COL_RECIPIENT,
    COL_RECIPIENT_PHONE,
    COL_RECIPIENT_TEL,
    COL_RECIPIENT_ADDR,
    COL_ITEM_NAME,
    COL_ITEM_OPTION,
    COL_QTY,
    COL_MODEL,
    COL_SALE_PRICE,
    COL_SUPPLY_PRICE,
    COL_OPTION_EXTRA_PRICE,
    COL_DELIVERY_MSG,
]

# 결과(작업후) 파일의 헤더. '작업후' 참고 파일과 동일하게 주문자ID / 배송메시지가
# 두 번씩 들어간다 (원본 템플릿 구조를 그대로 따름).
OUTPUT_HEADER: List[str] = [
    "주문자ID",
    "주문자명",
    "수령인",
    "수령인 휴대전화",
    "수령인 주소(전체)",
    "주문자ID",
    "배송메시지",
    "주문상품명",
    "",
    "",
    "",
    "수량",
    "모델명",
    "옵션+판매가",
    "공급원가",
    "옵션추가 가격",
    "배송메시지",
]


def validate_columns(columns) -> List[str]:
    """업로드된 파일의 컬럼명 목록을 받아 누락된 필수 컬럼 목록을 반환한다.
    빈 리스트가 반환되면 변환 가능."""
    existing = set(str(c).strip() for c in columns)
    missing = [c for c in REQUIRED_COLUMNS if c not in existing]
    return missing


_STAR_RE = re.compile(r"\*.*\*")
_OPTION_RE = re.compile(r"^\s*색상\s*=\s*(.*?)\s*,\s*사이즈\s*=\s*(.*)\s*$")
_WS_RE = re.compile(r"\s+")
_PAREN_RE = re.compile(r"\(.*?\)")


def pick_phone(mobile: Optional[str], tel: Optional[str]) -> str:
    """수령인 휴대전화(D열)를 우선 사용하되, 값이 비어있거나 플레이스홀더
    ('010-0000-0000')인 경우 수령인 전화번호(E열)를 대신 사용한다."""
    m = "" if mobile is None else str(mobile).strip()
    if m and m != PLACEHOLDER_PHONE:
        return m
    t = "" if tel is None else str(tel).strip()
    return t if t else m


def clean_item_name(raw: Optional[str]) -> Tuple[str, str]:
    """I열(주문상품명) 값을 변환한다.

    규칙:
    1. 'KC' (대소문자 무관) 단어 제거
    2. '*' 로 시작해서 '*' 로 끝나는 구간을 '*' 기호 포함하여 삭제
    3. 남은 문자열을 공백(첫 번째 공백) 기준으로 앞/뒤 두 부분으로 분리

    예) 'CONKC 블랙홀팬츠*1~4*' -> ('CON', '블랙홀팬츠')
    """
    if raw is None:
        return "", ""
    s = str(raw)
    s = s.replace("KC", "").replace("kc", "").replace("Kc", "").replace("kC", "")
    s = _STAR_RE.sub("", s)
    s = s.strip()
    if not s:
        return "", ""
    parts = s.split(" ", 1)
    if len(parts) == 1:
        return parts[0], ""
    return parts[0].strip(), parts[1].strip()


def parse_option(raw: Optional[str]) -> Tuple[str, str]:
    """K열(상품옵션) 값을 '색상', '사이즈' 로 분리한다.

    예) '색상=블랙, 사이즈=4' -> ('블랙', '4')
    사이즈 값에 괄호 설명이 붙어있는 경우 (예: 'S(3~4세)', '15(+2000)') 괄호 부분은
    제거하고 앞부분만 사용한다 (색상 값은 괄호를 그대로 유지한다).
    값이 비어있거나 형식이 다르면 가능한 부분만 채우고 나머지는 빈 문자열로 둔다.
    """
    if raw is None:
        return "", ""
    s = str(raw).strip()
    if not s:
        return "", ""
    m = _OPTION_RE.match(s)
    if m:
        color = m.group(1).strip()
        size = m.group(2).strip()
        size = _PAREN_RE.sub("", size).strip()
        return color, size
    # 형식이 다른 경우: 색상=, 사이즈= 표시만 제거하고 원본을 색상 칸에 둔다.
    fallback = s.replace("색상=", "").replace("사이즈=", "")
    return fallback.strip(), ""


def extract_addr_keyword(address: Optional[str]) -> str:
    """G열(수령인 주소(전체))에서 '두 번째 띄어쓰기 다음, 세 번째 띄어쓰기 이전' 단어,
    즉 공백으로 나눈 3번째 단어(0-base index 2)를 반환한다.

    예) '인천 서구 한들로 33 검암역로열파크씨티푸르지오1단지 110동 1901호' -> '한들로'
    """
    if address is None:
        return ""
    words = [w for w in _WS_RE.split(str(address).strip()) if w]
    if len(words) >= 3:
        return words[2]
    return ""


def build_recipient(
    name: Optional[str], address: Optional[str], orderer_name: Optional[str] = None
) -> str:
    """C열(수령인) 값 뒤에 '(주소 키워드)' 를 붙인다.

    단, B열(주문자명)과 C열(수령인) 값이 같은 행(=본인이 주문자이자 수령인인 경우)에는
    괄호를 붙이지 않고 C열 값을 그대로 반환한다.
    """
    base = "" if name is None else str(name).strip()
    orderer = "" if orderer_name is None else str(orderer_name).strip()
    if orderer and base and orderer == base:
        return base
    keyword = extract_addr_keyword(address)
    if keyword:
        return f"{base}({keyword})"
    return base


def _to_number(value) -> float:
    """문자열/숫자를 숫자로 변환. 콤마, 공백, None/NaN 처리."""
    if value is None:
        return 0.0
    if isinstance(value, (int, float)):
        if pd.isna(value):
            return 0.0
        return float(value)
    s = str(value).strip().replace(",", "")
    if s == "" or s.lower() == "nan":
        return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def _format_number(n: float):
    """정수면 int로, 아니면 float 그대로 반환 (엑셀에 깔끔하게 출력하기 위함)."""
    if float(n).is_integer():
        return int(n)
    return n


def compute_total_sale_price(sale_price, qty) -> object:
    """N열(옵션+판매가) * L열(수량)."""
    n = _to_number(sale_price)
    q = _to_number(qty)
    return _format_number(n * q)


def _cell(row: pd.Series, col: str):
    v = row.get(col, "")
    if pd.isna(v):
        return ""
    return v


def transform_dataframe(df: pd.DataFrame) -> Tuple[List[str], List[list]]:
    """작업전 DataFrame을 받아 (헤더, 데이터행 리스트) 를 반환한다."""
    # 컬럼명 앞뒤 공백 제거 (업로드 파일마다 미묘하게 다를 수 있으므로)
    df = df.rename(columns=lambda c: str(c).strip())

    missing = validate_columns(df.columns)
    if missing:
        raise ValueError(
            "다음 필수 컬럼이 없습니다: " + ", ".join(missing)
        )

    rows: List[list] = []
    for _, row in df.iterrows():
        orderer_id = _cell(row, COL_ORDERER_ID)
        orderer_name = _cell(row, COL_ORDERER_NAME)
        recipient_raw = _cell(row, COL_RECIPIENT)
        recipient_mobile = _cell(row, COL_RECIPIENT_PHONE)
        recipient_tel = _cell(row, COL_RECIPIENT_TEL)
        recipient_phone = pick_phone(recipient_mobile, recipient_tel)
        address = _cell(row, COL_RECIPIENT_ADDR)
        delivery_msg = _cell(row, COL_DELIVERY_MSG)
        item_name_raw = _cell(row, COL_ITEM_NAME)
        item_option_raw = _cell(row, COL_ITEM_OPTION)
        qty = _cell(row, COL_QTY)
        model = _cell(row, COL_MODEL)
        sale_price = _cell(row, COL_SALE_PRICE)
        supply_price = _cell(row, COL_SUPPLY_PRICE)
        option_extra_price = _cell(row, COL_OPTION_EXTRA_PRICE)

        recipient = build_recipient(recipient_raw, address, orderer_name)
        item_part1, item_part2 = clean_item_name(item_name_raw)
        color, size = parse_option(item_option_raw)
        total_sale_price = compute_total_sale_price(sale_price, qty)

        out_row = [
            orderer_id,          # 주문자ID
            orderer_name,        # 주문자명
            recipient,           # 수령인
            recipient_phone,     # 수령인 휴대전화
            address,             # 수령인 주소(전체)
            orderer_id,          # 주문자ID (중복)
            delivery_msg,        # 배송메시지
            item_part1,          # 주문상품명 앞부분
            item_part2,          # 주문상품명 뒷부분
            color,               # 색상
            size,                # 사이즈
            qty,                 # 수량
            model,               # 모델명
            total_sale_price,    # 옵션+판매가 (N*L)
            supply_price,        # 공급원가
            option_extra_price,  # 옵션추가 가격
            delivery_msg,        # 배송메시지 (중복)
        ]
        rows.append(out_row)

    return OUTPUT_HEADER, rows


@dataclass
class TransformResult:
    header: List[str]
    rows: List[list]

    def to_dataframe(self) -> pd.DataFrame:
        # 헤더에 빈 문자열/중복이 있으므로 컬럼명을 유일하게 만들어 DataFrame을 구성한다.
        seen = {}
        unique_header = []
        for h in self.header:
            key = h if h != "" else "__blank__"
            if key in seen:
                seen[key] += 1
                unique_header.append(f"{h}__{seen[key]}")
            else:
                seen[key] = 0
                unique_header.append(h)
        return pd.DataFrame(self.rows, columns=unique_header)
