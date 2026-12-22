"""Run 15 live AI placement checks against the local app.

Run from the repository root with
``python docs/evals/run_evals.py --username <your username>``.
It asks for the password, signs in, and runs the checks on a temporary board
that is deleted afterward with its cards and chat history. This sends real,
potentially billable AI requests. The script does not read or require the
OpenAI API key.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from getpass import getpass
from http.cookiejar import CookieJar
import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4

# Keeps the session cookie from sign-in for the later requests.
OPENER = build_opener(HTTPCookieProcessor(CookieJar()))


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
        with OPENER.open(request, timeout=120) as response:
            payload = response.read()
    except HTTPError as error:
        if error.code == 429:
            wait = int(error.headers["Retry-After"])
            print(f"AI rate limit reached; waiting {wait} seconds.")
            time.sleep(wait)
            return api_request(base_url, path, method, body)
        raise RuntimeError(f"{method} {path} failed with HTTP {error.code}.") from error
    except URLError as error:
        raise RuntimeError(f"{method} {path} could not reach the app.") from error
    return json.loads(payload) if payload else None


def board_path(board_id: str) -> str:
    return f"/api/boards/{quote(board_id, safe='')}"


def read_board(base_url: str, board_id: str) -> dict[str, Any]:
    return api_request(base_url, board_path(board_id))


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
    board_id: str,
    case: EvalCase,
) -> tuple[bool, str]:
    before = card_states(read_board(base_url, board_id))
    api_request(
        base_url,
        f"{board_path(board_id)}/ai/chat",
        "POST",
        {"message": case.prompt},
    )
    after_board = read_board(base_url, board_id)
    after = card_states(after_board)
    column_titles = {
        column["id"]: column["title"] for column in after_board["columns"]
    }
    new_ids = set(after) - set(before)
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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", required=True)
    arguments = parser.parse_args()
    base_url = arguments.base_url

    api_request(
        base_url,
        "/api/auth/login",
        "POST",
        {"username": arguments.username, "password": getpass("Password: ")},
    )
    print(
        "This creates a temporary board, runs 15 live AI requests on it, and "
        "then deletes the board."
    )
    if input("Continue? [y/N] ").strip().lower() != "y":
        return 1

    prefix = f"ai-eval-{uuid4().hex[:8]}"
    board_id = api_request(base_url, "/api/boards", "POST", {"title": prefix})["id"]
    passed_count = 0
    try:
        columns = read_board(base_url, board_id)["columns"]
        fixture_ids: list[str] = []
        for index in range(len(columns)):
            source_column = columns[(index + 1) % len(columns)]
            card = api_request(
                base_url,
                f"{board_path(board_id)}/columns/"
                f"{quote(source_column['id'], safe='')}/cards",
                "POST",
                {
                    "title": f"{prefix}-move-{index + 1}",
                    "details": "Temporary AI placement evaluation card.",
                },
            )
            fixture_ids.append(card["id"])

        cases = build_cases(prefix, columns, fixture_ids)
        if len(cases) != 15:
            raise RuntimeError("The evaluation must contain exactly 15 commands.")

        for index, case in enumerate(cases, start=1):
            passed, result = evaluate_case(base_url, board_id, case)
            print(
                f"{'PASS' if passed else 'FAIL'} {index:02}/15 "
                f"[{case.kind}] {case.prompt}\n  {result}"
            )
            passed_count += int(passed)
    finally:
        api_request(base_url, board_path(board_id), "DELETE")

    print(f"\nAccuracy: {passed_count}/15 ({passed_count / 15:.0%})")
    return 0 if passed_count == 15 else 1


if __name__ == "__main__":
    raise SystemExit(main())
