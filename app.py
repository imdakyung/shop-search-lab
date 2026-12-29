"""상품 검색 챗봇 웹사이트의 뼈대.

실행: python -m streamlit run app.py

왼쪽에서 고른 검색 방식으로 상품을 찾고, answer.py의 answer()가 그 상품만 보고 쓴 답을 보여 준다.
"""

import csv
from pathlib import Path

import streamlit as st

from answer import answer

ROOT = Path(__file__).resolve().parent

DEFAULT_SEARCH = "my_best"  # 처음에 골라 둘 검색 방식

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


@st.cache_data(show_spinner="상품을 찾아 답을 쓰는 중입니다...")
def cached_answer(search_name: str, question: str) -> tuple[str, list[str]]:
    """같은 질문이면 LLM을 다시 부르지 않고 앞의 답을 쓴다."""
    return answer(search_name, question)


st.set_page_config(page_title="상품 검색 챗봇", page_icon="🛍️")
st.title("🛍️ 상품 검색 챗봇")

names = sorted(p.stem for p in (ROOT / "search").glob("*.py") if p.stem != "__init__")
search_name = st.sidebar.selectbox("검색 방식", names, index=names.index(DEFAULT_SEARCH), format_func=lambda n: SEARCH_LABELS.get(n, n))

question = st.text_input("무엇을 찾으세요?", placeholder="예: 여름에 입기 시원한 바지")

if question.strip():
    try:
        text, found = cached_answer(search_name, question.strip())
    except Exception as e:  # LLM 로그인·시간 초과 등으로 답을 못 받은 경우
        reason = getattr(e, "stdout", "") or getattr(e, "stderr", "") or e
        st.error(f"답을 받지 못했습니다: {reason}")
        st.stop()

    st.subheader("AI 답변")
    st.write(text)

    st.subheader("참고한 상품")
    if found:
        show_products(found)
    else:
        st.write("찾은 상품이 없습니다.")
