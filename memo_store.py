"""
memo_store.py
메모(마인드맵의 점 하나)를 notes.json 에 저장하고 불러오는 모듈.

원본 앱은 {"제목": "내용"} 형태로 저장해서
  - 같은 제목으로 저장하면 이전 메모가 덮어써지고
  - 저장한 메모를 고쳐도 다시 저장할 방법이 없었다.
여기서는 메모마다 고유 id 를 붙이고, 마인드맵을 위해 부모(parent)와 위치(x, y)를 함께 저장한다.
원본 형식의 notes.json 이 있으면 처음 불러올 때 자동으로 새 형식으로 바꾼다.

[
    {"id": "a1b2c3d4", "title": "뮤지컬 덕질", "content": "...",
     "parent": null, "x": 0.0, "y": 0.0,
     "created": "2026-11-26 21:30", "updated": "2026-11-26 21:45"}
]
"""

import datetime
import json
import os
import uuid


def _now():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


class MemoStore:
    def __init__(self, path="notes.json"):
        self.path = path
        self.memos = self._load()

    # ---------- 파일 입출력 ----------
    def _load(self):
        if not os.path.exists(self.path):
            return []
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (json.JSONDecodeError, OSError, UnicodeDecodeError):
            return []

        if isinstance(data, dict):
            # 원본 앱 형식 {"제목": "내용"} → 새 형식 (각 메모는 중심 아이디어가 된다)
            return [self._new_memo(title, content) for title, content in data.items()]
        if not isinstance(data, list):
            return []
        memos = [m for m in data if isinstance(m, dict) and "id" in m]
        ids = {m["id"] for m in memos}
        for memo in memos:
            memo.setdefault("parent", None)
            memo.setdefault("x", None)
            memo.setdefault("y", None)
            if memo["parent"] not in ids:          # 부모가 사라졌으면 중심 아이디어로
                memo["parent"] = None
        return memos

    def save(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.memos, f, indent=4, ensure_ascii=False)

    @staticmethod
    def _new_memo(title, content, parent=None, x=None, y=None):
        now = _now()
        return {
            "id": uuid.uuid4().hex[:8],
            "title": title.strip() or "제목 없음",
            "content": content.strip(),
            "parent": parent,
            "x": x,
            "y": y,
            "created": now,
            "updated": now,
        }

    # ---------- 조회 ----------
    def all(self):
        return sorted(self.memos, key=lambda m: m["updated"], reverse=True)

    def get(self, memo_id):
        for memo in self.memos:
            if memo["id"] == memo_id:
                return memo
        return None

    def children(self, memo_id):
        return [m for m in self.memos if m["parent"] == memo_id]

    # ---------- 추가 / 수정 / 삭제 ----------
    def add(self, title, content, parent=None, x=None, y=None):
        if not title.strip() and not content.strip():
            raise ValueError("제목이나 내용을 입력하세요.")
        if parent is not None and self.get(parent) is None:
            raise KeyError("연결할 메모를 찾을 수 없습니다.")
        memo = self._new_memo(title, content, parent, x, y)
        self.memos.append(memo)
        self.save()
        return memo

    def update(self, memo_id, title, content):
        memo = self.get(memo_id)
        if memo is None:
            raise KeyError("메모를 찾을 수 없습니다.")
        if not title.strip() and not content.strip():
            raise ValueError("제목이나 내용을 입력하세요.")
        memo["title"] = title.strip() or "제목 없음"
        memo["content"] = content.strip()
        memo["updated"] = _now()
        self.save()
        return memo

    def set_positions(self, positions):
        """{id: (x, y)} 위치를 한 번에 저장 (끌어서 옮기기, 자동 정리)"""
        for memo in self.memos:
            if memo["id"] in positions:
                memo["x"], memo["y"] = (round(v, 1) for v in positions[memo["id"]])
        self.save()

    def delete(self, memo_id):
        """메모를 지운다. 그 아래 가지는 지운 메모의 부모에 다시 이어 붙인다."""
        memo = self.get(memo_id)
        if memo is None:
            return False
        for child in self.children(memo_id):
            child["parent"] = memo["parent"]
        self.memos.remove(memo)
        self.save()
        return True

    def add_tree(self, node, parent=None):
        """(제목, 내용, [하위 노드...]) 형태의 나무를 통째로 추가 (예시 메모용). 추가한 메모 목록을 돌려준다."""
        title, content, kids = node
        memo = self._new_memo(title, content, parent)
        self.memos.append(memo)
        added = [memo]
        for kid in kids:
            added += self.add_tree(kid, memo["id"])
        return added
