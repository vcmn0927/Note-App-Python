"""
evaluate.py
관련 메모 추천이 얼마나 정확한지 숫자로 확인하는 스크립트.

실행:  python3 evaluate.py

예시 메모(6개 주제)마다 '관련 메모' 상위 3개를 뽑아,
같은 주제의 메모가 몇 개나 들어 있는지(정확도)를 잰다.

비교 대상
  1) 단순 단어 일치 : 띄어쓰기로 자른 단어가 몇 개 겹치는지 (Jaccard 유사도)
  2) 개선 방식      : 조사 제거 + 2글자 조각 + TF-IDF + 코사인 유사도 (relation.py)
"""

import re
from collections import Counter

import relation
from relation import RelationEngine
from sample_notes import sample_flat

TOP_K = 3


def build_memos():
    memos, topic_of = [], {}
    for i, (topic, title, content) in enumerate(sample_flat()):
        mid = f"m{i:02d}"
        memos.append({"id": mid, "title": title, "content": content})
        topic_of[mid] = topic
    return memos, topic_of


def precision_at_k(ranker, memos, topic_of, k=TOP_K):
    hits, first_hits = 0, 0
    for memo in memos:
        top = ranker(memo)[:k]
        hits += sum(1 for mid in top if topic_of[mid] == topic_of[memo["id"]])
        first_hits += 1 if top and topic_of[top[0]] == topic_of[memo["id"]] else 0
    return hits / (k * len(memos)), first_hits / len(memos)


# ---------- 1) 단순 단어 일치 ----------
def simple_ranker(memos):
    words = {m["id"]: set(re.findall(r"\S+", (m["title"] + " " + m["content"]).lower())) for m in memos}

    def rank(memo):
        a = words[memo["id"]]
        scores = []
        for other in memos:
            if other["id"] == memo["id"]:
                continue
            b = words[other["id"]]
            scores.append((len(a & b) / len(a | b), other["id"]))
        scores.sort(reverse=True)
        return [mid for score, mid in scores if score > 0]
    return rank


# ---------- 2) 개선 방식 (단계별) ----------
def engine_ranker(memos):
    engine = RelationEngine(memos)

    def rank(memo):
        return [mid for mid, _, _ in engine.related(memo["id"], top_k=len(memos), min_score=0.0001)]
    return rank


def without_stemming(fn, memos):
    """조사 제거를 끈 상태로 측정 (각 단계의 효과를 보기 위함)"""
    original = relation.stem
    relation.stem = lambda word: word
    try:
        return fn(memos)
    finally:
        relation.stem = original


def without_bigrams(fn, memos):
    original = relation.BIGRAM_WEIGHT
    relation.BIGRAM_WEIGHT = 0
    try:
        return fn(memos)
    finally:
        relation.BIGRAM_WEIGHT = original


def topic_purity(memos, topic_of):
    """주제 묶기 결과가 실제 주제와 얼마나 일치하는지"""
    engine = RelationEngine(memos)
    groups = engine.topics()
    correct = 0
    for g in groups:
        if g.get("others"):
            continue
        correct += Counter(topic_of[mid] for mid in g["ids"]).most_common(1)[0][1]
    grouped = sum(len(g["ids"]) for g in groups if not g.get("others"))
    return groups, correct, grouped


def main():
    memos, topic_of = build_memos()
    print(f"예시 메모 {len(memos)}개, 주제 {len(set(topic_of.values()))}개, 관련 메모 상위 {TOP_K}개 기준\n")

    rows = [
        ("단순 단어 일치 (기준)", simple_ranker(memos)),
        ("TF-IDF만", without_bigrams(lambda m: without_stemming(engine_ranker, m), memos)),
        ("TF-IDF + 조사 제거", without_bigrams(engine_ranker, memos)),
        ("TF-IDF + 조사 제거 + 2글자 조각 (최종)", engine_ranker(memos)),
    ]
    print(f"{'방식':<36}{'상위3 정확도':>10}{'1위 정확도':>10}")
    for name, ranker in rows:
        p3, p1 = precision_at_k(ranker, memos, topic_of)
        print(f"{name:<36}{p3:>10.1%}{p1:>10.1%}")

    groups, correct, grouped = topic_purity(memos, topic_of)
    print(f"\n자동 주제 묶기: {sum(1 for g in groups if not g.get('others'))}개 주제, "
          f"묶인 메모 {grouped}/{len(memos)}개, 순도 {correct / max(grouped, 1):.1%}")
    for g in groups:
        label = "기타(혼자 남은 메모)" if g.get("others") else " · ".join(g["keywords"])
        topics = Counter(topic_of[mid] for mid in g["ids"])
        print(f"  - {label:<28} {len(g['ids'])}개  실제 주제: {dict(topics)}")


if __name__ == "__main__":
    main()
