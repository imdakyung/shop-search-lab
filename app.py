"""상품 검색 챗봇 웹사이트의 뼈대.

실행: python -m streamlit run app.py

처음에는 무작위로 고른 상품만 보여 준다. 여러분이 할 일은 두 가지다.
1. 왼쪽에서 내가 만든 검색 방식(미션 3, 미션 4)을 고른다.
2. 아래 [미션 5] 자리에서 answer.py의 answer()를 불러 AI 답을 보여 준다.
"""

import csv
import importlib
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent

# 화면에 보여 줄 검색 방식 이름. 여기에 없는 파일은 파일 이름이 그대로 나온다.
SEARCH_LABELS = {
    "random_baseline": "무작위 (비교용)",
    "keyword": "글자로 찾기 (미션 2)",
    "vector": "뜻으로 찾기 (미션 3)",
    "my_best": "개선한 검색 (미션 4)",
}

with open(ROOT / "data" / "products.csv", encoding="utf-8") as f:
    PRODUCTS = {row["id"]: row for row in csv.DictReader(f)}


def show_products(product_ids: list[str]) -> None:
    """찾은 상품을 카드로 나란히 보여 준다."""
    for column, pid in zip(st.columns(len(product_ids)), product_ids):
        product = PRODUCTS[pid]
        with column.container(border=True):
            st.caption(f"{pid} · {product['category']}")
            st.markdown(f"**{product['name']}**")
            st.write(f"{int(product['price']):,}원")


st.set_page_config(page_title="상품 검색 챗봇", page_icon="🛍️")
st.title("🛍️ 상품 검색 챗봇")

names = sorted(p.stem for p in (ROOT / "search").glob("*.py") if p.stem != "__init__")
search_name = st.sidebar.selectbox("검색 방식", names, format_func=lambda n: SEARCH_LABELS.get(n, n))

question = st.text_input("무엇을 찾으세요?", placeholder="예: 여름에 입기 시원한 바지")

if question:
    search = importlib.import_module(f"search.{search_name}").search
    found = list(dict.fromkeys(search(question, k=12)))[:3]

    st.subheader("AI 답변")
    # [미션 5] answer.py의 answer(search_name, question)를 불러 답을 보여 준다.
    st.info("아직 AI를 연결하지 않았습니다. 미션 5에서 이 자리에 답이 나오게 만드세요.")

    st.subheader("참고한 상품")
    show_products(found)
