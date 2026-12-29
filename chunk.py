"""상세 페이지를 LLM에게 보내 검색용 조각으로 자른다. (미션 1)

사용법: python chunk.py
결과:   data/chunks.json  (FAKE_LLM=1 이면 data/chunks.fake.json)

1. 상품 몇 개씩 묶어 LLM에 보낸다. 묶음 몇 개는 동시에 보낸다.
2. 받은 조각이 원문과 같은지 검사하고, 통과한 상품만 저장한다.
3. 통과하지 못한 상품만 다시 보낸다. 이미 저장된 상품은 다시 보내지 않는다.
"""

import csv
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from llm import ask

DATA = Path(__file__).resolve().parent / "data"
FAKE = os.environ.get("FAKE_LLM") == "1"
OUT = DATA / ("chunks.fake.json" if FAKE else "chunks.json")  # 가짜 결과가 진짜와 섞이지 않게 한다
BATCH = 6      # 한 번에 보낼 상품 수
WORKERS = 4    # 동시에 보낼 묶음 수
TRIES = 3      # 검사에 떨어진 상품을 포함해 최대 몇 번 돌릴지
MAX_LEN = 400  # 조각 하나의 최대 글자 수
SKIP = "배송과 교환"

RULES = f"""아래 상품 상세 페이지들을 검색용 조각으로 잘라라.

규칙:
- 뜻이 한 덩어리인 단위로 나눈다. 한 조각은 머리말을 포함해 {MAX_LEN}자를 넘지 않는다.
- 원문 문장을 바꾸지 말고 그대로 옮긴다. 요약하거나 빠뜨리지 않는다.
- '{SKIP}' 구역은 뺀다. 상품 코드·카테고리·가격 줄과 ## 제목 줄도 옮기지 않는다.
- 조각마다 맨 앞에 그 상품의 [머리말]을 그대로 붙인다.
- 도구를 쓰지 말고, 설명 없이 JSON 배열로만 답한다.

답 형식:
[{{"product_id": "P001", "body": "[린넨 와이드 팬츠 · 의류 · 39,000원] 원문 문장"}}]"""


def load_products() -> dict[str, dict]:
    """상품마다 머리말(head)과 상세 페이지 원문(page)을 모은다."""
    products = {}
    with open(DATA / "products.csv", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            head = f"[{row['name']} · {row['category']} · {int(row['price']):,}원]"
            page = (DATA / "pages" / f"{row['id']}.md").read_text(encoding="utf-8")
            products[row["id"]] = {"head": head, "page": page}
    return products


def sections(page: str) -> list[str]:
    """배송 안내를 뺀 구역들의 본문을 돌려준다."""
    blocks = [block.partition("\n") for block in page.split("\n## ")[1:]]
    return [body.strip() for title, _, body in blocks if title.strip() != SKIP]


def sentences(text: str) -> list[str]:
    """글을 문장으로 나누고, 비교하기 쉽게 목록 기호와 공백을 없앤다."""
    text = re.sub(r"^\s*- ", "", text, flags=re.M)
    parts = re.split(r"(?<=[.!?])\s+|\n", text)
    return [s for s in ("".join(p.split()) for p in parts) if s]


def find_problem(product: dict, bodies: list[str]) -> str | None:
    """조각들이 규칙을 지켰는지 본다. 문제가 없으면 None."""
    if not bodies:
        return "조각이 없음"
    if any(not b.startswith(product["head"]) for b in bodies):
        return "머리말이 다름"
    if any(len(b) > MAX_LEN for b in bodies):
        return f"{MAX_LEN}자를 넘음"
    original = sentences("\n".join(sections(product["page"])))
    copied = sentences("\n".join(b.removeprefix(product["head"]) for b in bodies))
    for s in copied:
        if s not in "".join(original):
            return f"원문에 없는 문장: {s[:40]}"
    for s in original:
        if s not in "".join(copied):
            return f"빠진 문장: {s[:40]}"
    return None


def fake_reply(batch: dict[str, dict]) -> str:
    """LLM 대신 ## 구역마다 잘라, LLM과 같은 JSON 모양으로 돌려준다."""
    return json.dumps(
        [{"product_id": pid, "body": f"{p['head']} {body}"}
         for pid, p in batch.items() for body in sections(p["page"])],
        ensure_ascii=False,
    )


def cut(batch: dict[str, dict]) -> list[dict]:
    """상품 한 묶음을 보내 조각 목록을 받는다. 실패하면 빈 목록."""
    pages = [f"### {pid}\n머리말: {p['head']}\n{p['page']}" for pid, p in batch.items()]
    try:
        reply = fake_reply(batch) if FAKE else ask(RULES + "\n\n" + "\n\n".join(pages))
        found = json.loads(reply[reply.index("["):reply.rindex("]") + 1])
        return [{"product_id": c["product_id"], "body": c["body"].strip()} for c in found]
    except Exception as e:  # 한 묶음이 실패해도 나머지는 계속한다
        reason = getattr(e, "stdout", "") or getattr(e, "stderr", "") or e  # claude가 남긴 오류 글
        print(f"  묶음 {', '.join(batch)} 실패: {str(reason).strip()[:200]}")
        return []


def run_round(products: dict, todo: list[str]) -> list[dict]:
    """남은 상품을 묶어 동시에 보내고, 검사를 통과한 상품의 조각만 돌려준다."""
    batches = [{pid: products[pid] for pid in todo[i:i + BATCH]} for i in range(0, len(todo), BATCH)]
    with ThreadPoolExecutor(WORKERS) as pool:
        found = [c for chunks in pool.map(cut, batches) for c in chunks]
    passed = []
    for pid in todo:
        mine = [c for c in found if c["product_id"] == pid]
        problem = find_problem(products[pid], [c["body"] for c in mine])
        if problem:
            print(f"  {pid} 다시 필요: {problem}")
        else:
            passed += mine
    return passed


def main() -> None:
    products = load_products()
    chunks = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    for turn in range(1, TRIES + 1):
        done = {c["product_id"] for c in chunks}
        todo = [pid for pid in products if pid not in done]
        if not todo:
            break
        print(f"{turn}번째: 상품 {len(todo)}개를 보냅니다.")
        new = run_round(products, todo)
        if not new:
            print("통과한 상품이 하나도 없어 멈춥니다. 위의 오류를 먼저 확인하세요.")
            break
        chunks = sorted(chunks + new, key=lambda c: c["product_id"])
        OUT.write_text(json.dumps(chunks, ensure_ascii=False, indent=1), encoding="utf-8")
    missing = sorted(set(products) - {c["product_id"] for c in chunks})
    print(f"{OUT.name}: 상품 {len(products) - len(missing)}/{len(products)}개, 조각 {len(chunks)}개")
    print("조각이 없는 상품:", ", ".join(missing) or "없음")


if __name__ == "__main__":
    main()
