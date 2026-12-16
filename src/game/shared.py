"""共享棋盘模式：轮流对战（回合制）与合作解谜。

与 PvpMatch（同图竞速）的区别：
- 所有玩家共用**同一张棋盘**，同一组揭开状态 / 旗标。
- 轮流模式：按回合交替操作，谁的回合谁才能点；最后清完者按"最后一次有效操作"判归属。
- 合作模式：两人操作同一张棋盘，共同达成清完即胜利，踩雷即共同失败。

纯 Python 实现，不依赖 pygame。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum

from .board import Board, CellState
from .game import Game, GameState, RevealResult


class SharedMode(Enum):
    """共享棋盘的两种玩法。"""

    TURN_BASED = "turn_based"   # 轮流：两人交替操作同一棋盘
    COOP = "coop"               # 合作：两人一起操作同一棋盘


class SharedWinner(Enum):
    """共享模式对局的结果归属。"""

    PLAYER_1 = "player_1"
    PLAYER_2 = "player_2"
    DRAW = "draw"
    COOP = "coop"        # 合作模式：两人共同胜利


@dataclass
class SharedResult:
    """一局共享模式的最终结果。"""

    winner: SharedWinner
    reason: str  # "last_move" / "coop_won" / "busted"


class SharedBoard:
    """共享棋盘：轮流或合作模式共用一个 Game 实例。"""

    def __init__(
        self,
        rows: int,
        cols: int,
        mine_count: int,
        mode: SharedMode,
        seed: int | None = None,
    ) -> None:
        """创建一局共享模式对局。"""
        self.mode = mode
        rng = random.Random(seed) if seed is not None else random.Random()
        self.game = Game(rows, cols, mine_count, rng)

        # 轮流模式：当前轮到的玩家（1 或 2）
        # 合作模式：固定为 1（谁操作都算）
        self.current_player = 1

        # 记录最后一次有效操作的玩家（用于轮流模式判归属）
        self._last_active_player = 1

        self.result: SharedResult | None = None

    # ---------- 便捷属性 ----------

    @property
    def board(self) -> Board:
        return self.game.board

    @property
    def state(self) -> GameState:
        return self.game.state

    @property
    def is_over(self) -> bool:
        return self.result is not None

    # ---------- 操作 ----------

    def reveal(self, player: int, row: int, col: int) -> RevealResult:
        """指定玩家揭开一格。

        轮流模式：只能轮到的玩家操作，否则返回空结果。
        合作模式：任意玩家都可操作。
        """
        if self.result is not None:
            return RevealResult()

        if self.mode is SharedMode.TURN_BASED and player != self.current_player:
            return RevealResult()

        result = self.game.reveal(row, col)
        self._last_active_player = player

        # 操作后判定胜负
        self._evaluate()

        # 轮流模式：有效操作后切换回合（踩雷或胜利后不再切换）
        if (
            self.mode is SharedMode.TURN_BASED
            and self.result is None
            and not self.game.is_over
        ):
            self.current_player = 2 if self.current_player == 1 else 1

        return result

    def toggle_flag(self, player: int, row: int, col: int) -> bool:
        """指定玩家插旗。规则同 reveal：轮流模式需轮到本人。"""
        if self.result is not None:
            return False

        if self.mode is SharedMode.TURN_BASED and player != self.current_player:
            return False

        changed = self.game.toggle_flag(row, col)
        if changed:
            self._last_active_player = player
        return changed

    # ---------- 胜负判定 ----------

    def _evaluate(self) -> None:
        """根据当前 Game 状态判定共享模式结果。"""
        if self.result is not None:
            return

        if self.game.state is GameState.LOST:
            if self.mode is SharedMode.COOP:
                # 合作模式：踩雷共同失败，没有赢家
                self.result = SharedResult(SharedWinner.DRAW, "busted")
            else:
                # 轮流模式：踩雷者所在方输，对方胜
                loser = self._last_active_player
                winner = 2 if loser == 1 else 1
                self.result = SharedResult(
                    SharedWinner.PLAYER_1 if winner == 1 else SharedWinner.PLAYER_2,
                    "busted",
                )
            return

        if self.game.state is GameState.WON:
            if self.mode is SharedMode.COOP:
                self.result = SharedResult(SharedWinner.COOP, "coop_won")
            else:
                # 轮流模式：最后一次有效操作者为胜方
                winner = self._last_active_player
                self.result = SharedResult(
                    SharedWinner.PLAYER_1 if winner == 1 else SharedWinner.PLAYER_2,
                    "last_move",
                )
