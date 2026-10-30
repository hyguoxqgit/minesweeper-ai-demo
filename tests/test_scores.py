"""成绩存档测试：前 5 名排序、名次、持久化与脏数据容错。"""

import json

from src.game import ScoreStore


def test_add_and_persist(tmp_path):
    path = tmp_path / "best_times.json"
    store = ScoreStore(path)

    assert store.top(0) == []
    assert store.best(0) is None

    assert store.add(0, 42) == 1
    assert store.top(0) == [42]
    assert store.best(0) == 42
    assert path.exists()

    assert ScoreStore(path).top(0) == [42]


def test_rank_and_top_five_limit(tmp_path):
    store = ScoreStore(tmp_path / "scores.json")

    assert store.add(0, 30) == 1
    assert store.add(0, 20) == 1
    assert store.add(0, 35) == 3

    for seconds in (50, 40, 10, 60):
        store.add(0, seconds)

    # 只保留最快的 5 个，升序排列；60 秒被挤出榜单
    assert store.top(0) == [10, 20, 30, 35, 40]
    assert store.add(0, 60) is None


def test_scores_are_isolated_by_level(tmp_path):
    store = ScoreStore(tmp_path / "scores.json")

    store.add(0, 30)
    store.add(1, 90)

    assert store.top(0) == [30]
    assert store.top(1) == [90]
    assert store.best(2) is None


def test_corrupt_file_is_ignored(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text("这不是 JSON", encoding="utf-8")

    store = ScoreStore(path)

    assert store.top(0) == []
    assert store.add(0, 15) == 1


def test_load_filters_invalid_entries(tmp_path):
    path = tmp_path / "scores.json"
    path.write_text(
        json.dumps({"0": [5, "x", -1, 3, 9, 7, 1, 2], "1": "bad"}),
        encoding="utf-8",
    )

    store = ScoreStore(path)

    assert store.top(0) == [1, 2, 3, 5, 7]
    assert store.top(1) == []
