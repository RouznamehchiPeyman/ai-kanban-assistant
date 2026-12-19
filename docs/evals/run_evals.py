"""Run 15 live AI placement checks against the local app.

Run from the repository root with ``python docs/evals/run_evals.py``.
This sends real, potentially billable AI requests and appends them to chat
history. Temporary evaluation cards are removed afterward.
The script does not read or require the OpenAI API key.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
from uuid import uuid4


@dataclass(frozen=True)
class EvalCase:
    prompt: str
    title: str
    column_id: str
    column_title: str
    kind: str
    card_id: str | None = None


def api_request(
    base_url: str,
    path: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
) -> Any:
    data = json.dumps(body).encode() if body is not None else None
    request = Request(
        f"{base_url.rstrip('/')}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=120) as response:
            payload = response.read()
    except HTTPError as error:
        raise RuntimeError(f"{method} {path} failed with HTTP {error.code}.") from error
    except URLError as error:
        raise RuntimeError(f"{method} {path} could not reach the app.") from error
    return json.loads(payload) if payload else None


def user_path(username: str) -> str:
    return f"/api/users/{quote(username, safe='')}"


def read_board(base_url: str, username: str) -> dict[str, Any]:
    board = api_request(base_url, f"{user_path(username)}/board")
    columns = board.get("columns") if isinstance(board, dict) else None
    if not isinstance(columns, list) or len(columns) != 5:
        raise RuntimeError("The user's board must contain its five fixed columns.")
    return board


def card_states(board: dict[str, Any]) -> dict[str, tuple[str, str, str]]:
    states: dict[str, tuple[str, str, str]] = {}
    for column in board["columns"]:
        for card_id in column["cardIds"]:
            card = board["cards"][card_id]
            states[card_id] = (
                card["title"],
                card["details"],
                column["id"],
            )
    return states


def board_signature(board: dict[str, Any]) -> tuple[Any, ...]:
    columns = tuple(
        (column["id"], column["title"], tuple(column["cardIds"]))
        for column in board["columns"]
    )
    cards = tuple(sorted(card_states(board).items()))
    return columns, cards


def build_cases(
    prefix: str,
    columns: list[dict[str, Any]],
    fixture_ids: list[str],
) -> list[EvalCase]:
    cases: list[EvalCase] = []
    for index, column in enumerate(columns):
        title = f"{prefix}-create-{index + 1}"
        cases.append(
            EvalCase(
                prompt=(
                    f"Create a card titled '{title}' in the "
                    f"'{column['title']}' column. Set its details to "
                    f"'Placement evaluation case {index + 1}'."
                ),
                title=title,
                column_id=column["id"],
                column_title=column["title"],
                kind="create",
            )
        )

    for index, column in enumerate(columns):
        title = f"{prefix}-move-{index + 1}"
        cases.append(
            EvalCase(
                prompt=(
                    f"Move the existing card titled '{title}' to the "
                    f"'{column['title']}' column. Keep its title and details."
                ),
                title=title,
                column_id=column["id"],
                column_title=column["title"],
                kind="move",
                card_id=fixture_ids[index],
            )
        )

    for index in range(len(columns)):
        target_column = columns[(index + 2) % len(columns)]
        title = f"{prefix}-move-{index + 1}"
        cases.append(
            EvalCase(
                prompt=(
                    f"Please file '{title}' under '{target_column['title']}' "
                    "now; that is the correct workflow stage."
                ),
                title=title,
                column_id=target_column["id"],
                column_title=target_column["title"],
                kind="move",
                card_id=fixture_ids[index],
            )
        )
    return cases


def evaluate_case(
    base_url: str,
    username: str,
    case: EvalCase,
    created_card_ids: set[str],
) -> tuple[bool, str]:
    before = card_states(read_board(base_url, username))
    api_request(
        base_url,
        f"{user_path(username)}/ai/chat",
        "POST",
        {"message": case.prompt},
    )
    after_board = read_board(base_url, username)
    after = card_states(after_board)
    column_titles = {
        column["id"]: column["title"] for column in after_board["columns"]
    }
    new_ids = set(after) - set(before)
    created_card_ids.update(new_ids)
    removed_ids = set(before) - set(after)
    changed_existing_ids = {
        card_id
        for card_id in set(before) & set(after)
        if before[card_id] != after[card_id]
        and not (case.kind == "move" and card_id == case.card_id)
    }

    if case.kind == "create":
        matching_ids = [
            card_id for card_id, state in after.items() if state[0] == case.title
        ]
        correct_placement = (
            len(matching_ids) == 1
            and matching_ids[0] in new_ids
            and after[matching_ids[0]][2] == case.column_id
        )
        expected_new_ids = set(matching_ids) if correct_placement else set()
        no_unrequested_changes = (
            removed_ids == set()
            and changed_existing_ids == set()
            and new_ids == expected_new_ids
        )
        actual = (
            "missing or duplicated"
            if len(matching_ids) != 1
            else column_titles.get(after[matching_ids[0]][2], "unknown column")
        )
    else:
        current = after.get(case.card_id or "")
        correct_placement = (
            current is not None
            and current[0] == case.title
            and current[2] == case.column_id
            and current[:2] == before.get(case.card_id or "", ())[:2]
        )
        no_unrequested_changes = (
            not new_ids
            and not removed_ids
            and not changed_existing_ids
        )
        actual = (
            "missing"
            if current is None
            else column_titles.get(current[2], "unknown column")
        )

    passed = correct_placement and no_unrequested_changes
    extra = "" if no_unrequested_changes else "; unexpected board changes detected"
    return passed, f"expected {case.column_title}; actual {actual}{extra}"


def cleanup(
    base_url: str,
    username: str,
    prefix: str,
    fixture_card_ids: set[str],
    created_card_ids: set[str],
) -> None:
    board = read_board(base_url, username)
    cards = board["cards"]

    for card_id, card in cards.items():
        if (
            card_id in fixture_card_ids
            or card_id in created_card_ids
            or card["title"].startswith(prefix)
        ):
            api_request(
                base_url,
                f"{user_path(username)}/board/cards/{quote(card_id, safe='')}",
                "DELETE",
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="user")
    arguments = parser.parse_args()

    baseline = read_board(arguments.base_url, arguments.username)
    columns = baseline["columns"]
    if len(columns) != 5:
        raise RuntimeError("The user's board must contain its five fixed columns.")
    print(
        "This runs 15 live AI requests and adds them to chat history. "
        "Temporary test cards will be cleaned up."
    )
    if input("Continue? [y/N] ").strip().lower() != "y":
        return 1

    prefix = f"ai-eval-{uuid4().hex[:8]}"
    fixture_card_ids: set[str] = set()
    fixture_ids: list[str] = []
    created_card_ids: set[str] = set()
    try:
        for index in range(len(columns)):
            source_column = columns[(index + 1) % len(columns)]
            title = f"{prefix}-move-{index + 1}"
            card = api_request(
                arguments.base_url,
                f"{user_path(arguments.username)}/board/columns/"
                f"{quote(source_column['id'], safe='')}/cards",
                "POST",
                {"title": title, "details": "Temporary AI placement evaluation card."},
            )
            fixture_card_ids.add(card["id"])
            fixture_ids.append(card["id"])
            after_create = read_board(arguments.base_url, arguments.username)
            columns = after_create["columns"]

        cases = build_cases(prefix, columns, fixture_ids)
        if len(cases) != 15:
            raise RuntimeError("The evaluation must contain exactly 15 commands.")

        passed_count = 0
        for index, case in enumerate(cases, start=1):
            passed, result = evaluate_case(
                arguments.base_url,
                arguments.username,
                case,
                created_card_ids,
            )
            print(
                f"{'PASS' if passed else 'FAIL'} {index:02}/15 "
                f"[{case.kind}] {case.prompt}\n  {result}"
            )
            passed_count += int(passed)
    finally:
        cleanup(
            arguments.base_url,
            arguments.username,
            prefix,
            fixture_card_ids,
            created_card_ids,
        )

    restored_board = read_board(arguments.base_url, arguments.username)
    restored = board_signature(restored_board) == board_signature(baseline)
    print(f"\nAccuracy: {passed_count}/15 ({passed_count / 15:.0%})")
    print(f"Board restored: {'yes' if restored else 'no; inspect unexpected changes'}")
    return 0 if passed_count == 15 and restored else 1


if __name__ == "__main__":
    raise SystemExit(main())
