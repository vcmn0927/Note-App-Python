"""
relation.py
메모 사이의 연관성을 계산하는 분석 엔진. (외부 라이브러리 없이 파이썬 기본 기능만 사용)

동작 순서
1. 토큰화   : 메모를 단어로 나누고, 한국어 조사·어미를 떼어 낸다.  ("회의를" → "회의")
              3글자 이상 단어는 2글자씩도 잘라 둔다.             ("데이터베이스" → "데이","이터",...)
              → "데이터베이스"와 "데이터"처럼 형태가 조금 달라도 연결되게 하기 위함
2. TF-IDF   : 한 메모에 자주 나오지만(TF) 다른 메모에는 드문(IDF) 단어일수록 큰 점수를 준다.
              "오늘", "정리" 처럼 모든 메모에 나오는 단어는 점수가 낮아진다.
3. 코사인 유사도 : 두 메모의 단어 점수 벡터가 얼마나 같은 방향인지(0~1) 계산한다.
4. 활용     : 관련 메모 추천, 숨은 연결(유사도가 기준 이상인 메모끼리), 주제 묶기(평균 연결 군집화)
"""

import math
import re
from collections import Counter, defaultdict

TOKEN_RE = re.compile(r"[가-힣]+|[a-zA-Z][a-zA-Z0-9+#]*|\d+")

# 단어 끝에서 떼어 낼 조사·어미 (긴 것부터 확인)
SUFFIXES = sorted([
    # 조사
    "은", "는", "이", "가", "을", "를", "에", "의", "와", "과", "도", "로", "만", "랑", "께",
    "으로", "에서", "에게", "한테", "까지", "부터", "처럼", "보다", "이나", "이랑", "이라",
    "에서는", "에서도", "으로는", "까지는", "부터는", "이라는", "라는", "이라고", "라고",
    "에게서", "한테서", "로는", "로도", "에는", "에도", "와는", "과는", "이랑은",
    # 동사·형용사 어미 (공부하다 → 공부)
    "하다", "했다", "한다", "하는", "해서", "하기", "하고", "하면", "했고", "해야", "할", "함",
    "합니다", "했어요", "해요", "했음", "하자", "하려고", "하려면", "했는데", "하는데", "하니까",
    "되다", "됐다", "된다", "되는", "돼서", "되면", "됨", "이다", "입니다", "였다", "이었다",
    "였음", "이고", "이며", "인데", "이라서", "에요", "예요", "이에요",
    "기", "고", "서", "면", "다", "요", "음",
], key=len, reverse=True)

STOPWORDS = {
    # 너무 흔해서 의미가 없는 말
    "오늘", "내일", "어제", "이번", "다음", "지난", "그리고", "그래서", "하지만", "그런데", "그냥",
    "정말", "진짜", "너무", "조금", "많이", "다시", "먼저", "일단", "우선", "계속", "모두", "전부",
    "것", "수", "등", "때", "좀", "더", "또", "및", "중", "안", "잘", "꼭", "나", "내", "저", "제",
    "우리", "이것", "그것", "저것", "여기", "거기", "이거", "그거", "메모", "정리", "생각", "하나",
    "기록", "계획", "준비", "리스트", "목표", "확인", "아이디어", "보고", "싶은", "싶다", "보기",
    "있다", "없다", "있음", "없음", "있는", "없는", "같다", "같은", "같이", "위해", "대한", "관련",
    "하는", "하기", "하다", "했다", "한다", "해서", "하고", "하면", "하게", "되는", "되다",
    "the", "a", "an", "and", "or", "to", "of", "in", "for", "is", "on", "with",
}

BIGRAM_WEIGHT = 0.5   # 2글자 조각은 단어 하나보다 비중을 낮게
TITLE_WEIGHT = 2      # 제목에 나온 단어는 두 번 센다


def stem(word):
    """한국어 단어 끝의 조사·어미를 떼어 낸다. (남는 글자가 2글자 이상일 때만)"""
    for suffix in SUFFIXES:
        if word.endswith(suffix) and len(word) - len(suffix) >= 2:
            return word[: -len(suffix)]
    return word


def tokenize(text):
    """문장을 핵심 단어 목록으로 바꾼다. 예) '데이터베이스 과제를 했다' → ['데이터베이스', '과제']"""
    words = []
    for token in TOKEN_RE.findall(text.lower()):
        if token[0] >= "가":           # 한글
            token = stem(token)
        if len(token) < 2 or token in STOPWORDS or token.isdigit():
            continue
        words.append(token)
    return words


def features(text):
    """단어(가중치 1) + 한글 2글자 조각(가중치 0.5)의 개수"""
    counts = Counter()
    for word in tokenize(text):
        counts[word] += 1
        if word[0] >= "가" and len(word) >= 3:
            for i in range(len(word) - 1):
                counts["#" + word[i:i + 2]] += BIGRAM_WEIGHT
    return counts


def memo_text(memo):
    return (memo.get("title", "") + " ") * TITLE_WEIGHT + memo.get("content", "")


class RelationEngine:
    """메모 목록을 받아 TF-IDF 벡터를 만들고, 유사도 계산·추천·주제 묶기를 한다."""

    def __init__(self, memos):
        self.memos = {m["id"]: m for m in memos}
        self.ids = [m["id"] for m in memos]
        raw = {mid: features(memo_text(self.memos[mid])) for mid in self.ids}

        # IDF: 많은 메모에 나오는 단어일수록 작아진다
        df = Counter()
        for counts in raw.values():
            df.update(counts.keys())
        n = len(self.ids)
        self.idf = {term: math.log((1 + n) / (1 + d)) + 1 for term, d in df.items()}
        self.max_idf = math.log(1 + n) + 1   # 처음 보는 단어에 줄 IDF

        self.vectors = {mid: self._weight(raw[mid]) for mid in self.ids}
        self._sim_cache = {}

    # ---------- 벡터 ----------
    def _weight(self, counts):
        vec = {}
        for term, count in counts.items():
            tf = 1 + math.log(count) if count >= 1 else count   # 조각(0.5)은 그대로
            vec[term] = tf * self.idf.get(term, self.max_idf)
        norm = math.sqrt(sum(v * v for v in vec.values()))
        return {t: v / norm for t, v in vec.items()} if norm else {}

    def vectorize(self, text):
        return self._weight(features(text))

    @staticmethod
    def cosine(a, b):
        if len(a) > len(b):
            a, b = b, a
        return sum(v * b.get(t, 0.0) for t, v in a.items())

    def similarity(self, id_a, id_b):
        key = (id_a, id_b) if id_a < id_b else (id_b, id_a)
        if key not in self._sim_cache:
            self._sim_cache[key] = self.cosine(self.vectors[id_a], self.vectors[id_b])
        return self._sim_cache[key]

    @staticmethod
    def shared_keywords(a, b, k=3):
        """두 메모를 연결해 준 핵심 단어 (2글자 조각은 제외)"""
        common = [(a[t] * b[t], t) for t in a if t in b and not t.startswith("#")]
        return [t for _, t in sorted(common, reverse=True)[:k]]

    def top_keywords(self, vec, k=3):
        words = [(v, t) for t, v in vec.items() if not t.startswith("#")]
        return [t for _, t in sorted(words, reverse=True)[:k]]

    # ---------- 1·5. 연관성 분석 / 관련 메모 추천 ----------
    def recommend(self, text, exclude_id=None, top_k=5, min_score=0.05):
        """작성 중인 글과 관련된 메모. [(id, 유사도, [공통 키워드]), ...]"""
        vec = self.vectorize(text)
        if not vec:
            return []
        results = []
        for mid in self.ids:
            if mid == exclude_id:
                continue
            score = self.cosine(vec, self.vectors[mid])
            if score >= min_score:
                results.append((mid, score, self.shared_keywords(vec, self.vectors[mid])))
        results.sort(key=lambda r: r[1], reverse=True)
        return results[:top_k]

    def related(self, memo_id, top_k=5, min_score=0.05):
        """저장된 메모와 관련된 다른 메모"""
        results = []
        for mid in self.ids:
            if mid == memo_id:
                continue
            score = self.similarity(memo_id, mid)
            if score >= min_score:
                results.append((mid, score, self.shared_keywords(self.vectors[memo_id], self.vectors[mid])))
        results.sort(key=lambda r: r[1], reverse=True)
        return results[:top_k]

    # ---------- 2. 자동 연결 ----------
    def links(self, threshold=0.10):
        """유사도가 기준 이상인 메모 쌍 [(id_a, id_b, 유사도), ...]"""
        edges = []
        for i, a in enumerate(self.ids):
            for b in self.ids[i + 1:]:
                score = self.similarity(a, b)
                if score >= threshold:
                    edges.append((a, b, score))
        return edges

    # ---------- 3. 주제별 통합 ----------
    def topics(self, threshold=0.03):
        """평균 연결(average linkage) 군집화로 메모를 주제별로 묶는다.

        가장 비슷한 두 묶음을 계속 합치되, 두 묶음 사이 평균 유사도가 threshold 보다 낮아지면 멈춘다.
        반환: [{"ids": [...], "keywords": [...]}, ...] (큰 주제부터), 혼자 남은 메모는 마지막 '기타'
        """
        clusters = {i: [mid] for i, mid in enumerate(self.ids)}
        # 묶음 사이 평균 유사도 표
        link = {}
        keys = list(clusters)
        for x in range(len(keys)):
            for y in range(x + 1, len(keys)):
                link[(keys[x], keys[y])] = self.similarity(self.ids[keys[x]], self.ids[keys[y]])
        next_key = len(self.ids)

        while link:
            (a, b), best = max(link.items(), key=lambda item: item[1])
            if best < threshold:
                break
            size_a, size_b = len(clusters[a]), len(clusters[b])
            merged = clusters.pop(a) + clusters.pop(b)
            new = next_key
            next_key += 1
            # 새 묶음과 나머지 묶음 사이 평균 유사도 (Lance-Williams 공식)
            new_links = {}
            for c in clusters:
                ac = link.get((a, c), link.get((c, a), 0.0))
                bc = link.get((b, c), link.get((c, b), 0.0))
                new_links[(c, new)] = (size_a * ac + size_b * bc) / (size_a + size_b)
            link = {k: v for k, v in link.items() if a not in k and b not in k}
            link.update(new_links)
            clusters[new] = merged

        groups, others = [], []
        for ids in clusters.values():
            if len(ids) >= 2:
                total = defaultdict(float)
                for mid in ids:
                    for t, v in self.vectors[mid].items():
                        total[t] += v
                groups.append({"ids": ids, "keywords": self.top_keywords(total, 3)})
            else:
                others.extend(ids)
        groups.sort(key=lambda g: len(g["ids"]), reverse=True)
        if others:
            groups.append({"ids": others, "keywords": [], "others": True})
        return groups

    def merge_text(self, ids):
        """여러 메모를 하나의 통합 메모 내용으로 합친다."""
        total = defaultdict(float)
        for mid in ids:
            for t, v in self.vectors[mid].items():
                total[t] += v
        lines = ["핵심 키워드: " + ", ".join(self.top_keywords(total, 5)),
                 f"통합한 메모: {len(ids)}개", ""]
        for mid in sorted(ids, key=lambda i: self.memos[i].get("created", "")):
            memo = self.memos[mid]
            lines.append(f"■ {memo['title']}  ({memo.get('updated', '')})")
            lines.append(memo["content"])
            lines.append("")
        return "\n".join(lines).strip()
