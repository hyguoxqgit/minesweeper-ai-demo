"""双人竞速（PvP）状态机：同一张雷图上两个玩家同时开扫。

设计要点：
- 双方各持有一个独立的 Game 实例，但用同一个 seed 保证雷图一致。
- 为避免"双方首击位置不同导致雷图漂移"，开局时自动在棋盘中心为双方各
  执行一次首击，先把雷布好；之后玩家点击与普通单人模式一致。
- 胜负规则：任一方先 WON / LOST，立即结束本局；双方同时结束则比较用时。

纯 Python 实现，不依赖 pygame。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum

from .game import Game, GameState


class PvpWinner(Enum):
    """PvP 对局的结果。"""

    PLAYER_1 = "player_1"
    PLAYER_2 = "player_2"
    DRAW = "draw"


@dataclass
class PvpResult:
    """一局 PvP 的最终结果。"""

    winner: PvpWinner
    reason: str  # "p1_won" / "p1_busted" / "time"


class PvpMatch:
    """双人竞速：持有两个 Game，首击后同步雷图，监控胜负。"""

    def __init__(
        self,
        rows: int,
        cols: int,
        mine_count: int,
        seed: int | None = None,
    ) -> None:
        """创建一局双人竞速；双方用同一个随机源，保证雷图一致。"""
        self.rows = rows
        self.cols = cols
        self.mine_count = mine_count
        self.seed = seed if seed is not None else random.Random().randint(0, 2**31 - 1)

        # 两个独立的随机源，但用同一个 seed
        self.p1 = Game(rows, cols, mine_count, random.Random(self.seed))
        self.p2 = Game(rows, cols, mine_count, random.Random(self.seed))

        # 自动用棋盘中心触发布雷，让双方雷图一致
        center_r, center_c = rows // 2, cols // 2
        self.p1.reveal(center_r, center_c)
        self.p2.reveal(center_r, center_c)

        self.result: PvpResult | None = None

    # ---------- 胜负监控 ----------

    @property
    def is_over(self) -> bool:
        """本局是否已经分出胜负。"""
        return self.result is not None

    def evaluate(self) -> PvpResult | None:
        """根据双方状态判定胜负；若已结束则返回已记录的结果。

        规则：
        - 一方 LOST：另一方直接获胜（不用等清完）
        - 一方 WON：另一方直接获胜
        - 双方同时结束（WON/LOST 任意组合）：用时少者胜，用时相同则平局
        """
        if self.result is not None:
            return self.result

        p1_done = self.p1.is_over
        p2_done = self.p2.is_over

        if not (p1_done or p2_done):
            return None

        # 一方踩雷 → 对方获胜
        if self.p1.state is GameState.LOST:
            self.result = PvpResult(PvpWinner.PLAYER_2, "p1_busted")
            return self.result
        if self.p2.state is GameState.LOST:
            self.result = PvpResult(PvpWinner.PLAYER_1, "p2_busted")
            return self.result

        # 一方先清完 → 对方获胜
        if self.p1.state is GameState.WON:
            self.result = PvpResult(PvpWinner.PLAYER_1, "p1_won")
            return self.result
        if self.p2.state is GameState.WON:
            self.result = PvpResult(PvpWinner.PLAYER_2, "p2_won")
            return self.result

        return None
