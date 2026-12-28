from pathlib import Path
import math
import re
import json
import os
from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()
client = OpenAI(

    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)
EMBEDDING_MODEL = "text-embedding-v3"

def load_and_chunk_policies(path: str | Path) -> list[dict]:
    raw_text = Path(path).read_text(encoding="utf-8")
    raw_text = raw_text.replace("\r\n","\n")

    sections = raw_text.split("\n## ")[1:]

    chunks = []

    for sec in sections:
        header, content = sec.split("\n",1)

        policy_id,title = header.split("|")

        policy_id = policy_id.strip()
        title = title.strip()
        content = content.strip()

        chunks.append({
            "id": policy_id,
            "title": title,
            "content": content,
            "text": f"{policy_id} | {title}\n{content}",
        })

    return chunks

def get_embedding(text: str) -> list[float]:
    resp = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=text,
    )
    return resp.data[0].embedding


def build_or_load_index(chunks: list[dict], cache_path: str = "data/policy_index.json") -> list[dict]:
    cache_file = Path(cache_path)

    if cache_file.exists():
        raw = cache_file.read_text(encoding="utf-8")
        return json.loads(raw)

    index = []
    for chunk in chunks:
        vec = get_embedding(chunk["text"])
        index.append({
            "id": chunk["id"],
            "title": chunk["title"],
            "content": chunk["content"],
            "text": chunk["text"],
            "embedding": vec,
        })

    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    return index

def tokenize(text: str) -> set[str]:
    text = text.lower()
    tokens = set(re.findall(r"[a-z0-9-]+", text))
    for seg in re.findall(r"[\u4e00-\u9fff]+", text):
        if len(seg) == 1:
            tokens.add(seg)
        else:
            for i in range(len(seg) - 1):
                tokens.add(seg[i : i + 2])
    return tokens

def keyword_search(query: str, chunks: list[dict], top_k: int = 3) -> list[dict]:
    """按词片重合数倒序返回最相关的 top_k 条规则"""
    q_tokens = tokenize(query)
    scored = []
    for chunk in chunks:
        c_tokens = tokenize(chunk["text"])
        score = len(q_tokens & c_tokens)  # 两个集合取交集，看重合了几个词片
        if score > 0:
            scored.append((score, chunk))

    # 按元组的第 0 项（score）从高到低排
    scored.sort(key=lambda x: x[0], reverse=True)
    return [chunk for _, chunk in scored[:top_k]]

def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """余弦相似度：dot(a,b) / (|a| * |b|)，越接近 1 越相似"""
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)

def vector_search(query: str, index: list[dict], top_k: int = 3) -> list[dict]:
    q_vec = get_embedding(query)
    scored = []
    for item in index:
        score = cosine_similarity(q_vec, item["embedding"])
        scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)

    results = []
    for _, item in scored[:top_k]:
        results.append(item)
    return results

def rrf_fuse(ranked_lists: list[list[dict]], k: int = 60, top_k: int = 3) -> list[dict]:
    scores = {}
    chunk_map = {}

    for results in ranked_lists:
        for rank, chunk in enumerate(results, start=1):
            doc_id = chunk["id"]
            chunk_map[doc_id] = chunk

            if doc_id not in scores:
                scores[doc_id] = 0.0

            scores[doc_id] += 1/(k + rank)

    sorted_items = sorted(scores.items(), key=lambda x: x[1], reverse=True)

    final_results = []
    for doc_id, total_score in sorted_items[:top_k]:
        final_results.append(chunk_map[doc_id])
    return final_results

def search_policy(query: str, index: list[dict], top_k: int = 3) -> list[dict]:
    kw_hits = keyword_search(query, index, top_k=5)
    vec_hits = vector_search(query, index, top_k=5)
    return rrf_fuse([kw_hits, vec_hits], top_k=top_k)

if __name__ =="__main__":
    result = load_and_chunk_policies("knowledge/policies.md")
    print("总条数：",len(result))
    print("第一条：",result[0])
    print("最后一条：",result[-1])
    print("余弦(同向):", cosine_similarity([1, 0], [1, 0]))
    print("余弦(垂直):", cosine_similarity([1, 0], [0, 1]))

    hits = keyword_search("蓝牙耳机拆封能退吗", result)
    print("关键词召回:", [h["id"] for h in hits])

    hits2 = keyword_search("显示器坏点运费谁出", result)
    print("关键词召回2:", [h["id"] for h in hits2])
    fake_kw = [{"id": "POL-06"}, {"id": "POL-03"}, {"id": "POL-08"}]
    fake_vec = [{"id": "POL-03"}, {"id": "POL-02"}]
    fused = rrf_fuse([fake_kw, fake_vec], top_k=3)
    print("RRF融合测试:", [item["id"] for item in fused])

    index = build_or_load_index(result)
    print("缓存条数:", len(index))
    print("第 1 条向量长度:", len(index[0]["embedding"]))
    print("\n--- 混合检索对比 ---")
    test_queries = [
        "蓝牙耳机拆封能退吗",
        "显示器坏点运费谁出",
        "屏幕上有黑点寄回去邮费谁掏",
    ]
    for q in test_queries:
        kw = keyword_search(q, index, top_k=3)
        vec = vector_search(q, index, top_k=3)
        hyb = search_policy(q, index, top_k=3)
        print(f"\n提问: {q}")
        print("  关键词:", [x["id"] for x in kw])
        print("  向量  :", [x["id"] for x in vec])
        print("  混合  :", [(x["id"], x["title"]) for x in hyb])