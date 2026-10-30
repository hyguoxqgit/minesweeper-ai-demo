"""棋盘数据与地雷布置。

本模块只负责"盘面是什么"：格子状态、布雷、周围雷数。
不含任何点击流程、胜负判定，也不依赖界面库。
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from enum import Enum


class CellState(Enum):
    """格子的可见状态。"""

    COVERED = "covered"    # 未揭开
    FLAGGED = "flagged"    # 已插旗
    REVEALED = "revealed"  # 已揭开


@dataclass
class Cell:
    """单个格子。

    is_mine:  是否为地雷
    adjacent: 周围 8 格雷数（雷格恒为 0，不参与显示）
    state:    当前可见状态
    """

    is_mine: bool = False
    adjacent: int = 0
    state: CellState = CellState.COVERED


class Board:
    """N×N（或 rows×cols）棋盘：布雷 + 计算周围雷数。

    布雷延迟到首次点击之后执行，用于保证首击安全：
    place_mines() 会排除首击格及其 8 邻域。
    """

    def __init__(
        self,
        rows: int,
        cols: int,
        mine_count: int,
        rng: random.Random | None = None,
    ) -> None:
        """创建空棋盘（此时还没有雷）。

        N×N 棋盘传入相同的 rows 与 cols，例如 Board(9, 9, 10)。
        rng 用于注入随机源，单测可传固定 seed 保证结果可复现。
        """
        if rows <= 0 or cols <= 0:
            raise ValueError("棋盘行数与列数必须为正整数")
        if not 0 < mine_count < rows * cols:
            raise ValueError("雷数必须大于 0 且小于格子总数")

        self.rows = rows
        self.cols = cols
        self.mine_count = mine_count
        self.mines_placed = False
        self._rng = rng or random.Random()
        self.grid: list[list[Cell]] = [
            [Cell() for _ in range(cols)] for _ in range(rows)
        ]

    @property
    def total_cells(self) -> int:
        """格子总数。"""
        return self.rows * self.cols

    def cell(self, row: int, col: int) -> Cell:
        """按坐标取格子。"""
        return self.grid[row][col]

    def in_bounds(self, row: int, col: int) -> bool:
        """坐标是否落在棋盘内（0 起始）。"""
        return 0 <= row < self.rows and 0 <= col < self.cols

    def neighbors(self, row: int, col: int) -> list[tuple[int, int]]:
        """返回某格周围 8 格的合法坐标（自动剔除越界格）。"""
        result: list[tuple[int, int]] = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                r, c = row + dr, col + dc
                if self.in_bounds(r, c):
                    result.append((r, c))
        return result

    def place_mines(self, safe_row: int, safe_col: int) -> None:
        """首次点击后布雷：随机撒雷，并保证 safe 格及其 8 邻域无雷。"""
        if self.mines_placed:
            raise RuntimeError("地雷已布置，不能重复布雷")
        if not self.in_bounds(safe_row, safe_col):
            raise ValueError("首击坐标越界")

        # 候选格 = 棋盘上排除首击 3×3 安全区后剩余的所有格子
        candidates = [
            (r, c)
            for r in range(self.rows)
            for c in range(self.cols)
            if max(abs(r - safe_row), abs(c - safe_col)) > 1
        ]
        if len(candidates) < self.mine_count:
            raise ValueError("棋盘过小：无法在首击周围保留安全区的同时放满地雷")

        for r, c in self._rng.sample(candidates, self.mine_count):
            self.grid[r][c].is_mine = True

        self.mines_placed = True
        self.recompute_adjacent()

    def count_adjacent_mines(self, row: int, col: int) -> int:
        """统计某格周围 8 格中的地雷数（不含自身）。"""
        return sum(1 for r, c in self.neighbors(row, col) if self.grid[r][c].is_mine)

    def recompute_adjacent(self) -> None:
        """按当前布雷结果，刷新所有格子的周围雷数。"""
        for r in range(self.rows):
            for c in range(self.cols):
                cell = self.grid[r][c]
                # 雷格不显示数字，保持 0
                cell.adjacent = 0 if cell.is_mine else self.count_adjacent_mines(r, c)
