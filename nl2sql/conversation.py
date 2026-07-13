"""Conversation history management for multi-turn dialogue."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ConversationTurn:
    """A single turn in the conversation."""

    question: str
    table: str
    query_type: str
    field: str | None = None
    product_name: str | None = None
    brand: str | None = None
    operator: str | None = None
    value: Any = None
    sql: str = ""
    answer: str = ""
    # ── 追问缩窄用 ──
    result_models: list[str] | None = None   # 本轮结果的 model_name 列表
    active_conditions: list[dict] | None = None  # 累积的筛选条件栈

    @property
    def summary(self) -> str:
        parts = [f"查询{self.table}"]
        if self.product_name:
            parts.append(f"商品'{self.product_name}'")
        if self.brand:
            parts.append(f"品牌'{self.brand}'")
        if self.field:
            parts.append(f"字段'{self.field}'")
        parts.append(f"类型'{self.query_type}'")
        return "，".join(parts)

    @property
    def is_narrowable(self) -> bool:
        """本轮结果是否可用于后续缩窄追问"""
        return (
            self.query_type in ("multi_filter", "filter", "brand_search", "follow_up")
            and self.result_models is not None
            and len(self.result_models) > 0
        )


class ConversationHistory:
    """Manages multi-turn conversation context."""

    def __init__(self, max_turns: int = 10) -> None:
        self.turns: list[ConversationTurn] = []
        self.max_turns = max_turns

    # -- properties --------------------------------------------------

    @property
    def last_turn(self) -> ConversationTurn | None:
        return self.turns[-1] if self.turns else None

    @property
    def last_table(self) -> str | None:
        if self.last_turn:
            return self.last_turn.table
        return None

    @property
    def last_product(self) -> str | None:
        if self.last_turn:
            return self.last_turn.product_name
        return None

    @property
    def last_brand(self) -> str | None:
        if self.last_turn:
            return self.last_turn.brand
        return None

    # -- mutation ----------------------------------------------------

    def add(self, turn: ConversationTurn) -> None:
        self.turns.append(turn)
        if len(self.turns) > self.max_turns:
            self.turns.pop(0)

    def clear(self) -> None:
        self.turns.clear()

    # -- helpers -----------------------------------------------------

    def to_llm_context(self) -> str:
        """Format recent conversation for LLM prompt injection."""
        if not self.turns:
            return ""
        recent = self.turns[-5:] if len(self.turns) > 5 else self.turns
        lines = ["## 对话历史（最近几轮）"]
        for i, turn in enumerate(recent):
            lines.append(f"用户第{i+1}轮：{turn.question}")
            lines.append(f"系统回复第{i+1}轮：{turn.answer[:200]}")
        lines.append(
            "如果当前问题是追问、对比或进一步筛选，请结合历史语境理解用户意图。"
        )
        return "\n".join(lines)

    # -- dunder ------------------------------------------------------

    def __len__(self) -> int:
        return len(self.turns)

    def __bool__(self) -> bool:
        return len(self.turns) > 0
