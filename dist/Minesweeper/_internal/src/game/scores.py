"""成绩存档：把各难度的最佳用时保存到 JSON，供排行榜展示。

纯 Python 实现（不依赖 pygame），便于单独测试。
"""

import json
from pathlib import Path

# 默认保存到项目根目录；测试时可传入临时路径
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "best_times.json"
MAX_ENTRIES = 5


class ScoreStore:
    """按难度维护前 5 名用时（秒），升序排列。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_PATH
        self._data: dict[str, list[int]] = {}
        self._load()

    def _load(self) -> None:
        """读取存档；文件缺失或损坏时按空记录处理。"""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return

        for key, values in raw.items():
            if not isinstance(values, list):
                continue
            cleaned = sorted(value for value in values if isinstance(value, int) and value >= 0)
            if cleaned:
                self._data[str(key)] = cleaned[:MAX_ENTRIES]

    def save(self) -> None:
        """写回 JSON；无写入权限时静默失败，不影响游戏。"""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self._data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            pass

    def top(self, level: int) -> list[int]:
        """返回指定难度的前 5 名（可能为空）。"""
        return list(self._data.get(str(level), []))

    def best(self, level: int) -> int | None:
        """指定难度的最佳用时；没有记录时返回 None。"""
        times = self.top(level)
        return times[0] if times else None

    def add(self, level: int, seconds: int) -> int | None:
        """新增一条成绩，返回从 1 开始的名次；未进前 5 返回 None。"""
        if seconds < 0:
            return None

        times = sorted(self.top(level) + [seconds])[:MAX_ENTRIES]
        if seconds not in times:
            return None

        rank = times.index(seconds) + 1
        self._data[str(level)] = times
        self.save()
        return rank

    # ---------------- PvP 战绩 ----------------

    def pvp_record(self, level: int) -> tuple[int, int]:
        """返回 (胜场, 负场)；没有记录时返回 (0, 0)。"""
        record = self._data.get(f"pvp_{level}", {})
        if not isinstance(record, dict):
            return 0, 0
        wins = record.get("wins", 0)
        losses = record.get("losses", 0)
        return (
            wins if isinstance(wins, int) and wins >= 0 else 0,
            losses if isinstance(losses, int) and losses >= 0 else 0,
        )

    def add_pvp(self, level: int, winner: int) -> None:
        """记录一场 PvP 结果：winner 为 1 或 2；以玩家 1 视角累计胜/负。"""
        key = f"pvp_{level}"
        record = self._data.get(key, {"wins": 0, "losses": 0})
        if not isinstance(record, dict):
            record = {"wins": 0, "losses": 0}

        if winner == 1:
            record["wins"] = record.get("wins", 0) + 1
        else:
            record["losses"] = record.get("losses", 0) + 1

        self._data[key] = record
        self.save()
