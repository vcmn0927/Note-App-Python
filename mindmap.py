"""
mindmap.py
마인드맵 구조(누가 누구의 가지인지)와 화면 배치를 계산하는 모듈. 화면(tkinter)과 분리되어 있다.

- 방사형 자동 배치: 중심 아이디어에서 가지가 바깥으로 퍼지도록 각도를 나눠 준다.
  가지 끝(잎)이 많은 쪽에 더 넓은 각도를 준다.
- 새 가지 위치: 부모에서 '바깥쪽' 방향으로, 다른 점과 겹치지 않는 자리를 고른다.
"""

import math


def children_map(memos):
    """{부모 id: [자식 id, ...]}  (중심 아이디어는 None 아래)"""
    ids = {m["id"] for m in memos}
    kids = {m["id"]: [] for m in memos}
    kids[None] = []
    for m in memos:
        parent = m.get("parent") if m.get("parent") in ids else None
        kids[parent].append(m["id"])
    return kids


def parent_map(memos):
    ids = {m["id"] for m in memos}
    return {m["id"]: (m.get("parent") if m.get("parent") in ids else None) for m in memos}


def root_of(memo_id, parents):
    seen = set()
    while parents.get(memo_id) is not None and memo_id not in seen:
        seen.add(memo_id)
        memo_id = parents[memo_id]
    return memo_id


def depth_of(memo_id, parents):
    depth, seen = 0, set()
    while parents.get(memo_id) is not None and memo_id not in seen:
        seen.add(memo_id)
        memo_id = parents[memo_id]
        depth += 1
    return depth


def ancestors(memo_id, parents):
    result, seen = [], set()
    while parents.get(memo_id) is not None and memo_id not in seen:
        seen.add(memo_id)
        memo_id = parents[memo_id]
        result.append(memo_id)
    return result


def is_close_in_tree(a, b, parents):
    """한 줄기 위아래(조상-자손)이거나 형제면 True.
    이미 가지로 이어져 있는 관계라 점선 '숨은 연결'로는 따로 표시하지 않는다."""
    pa, pb = parents.get(a), parents.get(b)
    if pa is not None and pa == pb:
        return True
    return a in ancestors(b, parents) or b in ancestors(a, parents)


def subtree(memo_id, kids):
    result, stack = [], [memo_id]
    while stack:
        node = stack.pop()
        result.append(node)
        stack.extend(kids.get(node, []))
    return result


def radial_layout(memos, ring=130):
    """모든 메모의 위치 {id: (x, y)} 를 계산한다.

    1) 나무(중심 아이디어 하나와 그 가지들)마다 중심을 가운데 두고 가지를 360도로 펼친다.
       가지 끝(잎)이 많은 가지에 더 넓은 각도를 준다.
    2) 펼친 나무들을 큰 것부터 서로 겹치지 않게 나선형으로 배치한다.
    """
    kids = children_map(memos)
    roots = kids[None]
    leaf_cache = {}

    def leaves(node):
        if node not in leaf_cache:
            leaf_cache[node] = sum(leaves(c) for c in kids[node]) if kids[node] else 1
        return leaf_cache[node]

    def spread(node, a0, a1, radius, out):
        children = kids[node]
        total = sum(leaves(c) for c in children)
        a = a0
        for child in children:
            span = (a1 - a0) * leaves(child) / total
            mid = a + span / 2
            out[child] = (math.cos(mid) * radius, math.sin(mid) * radius)
            spread(child, a, a + span, radius + ring, out)
            a += span

    trees = []
    for root in roots:
        local = {root: (0.0, 0.0)}
        spread(root, -math.pi / 2, 3 * math.pi / 2, ring, local)
        size = max(math.hypot(x, y) for x, y in local.values()) + 90   # 이름 글자 여유
        trees.append((size, root, local))
    trees.sort(key=lambda t: t[0], reverse=True)

    placed, pos = [], {}
    for size, root, local in trees:
        cx, cy = 0.0, 0.0
        if placed:
            found = False
            distance = 0.0
            while not found:                       # 가운데서부터 조금씩 바깥으로 빈자리를 찾는다
                distance += 40
                for step in range(24):
                    angle = step * math.pi / 12
                    x, y = math.cos(angle) * distance * 1.3, math.sin(angle) * distance
                    if all(math.hypot(x - px, y - py) >= size + ps for px, py, ps in placed):
                        cx, cy, found = x, y, True
                        break
        placed.append((cx, cy, size))
        for memo_id, (x, y) in local.items():
            pos[memo_id] = (x + cx, y + cy)
    return pos


def place_child(parent_id, positions, parents, distance=140):
    """새 가지를 놓을 자리. 부모에서 바깥쪽 방향을 우선으로, 다른 점과 가장 덜 겹치는 각도를 고른다."""
    px, py = positions[parent_id]
    grand = parents.get(parent_id)
    if grand is not None and grand in positions:
        gx, gy = positions[grand]
        base = math.atan2(py - gy, px - gx)
    elif (px, py) != (0, 0):
        base = math.atan2(py, px)          # 가운데에서 바깥쪽으로
    else:
        base = 0.0
    others = [p for i, p in positions.items() if i != parent_id]

    best, best_score = None, -math.inf
    for step in range(17):                  # 0, +1, -1, +2, -2 ... (22.5도씩)
        offset = (step + 1) // 2 * (1 if step % 2 else -1) * math.pi / 8
        angle = base + offset
        x, y = px + math.cos(angle) * distance, py + math.sin(angle) * distance
        nearest = min((math.hypot(x - ox, y - oy) for ox, oy in others), default=distance * 3)
        score = min(nearest, distance * 1.5) - abs(offset) * 15
        if score > best_score:
            best, best_score = (x, y), score
    return best


def bbox(positions):
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    return min(xs), min(ys), max(xs), max(ys)
