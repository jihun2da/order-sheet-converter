# -*- coding: utf-8 -*-
"""주문장 변환 웹앱 (Streamlit)

'작업전' 형식의 주문 엑셀/CSV 파일을 업로드하면, 파일명과 관계없이 컬럼명이
기준(작업전) 파일과 일치할 경우 '작업후' 형식으로 자동 변환해준다.
"""
import io

import pandas as pd
import streamlit as st

from transform import (
    OUTPUT_HEADER,
    REQUIRED_COLUMNS,
    TransformResult,
    transform_dataframe,
    validate_columns,
)

st.set_page_config(page_title="주문장 변환기", page_icon="📦", layout="wide")

st.title("📦 주문장 변환기")
st.write(
    "작업전 형식의 주문 엑셀(또는 CSV) 파일을 업로드하면, 정해진 변환 규칙에 따라 "
    "작업후 형식의 파일을 생성합니다. 파일명은 어떤 이름이든 상관없으며, "
    "**엑셀 안의 컬럼명이 기준 파일과 동일**하면 변환됩니다."
)

with st.expander("변환 규칙 안내 (클릭해서 펼치기)"):
    st.markdown(
        """
- **수령인**: `수령인 주소(전체)`를 공백 기준으로 나눈 3번째 단어를 괄호로 붙입니다.
  예) `K846 김지혜` + `인천 서구 한들로 33 ...` → `K846 김지혜(한들로)`
  단, **주문자명과 수령인 값이 같은 행(본인 주문)** 은 괄호를 붙이지 않고 그대로 둡니다.
- **수령인 휴대전화**: `수령인 휴대전화`가 비어있거나 `010-0000-0000`(플레이스홀더)이면
  `수령인 전화번호` 값을 대신 사용합니다.
- **주문상품명**: `KC`(대소문자 무관) 제거, `*로 시작해서 *로 끝나는 구간`을 `*` 포함하여 삭제한 뒤
  공백 기준 앞/뒤 두 부분으로 나눠 옆 칸에 나눠 담습니다.
  예) `CONKC 블랙홀팬츠*1~4*` → `CON` / `블랙홀팬츠`
- **상품옵션**: `색상=`, `사이즈=` 표시를 지우고 각각 옆 칸에 나눠 담습니다. 사이즈 값에 괄호 설명이
  있으면(`S(3~4세)`, `JL(+3000)` 등) 괄호 부분은 제거합니다 (색상의 괄호는 유지).
  예) `색상=블랙, 사이즈=4` → `블랙` / `4`
- **옵션+판매가**: 원래 값에 `수량`을 곱한 값으로 바꿉니다. 예) `10000 × 3` → `30000`
- 나머지 불필요한 컬럼(수령인 우편번호, 상품옵션 원본, 0504 안심번호 등)은 결과에서 제거하고,
  작업후 형식에 맞게 컬럼 순서를 재배치합니다.
        """
    )

st.subheader("기준 컬럼 (아래 컬럼명이 모두 있어야 변환됩니다)")
st.code(", ".join(REQUIRED_COLUMNS), language=None)

uploaded_files = st.file_uploader(
    "작업전 파일 업로드 (.xlsx, .xls, .csv) — 여러 개 동시 업로드 가능",
    type=["xlsx", "xls", "csv"],
    accept_multiple_files=True,
)
st.caption("여러 파일을 한 번에 올리면 모두 변환한 뒤 하나의 엑셀 파일로 합쳐서 내려받을 수 있습니다.")


def _read_uploaded_file(file) -> pd.DataFrame:
    name = file.name.lower()
    if name.endswith(".csv"):
        raw = file.read()
        for enc in ("utf-8-sig", "cp949", "utf-8"):
            try:
                return pd.read_csv(
                    io.BytesIO(raw), encoding=enc, dtype=str, keep_default_na=False
                )
            except (UnicodeDecodeError, UnicodeError):
                continue
        # 마지막 시도 (오류 무시하지 않고 그대로 노출)
        return pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False)
    else:
        return pd.read_excel(file, dtype=str)


def _build_output_excel(header, rows) -> bytes:
    """중복/빈 헤더를 그대로 유지한 채 엑셀로 저장한다 (작업후 파일과 동일한 헤더 구조)."""
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "변환결과"
    ws.append(header)
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


if uploaded_files:
    st.subheader(f"업로드된 파일 {len(uploaded_files)}개")

    file_infos = []  # {"file": UploadedFile, "df": DataFrame|None, "error": str|None, "missing": list}
    for f in uploaded_files:
        try:
            df = _read_uploaded_file(f)
            df.columns = [str(c).strip() for c in df.columns]
            missing = validate_columns(df.columns)
            file_infos.append({"file": f, "df": df, "error": None, "missing": missing})
        except Exception as e:  # noqa: BLE001
            file_infos.append({"file": f, "df": None, "error": str(e), "missing": []})

    for info in file_infos:
        f = info["file"]
        if info["error"]:
            st.error(f"❌ **{f.name}** — 파일을 읽는 중 오류가 발생했습니다: {info['error']}")
        elif info["missing"]:
            st.error(
                f"❌ **{f.name}** — 다음 필수 컬럼이 없습니다: "
                + ", ".join(info["missing"])
            )
        else:
            st.success(f"✅ **{f.name}** — {len(info['df'])}행 · {len(info['df'].columns)}열, 변환 가능")

    with st.expander("파일별 미리보기 (클릭해서 펼치기)"):
        for info in file_infos:
            if info["df"] is not None:
                st.caption(f"📄 {info['file'].name}")
                st.dataframe(info["df"].head(5), use_container_width=True)

    error_files = [info for info in file_infos if info["error"] or info["missing"]]

    if error_files:
        st.error(
            f"업로드한 {len(uploaded_files)}개 파일 중 {len(error_files)}개 파일에 문제가 있어 "
            "**전체 변환을 진행할 수 없습니다**. 위에서 문제가 있는 파일을 확인하고 다시 업로드해주세요."
        )
    else:
        st.success(f"모든 파일({len(uploaded_files)}개)의 컬럼 확인 완료! 한 번에 변환할 수 있습니다.")

        if st.button("▶ 실행 (전체 변환하기)", type="primary"):
            all_rows = []
            header = OUTPUT_HEADER
            per_file_counts = []
            try:
                for info in file_infos:
                    h, rows = transform_dataframe(info["df"])
                    header = h
                    all_rows.extend(rows)
                    per_file_counts.append((info["file"].name, len(rows)))
            except Exception as e:  # noqa: BLE001
                st.error(f"변환 중 오류가 발생했습니다: {e}")
                st.stop()

            result = TransformResult(header=header, rows=all_rows)
            preview_df = result.to_dataframe()

            st.subheader("변환 결과 미리보기")
            st.caption(
                f"총 {len(all_rows)}행 변환 완료 (파일 {len(uploaded_files)}개 합산: "
                + ", ".join(f"{name} {cnt}행" for name, cnt in per_file_counts)
                + ")"
            )
            st.dataframe(preview_df.head(20), use_container_width=True)

            excel_bytes = _build_output_excel(header, all_rows)
            st.download_button(
                label="⬇ 변환된 엑셀 파일 다운로드 (전체 합본 1개 파일)",
                data=excel_bytes,
                file_name="작업후_변환결과.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
else:
    st.info("먼저 작업전 형식의 파일을 업로드해주세요. (여러 개 동시 업로드 가능)")
