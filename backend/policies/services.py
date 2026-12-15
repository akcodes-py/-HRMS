import hashlib
import math
import re
from collections import Counter

from .models import PolicyChunk

EMBED_DIM = 256
RRF_K = 60
GROUNDING_THRESHOLD = 0.015
NOT_COVERED_MESSAGE = (
    "Not covered in your organization's accessible policy documents. "
    "Please contact HR."
)

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9.+#-]*")
_HEADING_RE = re.compile(r"^#{1,4}\s+(.+)$", re.MULTILINE)


def tokenize(text):
    return _TOKEN_RE.findall((text or "").lower())


def embed(text):
    vector = [0.0] * EMBED_DIM
    tokens = tokenize(text)
    if not tokens:
        return vector
    counts = Counter(tokens)
    for token, count in counts.items():
        digest = hashlib.md5(token.encode("utf-8"), usedforsecurity = False).digest()
        index = int.from_bytes(digest[:4], "little") % EMBED_DIM
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign * (1.0 + math.log(count))
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0:
        return vector
    return [value / norm for value in vector]


def cosine(left, right):
    if not left or not right or len(left) != len(right):
        return 0.0
    return sum(a * b for a, b in zip(left, right))


def chunk_text(text, max_chars = 900):
    chunks = []
    current_section = ""
    buffer = ""
    for line in (text or "").splitlines():
        heading = _HEADING_RE.match(line.strip())
        if heading:
            if buffer.strip():
                chunks.append((current_section, buffer.strip()))
            current_section = heading.group(1).strip()[:200]
            buffer = ""
            continue
        if buffer and len(buffer) + len(line) + 1 > max_chars:
            chunks.append((current_section, buffer.strip()))
            buffer = ""
        buffer += line + "\n"
    if buffer.strip():
        chunks.append((current_section, buffer.strip()))
    return [(section, content) for section, content in chunks if content]


def bm25_scores(query_tokens, documents):
    if not documents or not query_tokens:
        return [0.0] * len(documents)
    tokenized = [tokenize(doc) for doc in documents]
    avg_len = sum(len(tokens) for tokens in tokenized) / max(1, len(tokenized))
    doc_freq = Counter()
    for tokens in tokenized:
        for token in set(tokens):
            doc_freq[token] += 1
    total = len(documents)
    k1 = 1.5
    b = 0.75
    scores = []
    for tokens in tokenized:
        counts = Counter(tokens)
        length = len(tokens) or 1
        score = 0.0
        for token in query_tokens:
            freq = counts.get(token, 0)
            if not freq:
                continue
            df = doc_freq.get(token, 0)
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            denom = freq + k1 * (1 - b + b * length / max(avg_len, 1.0))
            score += idf * (freq * (k1 + 1)) / denom
        scores.append(score)
    return scores


def _rank_descending(scores):
    order = sorted(range(len(scores)), key = lambda i: scores[i], reverse = True)
    ranks = [0] * len(scores)
    for position, index in enumerate(order):
        ranks[index] = position + 1
    return ranks


_INDEX_CACHE = {}


def invalidate_index(tenant_id):
    _INDEX_CACHE.pop(tenant_id, None)


def _tenant_index(tenant):
    key = getattr(tenant, "pk", None)
    cached = _INDEX_CACHE.get(key)
    if cached is not None:
        return cached
    queryset = PolicyChunk.objects.filter(tenant = tenant).select_related("document")
    chunks = list(queryset)
    tokenized = [tokenize(chunk.content) for chunk in chunks]
    avg_len = sum(len(tokens) for tokens in tokenized) / max(1, len(tokenized))
    doc_freq = Counter()
    for tokens in tokenized:
        for token in set(tokens):
            doc_freq[token] += 1
    embeddings = [chunk.embedding or embed(chunk.content) for chunk in chunks]
    index = {
        "chunks": chunks,
        "tokenized": tokenized,
        "avg_len": avg_len,
        "doc_freq": doc_freq,
        "embeddings": embeddings,
    }
    _INDEX_CACHE[key] = index
    return index


def _bm25_with_index(query_tokens, tokenized_subset, index):
    if not tokenized_subset or not query_tokens:
        return [0.0] * len(tokenized_subset)
    avg_len = index["avg_len"] or 1.0
    doc_freq = index["doc_freq"]
    total = len(index["chunks"]) or 1
    k1 = 1.5
    b = 0.75
    scores = []
    for tokens in tokenized_subset:
        counts = Counter(tokens)
        length = len(tokens) or 1
        score = 0.0
        for token in query_tokens:
            freq = counts.get(token, 0)
            if not freq:
                continue
            df = doc_freq.get(token, 0)
            idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
            denom = freq + k1 * (1 - b + b * length / max(avg_len, 1.0))
            score += idf * (freq * (k1 + 1)) / denom
        scores.append(score)
    return scores


def hybrid_search(query, tenant, role, limit = 4):
    index = _tenant_index(tenant)
    pairs = [
        (chunk, tokens, embedding)
        for chunk, tokens, embedding in zip(index["chunks"], index["tokenized"], index["embeddings"])
        if _role_allowed(chunk.allowed_roles, role)
    ]
    if not pairs:
        return [], 0.0, 0.0, 0.0
    chunks = [pair[0] for pair in pairs]
    query_tokens = tokenize(query)
    query_vector = embed(query)
    dense_scores = [cosine(query_vector, pair[2]) for pair in pairs]
    keyword_scores = _bm25_with_index(query_tokens, [pair[1] for pair in pairs], index)
    dense_ranks = _rank_descending(dense_scores)
    keyword_ranks = _rank_descending(keyword_scores)
    fused = []
    for index, chunk in enumerate(chunks):
        score = 1.0 / (RRF_K + dense_ranks[index]) + 1.0 / (RRF_K + keyword_ranks[index])
        fused.append((score, chunk))
    fused.sort(key = lambda item: item[0], reverse = True)
    top_score = fused[0][0] if fused else 0.0
    best_dense = max(dense_scores) if dense_scores else 0.0
    best_keyword = max(keyword_scores) if keyword_scores else 0.0
    results = []
    for score, chunk in fused[:limit]:
        results.append(
            {
                "chunk_id": chunk.pk,
                "document": chunk.document.title,
                "filename": chunk.document.filename,
                "section": chunk.section,
                "content": chunk.content,
                "score": round(score, 6),
            }
        )
    return results, top_score, best_dense, best_keyword


def _role_allowed(allowed_roles, role):
    if not allowed_roles:
        return True
    return role in allowed_roles


def grounded_policy_answer(query, tenant, role):
    results, _top_score, best_dense, best_keyword = hybrid_search(query, tenant, role)
    relevant = best_dense >= 0.25 or best_keyword >= 2.0
    if not results or not relevant:
        return {
            "ok": True,
            "grounded": False,
            "citations": [],
            "chunks": [],
            "summary": NOT_COVERED_MESSAGE,
            "answer": NOT_COVERED_MESSAGE,
        }
    citations = []
    for result in results:
        label = result["document"]
        if result["filename"]:
            label = result["filename"]
        if result["section"]:
            label = f"{label} · {result['section']}"
        citations.append(label)
    context = "\n\n".join(
        f"[{result['document']} — {result['section'] or 'General'}]\n{result['content']}"
        for result in results
    )
    return {
        "ok": True,
        "grounded": True,
        "citations": citations,
        "chunks": results,
        "context": context,
        "summary": f"Found {len(results)} grounded policy excerpt(s).",
    }
