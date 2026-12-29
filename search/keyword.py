"""글자로 찾기: 질문의 단어가 그대로 들어 있는 조각을 SQL LIKE로 찾는다. (미션 2)"""

from db.connect import connect

conn = connect()


def search(query: str, k: int = 5) -> list[str]:
    """맞은 단어의 글자 수가 많은 상품부터 돌려준다. ('수' 같은 짧은 단어는 덜 중요하게)"""
    words = query.split()
    if not words:
        return []
    # 상품 코드는 조각에 없으므로 products 표의 sku 를 붙여서 함께 찾는다
    score = " + ".join("(p.sku || ' ' || c.body LIKE ?) * ?" for _ in words)
    values = [v for w in words for v in (f"%{w}%", len(w))]
    rows = conn.execute(
        f"""SELECT c.product_id, max({score}) AS score
            FROM chunks c JOIN products p ON p.id = c.product_id
            GROUP BY c.product_id HAVING score > 0
            ORDER BY score DESC, c.product_id LIMIT ?""",
        values + [k],
    )
    return [pid for pid, _ in rows]
