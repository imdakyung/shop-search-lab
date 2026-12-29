"""개선한 검색. (미션 4)

1. 질문에 상품 코드가 있으면 그 상품을 SQL로 바로 찾아 맨 앞에 놓는다.
2. 가격·카테고리 조건은 SQL로 거른다.
3. 남은 상품은 뜻 점수에 글자 점수와 비슷한 말 점수를 섞어 줄 세운다.
4. "~할 수 있는"을 물었는데 설명에 안 된다고 적힌 상품은 점수를 조금 깎는다.
검색하기 전에 "얼마예요?"처럼 상품을 찾는 데 도움이 안 되는 말끝은 뺀다.
"""

import math
import re
from collections import Counter, defaultdict

from search.vector import conn, product_distances
from synonyms import synonym_scores

MIX = 0.4  # 뜻 점수에 글자 점수를 얼마나 섞을지
SYNONYM_MIX = 0.7  # 비슷한 말 점수를 얼마나 섞을지
PENALTY = 0.1  # 물어본 것이 안 된다고 적힌 상품에서 뺄 점수

# '2만 원 이하', '10만 원 넘는', '1만 5천 원 미만', '20,000원 이상' 같은 가격 조건
PRICE = re.compile(
    r"(?:(?P<man>\d*)\s*만\s*)?(?:(?P<chun>\d+)\s*천\s*)?(?P<won>\d[\d,]*)?\s*원\s*"
    r"(?P<word>이하|미만|안쪽|아래|이내|이상|초과|넘는)(?:으로|의|인)?"
)
COMPARE = {"이하": "<=", "안쪽": "<=", "이내": "<=", "아래": "<=", "미만": "<",
           "이상": ">=", "초과": ">", "넘는": ">"}
CODE = re.compile(r"[A-Za-z]{2}-\d{4}")  # CP-1005 같은 상품 코드 모양
# '바지는 얼마예요?', '패딩 있어요?' 처럼 묻는 말끝
TAIL = re.compile(
    r"(?:[은는]\s*)?(?:얼마(?:예요|인가요|죠)|(?<=\s)(?:있어요|있나요|있을까요|팔아요|파나요|찾아요|추천해\s?주세요))(?=[\s?!.]|$)[?!.]*"
)
CAN = re.compile(r"수 있|되는|가능")  # '변기에 버릴 수 있는' 처럼 되는지 묻는 말
CANNOT = re.compile(r"막힙니다|수 없|마세요|피하고|피해 주세요")  # 안 된다고 알리는 말
EXTREME = re.compile(r"(?:가장|제일)\s*(비싼|싼|저렴한)")


def remove_tail(query: str) -> str:
    """묻는 말끝을 뺀다. 남는 말이 없으면 원래 질문을 그대로 쓴다."""
    return " ".join(TAIL.sub(" ", query).split()) or query


def two_letters(text: str) -> set[str]:
    """단어를 두 글자씩 자른다. '패딩을' → {'패딩', '딩을'}. 조사가 달라도 '패딩'이 맞는다."""
    return {word[i:i + 2] for word in text.split() for i in range(len(word) - 1)}


def product_texts() -> dict[str, str]:
    """상품마다 조각을 이어 붙인 글을 돌려준다."""
    texts = defaultdict(str)
    for pid, body in conn.execute("SELECT product_id, body FROM chunks"):
        texts[pid] += " " + body
    return texts


def letter_scores(query: str, texts: dict[str, str]) -> dict[str, float]:
    """상품마다 질문의 두 글자가 얼마나 들어 있는지 0~1로 잰다. 드문 글자일수록 중요하게 본다."""
    pieces = {pid: two_letters(text) for pid, text in texts.items()}
    count = Counter(p for own in pieces.values() for p in own)  # 그 두 글자가 나오는 상품 수
    weight = {p: math.log(1 + len(pieces) / count[p]) for p in two_letters(query) if count[p]}
    total = sum(weight.values()) or 1
    return {pid: sum(w for p, w in weight.items() if p in own) / total for pid, own in pieces.items()}


def forbidden_products(query: str, texts: dict[str, str]) -> set[str]:
    """되는지 묻는 질문이면, 물어본 말이 '안 된다'는 문장에 나오는 상품을 찾는다."""
    if not CAN.search(query):
        return set()
    # 조사와 어미가 달라도 맞도록 앞의 두 글자만 비교한다. (변기에 → 변기)
    words = {word[:2] for word in query.split() if len(word) >= 2} - {"있는", "되는", "가능"}
    found = set()
    for pid, text in texts.items():
        body = re.sub(r"\[[^\]]*\]", "", text)  # 상품 이름이 든 머리말은 뺀다
        warnings = [s for s in re.split(r"(?<=\.)\s+", body) if CANNOT.search(s)]
        if any(word in s for s in warnings for word in words):
            found.add(pid)
    return found


def rank_products(query: str) -> list[str]:
    """모든 상품을 뜻·글자·비슷한 말 점수를 더한 값이 높은 순서로 돌려준다."""
    distances = product_distances(query)
    if not distances:
        return []
    near, far = min(distances.values()), max(distances.values())
    texts = product_texts()
    forbidden = forbidden_products(query, texts)
    letters, synonyms = letter_scores(query, texts), synonym_scores(query, texts)

    def score(pid: str) -> float:
        meaning = (far - distances[pid]) / ((far - near) or 1)  # 가장 가까우면 1, 가장 멀면 0
        penalty = PENALTY if pid in forbidden else 0
        return meaning + MIX * letters[pid] + SYNONYM_MIX * synonyms[pid] - penalty

    return sorted(distances, key=score, reverse=True)


def find_by_code(query: str) -> list[str]:
    """질문에 상품 코드가 있으면 그 상품을 SQL로 바로 찾는다."""
    m = CODE.search(query)
    if not m:
        return []
    return [pid for (pid,) in conn.execute("SELECT id FROM products WHERE sku = ?", (m[0].upper(),))]


def read_price(query: str) -> tuple[str, int] | None:
    """질문에서 가격 조건을 읽어 (비교 기호, 금액)으로 돌려준다. 없으면 None."""
    m = PRICE.search(query)
    if not m or (m["man"] is None and not m["chun"] and not m["won"]):
        return None
    man = 0 if m["man"] is None else int(m["man"] or 1)  # '만 원'은 1만 원
    won = int((m["won"] or "0").replace(",", ""))
    return COMPARE[m["word"]], man * 10000 + int(m["chun"] or 0) * 1000 + won


def allowed_products(query: str, price: tuple[str, int] | None) -> dict[str, int]:
    """조건에 맞는 상품의 {ID: 가격}. 카테고리 이름이 질문에 있으면 그 카테고리만 남긴다."""
    sql, values = "SELECT id, price FROM products WHERE 1 = 1", []
    if price:
        sql += f" AND price {price[0]} ?"
        values.append(price[1])
    categories = [c for (c,) in conn.execute("SELECT DISTINCT category FROM products") if c in query]
    if categories:
        sql += f" AND category IN ({', '.join('?' * len(categories))})"
        values += categories
    return dict(conn.execute(sql, values))


def sort_by_price(ranked: list[str], allowed: dict[str, int], topic: str, word: str) -> list[str]:
    """'가장 비싼 유모차': 이름에 유모차가 들어간 상품만 앞으로 모아 가격순으로 놓는다."""
    names = dict(conn.execute("SELECT id, name FROM products"))
    same = [pid for pid in ranked if any(w in names[pid] for w in topic.split())] or ranked[:3]
    same.sort(key=lambda pid: allowed[pid], reverse=word == "비싼")
    return same + [pid for pid in ranked if pid not in same]


def search_by_score(query: str) -> list[str]:
    """조건이 있으면 거른 뒤, 없으면 그대로 점수가 높은 순서로 돌려준다."""
    price, extreme = read_price(query), EXTREME.search(query)
    if not price and not extreme:
        return rank_products(query)
    topic = EXTREME.sub("", PRICE.sub("", query)).strip()  # 조건을 뺀 나머지 말
    allowed = allowed_products(query, price)
    ranked = [pid for pid in rank_products(topic or query) if pid in allowed]
    if extreme:
        ranked = sort_by_price(ranked, allowed, topic, extreme[1])
    return ranked


def search(query: str, k: int = 5) -> list[str]:
    """상품 코드로 찾은 상품을 맨 앞에, 그 뒤에 점수로 찾은 상품을 놓는다."""
    query = remove_tail(query)
    exact = find_by_code(query)
    return (exact + [pid for pid in search_by_score(query) if pid not in exact])[:k]
