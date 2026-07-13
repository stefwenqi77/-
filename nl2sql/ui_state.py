"""Pure session-state helpers shared by the Streamlit UI modes."""
from __future__ import annotations

from collections.abc import MutableMapping
from typing import Any


VALID_DATA_SOURCES = {"demo", "official"}


def normalize_source(value: str) -> str:
    normalized = str(value).strip().lower()
    return normalized if normalized in VALID_DATA_SOURCES else "demo"


def initialize_ui_state(
    state: MutableMapping[str, Any],
    default_source: str,
) -> str:
    default_source = normalize_source(default_source)
    state.setdefault("data_source_setting", default_source)
    state.setdefault("data_source_selector", state["data_source_setting"])
    return normalize_source(state["data_source_setting"])


def apply_source_selection(state: MutableMapping[str, Any]) -> str:
    selected = normalize_source(state.get("data_source_selector", "demo"))
    state["data_source_setting"] = selected
    return selected


def mode_key(source: str, name: str) -> str:
    return f"{normalize_source(source)}_{name}"


def query_widget_key(source: str, revision: int = 0) -> str:
    return f"_{mode_key(source, 'query_text')}_{max(0, int(revision))}"


def current_query_widget_key(state: MutableMapping[str, Any], source: str) -> str:
    revision = int(state.get(mode_key(source, "query_revision"), 0))
    return query_widget_key(source, revision)


def fill_query_draft(
    state: MutableMapping[str, Any],
    source: str,
    question: str,
) -> None:
    value = str(question)
    state[mode_key(source, "query_text")] = value
    state[current_query_widget_key(state, source)] = value
    state[mode_key(source, "focus_query")] = True


def select_example_question(
    state: MutableMapping[str, Any],
    source: str,
    question: str,
) -> None:
    revision_key = mode_key(source, "query_revision")
    state[revision_key] = int(state.get(revision_key, 0)) + 1
    fill_query_draft(state, source, question)


def prepare_query_draft(state: MutableMapping[str, Any], source: str) -> str:
    widget_key = current_query_widget_key(state, source)
    draft_key = mode_key(source, "query_text")
    state.setdefault(widget_key, str(state.get(draft_key, "")))
    state.setdefault(draft_key, str(state.get(widget_key, "")))
    return str(state[widget_key])


def persist_query_draft(state: MutableMapping[str, Any], source: str) -> str:
    widget_key = current_query_widget_key(state, source)
    value = str(state.get(widget_key, ""))
    state[mode_key(source, "query_text")] = value
    return value
