"""游戏流程控制：揭开、BFS 展开空白区、插旗、胜负判定。

依赖 board.py 的盘面数据，自身不依赖任何界面库。
状态机：READY（未首击）-> PLAYING -> WON / LOST。
"""

from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field
from enum import Enum

from .board import Board, CellState


class GameState(Enum):
    """整局游戏的状态。"""

    READY = "ready"      # 尚未进行首次点击
    PLAYING = "playing"  # 进行中
    WON = "won"          # 胜利
    LOST = "lost"        # 失败


@dataclass
class RevealResult:
    """一次揭开操作的结果，供界面层决定重绘范围。

    revealed: 本次被揭开的非雷格坐标列表（按揭开顺序）
    hit_mine: 本次点击是否踩到地雷
    """

    revealed: list[tuple[int, int]] = field(default_factory=list)
    hit_mine: bool = False


class Game:
    """一局扫雷：组合 Board 并维护状态、插旗数与胜负。"""

    def __init__(
        self,
        rows: int,
        cols: int,
        mine_count: int,
        rng: random.Random | None = None,
    ) -> None:
        """创建一局游戏，盘面尚未布雷。"""
        self.board = Board(rows, cols, mine_count, rng)
        self.state = GameState.READY

    # ---------- 只读状态 ----------

    @property
    def is_over(self) -> bool:
        """是否已经分出胜负。"""
        return self.state in (GameState.WON, GameState.LOST)

    @property
    def flagged_count(self) -> int:
        """当前插旗数量。"""
        return sum(
            1
            for row in self.board.grid
            for cell in row
            if cell.state is CellState.FLAGGED
        )

    @property
    def revealed_count(self) -> int:
        """已揭开的非雷格数量，用于胜利判定。"""
        return sum(
            1
            for row in self.board.grid
            for cell in row
            if cell.state is CellState.REVEALED and not cell.is_mine
        )

    @property
    def remaining_mines(self) -> int:
        """剩余雷数 = 总雷数 - 插旗数（可能为负，表示旗插多了）。"""
        return self.board.mine_count - self.flagged_count

    # ---------- 操作 ----------

    def reveal(self, row: int, col: int) -> RevealResult:
        """左键揭开一个格子。

        - 首次揭开时才布雷（保证首击安全），随后进入 PLAYING
        - 揭开的格子是 0 时，用队列 BFS 连带揭开周围区域
        - 踩雷则立即进入 LOST 并终止展开
        """
        result = RevealResult()

        # 已结束、越界、格子不可揭开（已插旗 / 已揭开）都直接忽略
        if self.is_over or not self.board.in_bounds(row, col):
            return result
        target = self.board.cell(row, col)
        if target.state is not CellState.COVERED:
            return result

        # 首击：先布雷（排除点击格 3×3），再进入进行中
        if self.state is GameState.READY:
            self.board.place_mines(row, col)
            self.state = GameState.PLAYING

        queue: deque[tuple[int, int]] = deque([(row, col)])
        while queue:
            r, c = queue.popleft()
            cell = self.board.cell(r, c)

            # 可能被重复入队，出队时再确认状态
            if cell.state is not CellState.COVERED:
                continue

            if cell.is_mine:
                cell.state = CellState.REVEALED
                result.hit_mine = True
                break

            cell.state = CellState.REVEALED
            result.revealed.append((r, c))

            # 空白格（周围无雷）才向外扩散
            if cell.adjacent == 0:
                for nr, nc in self.board.neighbors(r, c):
                    neighbor = self.board.cell(nr, nc)
                    if neighbor.state is CellState.COVERED and not neighbor.is_mine:
                        queue.append((nr, nc))

        if result.hit_mine:
            self.state = GameState.LOST
        else:
            self._check_win()
        return result

    def toggle_flag(self, row: int, col: int) -> bool:
        """右键在未揭开格上插旗 / 取消插旗。

        返回是否发生了状态变化；已揭开格、越界、游戏结束后均返回 False。
        """
        if self.is_over or not self.board.in_bounds(row, col):
            return False

        cell = self.board.cell(row, col)
        if cell.state is CellState.COVERED:
            cell.state = CellState.FLAGGED
            return True
        if cell.state is CellState.FLAGGED:
            cell.state = CellState.COVERED
            return True
        return False

    def chord(self, row: int, col: int) -> RevealResult:
        """双击已揭开的数字格：周围旗数等于该数字时，揭开其余邻格。

        仅对已揭开且周围有雷的数字格生效；旗帜数不匹配时不做任何事。
        展开过程中踩到雷则立即判负。
        """
        result = RevealResult()
        if self.is_over or not self.board.in_bounds(row, col):
            return result

        cell = self.board.cell(row, col)
        if cell.state is not CellState.REVEALED or cell.adjacent == 0:
            return result

        neighbors = self.board.neighbors(row, col)
        flags = sum(
            1 for r, c in neighbors if self.board.cell(r, c).state is CellState.FLAGGED
        )
        if flags != cell.adjacent:
            return result

        for r, c in neighbors:
            if self.board.cell(r, c).state is not CellState.COVERED:
                continue
            outcome = self.reveal(r, c)
            result.revealed.extend(outcome.revealed)
            if outcome.hit_mine:
                result.hit_mine = True
                break
        return result

    def _check_win(self) -> None:
        """所有非雷格都被揭开即胜利，并把剩余地雷自动插旗。"""
        non_mine_total = self.board.total_cells - self.board.mine_count
        if self.revealed_count != non_mine_total:
            return

        self.state = GameState.WON
        for row in self.board.grid:
            for cell in row:
                if cell.is_mine and cell.state is CellState.COVERED:
                    cell.state = CellState.FLAGGED
