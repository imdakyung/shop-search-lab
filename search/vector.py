"""뜻으로 찾기: 질문 벡터와 가까운 조각을 sqlite-vec로 찾는다. (미션 3)"""

from sentence_transformers import SentenceTransformer

from db.connect import connect

MODEL = "jhgan/ko-sroberta-multitask"  # 이 모델은 passage: / query: 를 붙이지 않는다

conn = connect()
model = SentenceTransformer(MODEL)


def embed(texts: list[str]) -> list[bytes]:
    """글을 벡터로 바꿔 DB에 넣을 수 있는 float32 바이트로 돌려준다."""
    vectors = model.encode(texts, normalize_embeddings=True)
    return [v.astype("float32").tobytes() for v in vectors]


def build_vectors() -> None:
    """아직 벡터가 없는 조각만 벡터를 만들어 DB에 저장한다."""
    rows = conn.execute("SELECT id, body FROM chunks WHERE id NOT IN (SELECT rowid FROM chunks_vec)").fetchall()
    if not rows:
        return
    print(f"조각 {len(rows)}개의 벡터를 만듭니다.")
    vectors = embed([body for _, body in rows])
    with conn:
        conn.executemany(
            "INSERT INTO chunks_vec (rowid, embedding) VALUES (?, ?)",
            [(chunk_id, v) for (chunk_id, _), v in zip(rows, vectors)],
        )


def product_distances(query: str) -> dict[str, float]:
    """{상품 ID: 질문과의 거리}를 가까운 순서로 돌려준다. 상품마다 가장 가까운 조각을 쓴다."""
    build_vectors()
    count = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    if not count:
        return {}
    rows = conn.execute(
        """SELECT c.product_id, v.distance FROM chunks_vec v JOIN chunks c ON c.id = v.rowid
           WHERE v.embedding MATCH ? AND k = ? ORDER BY v.distance""",
        (embed([query])[0], count),
    )
    distances = {}
    for pid, distance in rows:
        distances.setdefault(pid, distance)  # 처음 나온 조각이 가장 가깝다
    return distances


def search(query: str, k: int = 5) -> list[str]:
    """질문과 뜻이 가까운 상품 k개를 돌려준다."""
    return list(product_distances(query))[:k]
