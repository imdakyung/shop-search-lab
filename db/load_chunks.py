"""data/chunks.json 의 조각을 chunks 표에 넣는다. (미션 2)

사용법: python db/load_chunks.py
조각이 바뀌면 다시 실행한다. 옛 조각과 벡터는 지우고, 벡터는 다음 벡터 검색 때 새로 만든다.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from chunk import sentences  # noqa: E402
from db.connect import connect  # noqa: E402


def find_section(page: str, body: str) -> str:
    """조각의 첫 문장이 들어 있는 구역 이름을 찾는다."""
    first = sentences(body.partition("] ")[2])[0]
    for block in page.split("\n## ")[1:]:
        title, _, text = block.partition("\n")
        if first in "".join(sentences(text)):
            return title.strip()
    return "기타"


def main() -> None:
    chunks = json.loads((ROOT / "data" / "chunks.json").read_text(encoding="utf-8"))
    conn = connect()
    pages = dict(conn.execute("SELECT product_id, body FROM pages"))
    rows = [(c["product_id"], find_section(pages[c["product_id"]], c["body"]), c["body"]) for c in chunks]
    with conn:  # 중간에 실패하면 모두 되돌린다
        conn.execute("DELETE FROM chunks_vec")
        conn.execute("DELETE FROM chunks")
        conn.executemany("INSERT INTO chunks (product_id, section, body) VALUES (?, ?, ?)", rows)
    print(f"조각 {len(rows)}개를 넣었습니다. 상품 {len({r[0] for r in rows})}개.")


if __name__ == "__main__":
    main()
