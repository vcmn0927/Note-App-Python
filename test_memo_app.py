"""
메모 저장(memo_store.py)과 연관성 분석(relation.py) 테스트.
실행:  python3 -m unittest test_memo_app.py -v
"""

import json
import os
import tempfile
import unittest

from memo_store import MemoStore
from mindmap import is_close_in_tree, parent_map, place_child, radial_layout
from relation import RelationEngine, stem, tokenize


class MemoStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "notes.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_convert_original_format(self):
        """원본 앱 형식 {"제목": "내용"} 을 자동으로 변환"""
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"장보기": "우유, 계란", "과제": "DB 리포트"}, f)
        store = MemoStore(self.path)
        self.assertEqual(sorted(m["title"] for m in store.memos), ["과제", "장보기"])

    def test_edit_is_saved(self):
        """[원본 버그] 저장한 메모를 고쳐도 저장되지 않던 문제"""
        store = MemoStore(self.path)
        memo = store.add("제목", "처음 내용")
        store.update(memo["id"], "제목", "고친 내용")
        self.assertEqual(MemoStore(self.path).get(memo["id"])["content"], "고친 내용")

    def test_same_title_not_overwritten(self):
        """[원본 버그] 같은 제목으로 저장하면 이전 메모가 사라지던 문제"""
        store = MemoStore(self.path)
        store.add("회의", "첫 번째")
        store.add("회의", "두 번째")
        self.assertEqual(len(MemoStore(self.path).memos), 2)

    def test_korean_readable_in_file(self):
        """[원본 버그] 한글이 \\uXXXX 로 저장되던 문제"""
        MemoStore(self.path).add("한글", "메모 내용")
        with open(self.path, encoding="utf-8") as f:
            self.assertIn("메모 내용", f.read())

    def test_empty_and_delete(self):
        store = MemoStore(self.path)
        with self.assertRaises(ValueError):
            store.add("  ", "  ")
        memo = store.add("", "제목 없이 내용만")
        self.assertEqual(memo["title"], "제목 없음")
        self.assertTrue(store.delete(memo["id"]))
        self.assertFalse(store.delete(memo["id"]))

    def test_broken_file(self):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write("{ 깨진 파일")
        self.assertEqual(MemoStore(self.path).memos, [])


class MindMapStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoStore(os.path.join(self.tmp.name, "notes.json"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_branch_and_delete_reattaches_children(self):
        root = self.store.add("뮤지컬", "")
        mid = self.store.add("보고 싶은 작품", "", parent=root["id"])
        leaf = self.store.add("레미제라블", "", parent=mid["id"])
        self.store.delete(mid["id"])                       # 가운데 가지를 지우면
        self.assertEqual(self.store.get(leaf["id"])["parent"], root["id"])   # 아래 가지는 위로 이어짐

    def test_positions_saved(self):
        memo = self.store.add("아이디어", "", x=10, y=20)
        self.store.set_positions({memo["id"]: (33.333, -5)})
        reloaded = MemoStore(self.store.path).get(memo["id"])
        self.assertEqual((reloaded["x"], reloaded["y"]), (33.3, -5))

    def test_add_to_missing_parent(self):
        with self.assertRaises(KeyError):
            self.store.add("고아", "", parent="없는id")


class MindMapLayoutTest(unittest.TestCase):
    def setUp(self):
        # 나무 두 개: a(b, c(d)) / e(f)
        self.memos = [{"id": i, "parent": p} for i, p in
                      [("a", None), ("b", "a"), ("c", "a"), ("d", "c"), ("e", None), ("f", "e")]]
        self.parents = parent_map(self.memos)

    def test_radial_layout_no_overlap(self):
        pos = radial_layout(self.memos)
        self.assertEqual(set(pos), {"a", "b", "c", "d", "e", "f"})
        points = list(pos.values())
        for i in range(len(points)):
            for j in range(i + 1, len(points)):
                dist = ((points[i][0] - points[j][0]) ** 2 + (points[i][1] - points[j][1]) ** 2) ** 0.5
                self.assertGreater(dist, 40)

    def test_place_child_away_from_others(self):
        pos = radial_layout(self.memos)
        x, y = place_child("d", pos, self.parents)
        nearest = min(((x - px) ** 2 + (y - py) ** 2) ** 0.5 for px, py in pos.values())
        self.assertGreater(nearest, 60)

    def test_close_in_tree(self):
        self.assertTrue(is_close_in_tree("b", "c", self.parents))    # 형제
        self.assertTrue(is_close_in_tree("a", "d", self.parents))    # 할아버지-손자
        self.assertFalse(is_close_in_tree("b", "d", self.parents))   # 삼촌-조카
        self.assertFalse(is_close_in_tree("d", "f", self.parents))   # 다른 나무


class RelationTest(unittest.TestCase):
    def setUp(self):
        self.memos = [
            {"id": "a", "title": "SQL 조인", "content": "INNER JOIN과 LEFT JOIN 차이. 조인 조건을 확인하기."},
            {"id": "b", "title": "DB 과제", "content": "조인 쿼리를 써서 테이블을 합치는 과제를 했다."},
            {"id": "c", "title": "제주 여행", "content": "렌터카 예약하고 한라산 등산 준비."},
            {"id": "d", "title": "여행 경비", "content": "제주 렌터카와 숙소 비용 나누기."},
        ]
        self.engine = RelationEngine(self.memos)

    def test_stem_and_tokenize(self):
        self.assertEqual(stem("회의를"), "회의")
        self.assertEqual(stem("공부했다"), "공부")
        self.assertEqual(stem("회의"), "회의")            # 2글자는 그대로 (회의 → 회 X)
        self.assertEqual(tokenize("오늘 데이터베이스 과제를 했다"), ["데이터베이스", "과제"])

    def test_similar_memos_score_higher(self):
        e = self.engine
        self.assertGreater(e.similarity("a", "b"), e.similarity("a", "c"))
        self.assertGreater(e.similarity("c", "d"), e.similarity("b", "d"))

    def test_recommend_while_typing(self):
        results = self.engine.recommend("조인 쿼리 다시 공부")
        self.assertEqual({r[0] for r in results[:2]}, {"a", "b"})
        self.assertIn("조인", results[0][2])               # 공통 키워드로 이유 표시
        self.assertEqual(self.engine.recommend(""), [])

    def test_related_excludes_self(self):
        self.assertNotIn("a", [r[0] for r in self.engine.related("a")])

    def test_topics(self):
        groups = self.engine.topics()
        as_sets = [set(g["ids"]) for g in groups if not g.get("others")]
        self.assertIn({"a", "b"}, as_sets)
        self.assertIn({"c", "d"}, as_sets)

    def test_merge_text(self):
        merged = self.engine.merge_text(["a", "b"])
        self.assertIn("■ SQL 조인", merged)
        self.assertIn("■ DB 과제", merged)

    def test_empty(self):
        engine = RelationEngine([])
        self.assertEqual(engine.topics(), [])
        self.assertEqual(engine.recommend("아무 말"), [])


if __name__ == "__main__":
    unittest.main()
