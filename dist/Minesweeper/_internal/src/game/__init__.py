"""扫雷核心逻辑层：纯 Python 实现，不依赖 pygame 等界面库。"""

from .board import Board, Cell, CellState
from .game import Game, GameState, RevealResult
from .netplay import NetplayGuest, NetplayHost, NetplayMessage
from .pvp import PvpMatch, PvpResult, PvpWinner
from .scores import ScoreStore
from .shared import SharedBoard, SharedMode, SharedResult, SharedWinner

__all__ = [
    "Board",
    "Cell",
    "CellState",
    "Game",
    "GameState",
    "RevealResult",
    "NetplayGuest",
    "NetplayHost",
    "NetplayMessage",
    "PvpMatch",
    "PvpResult",
    "PvpWinner",
    "ScoreStore",
    "SharedBoard",
    "SharedMode",
    "SharedResult",
    "SharedWinner",
]
