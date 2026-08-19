#!/usr/bin/env python3
"""Dependency-aware task state manager for long-running agents."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKLOG = ROOT / "tasks" / "backlog.yaml"  # JSON is valid YAML.
STATE = ROOT / "tasks" / "state.json"
VALID_STATUSES = {"pending", "in_progress", "blocked", "completed"}
REQUIRED = {
    "id",
    "title",
    "phase",
    "milestone",
    "workstream",
    "priority",
    "depends_on",
    "description",
    "acceptance",
    "validation",
    "artifacts",
}


def now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise SystemExit(f"Missing required file: {path}") from None
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON/YAML-subset in {path}: {exc}") from None


def load_backlog() -> list[dict[str, Any]]:
    tasks = load_json(BACKLOG)
    if not isinstance(tasks, list):
        raise SystemExit("Backlog root must be a list")
    return tasks


def load_state(tasks: list[dict[str, Any]]) -> dict[str, Any]:
    if STATE.exists():
        state = load_json(STATE)
    else:
        state = {"version": 1, "updated_at": now(), "tasks": {}}
    entries = state.setdefault("tasks", {})
    for task in tasks:
        entries.setdefault(task["id"], {"status": "pending", "notes": []})
    return state


def save_state(state: dict[str, Any]) -> None:
    state["updated_at"] = now()
    STATE.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def index(tasks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {task["id"]: task for task in tasks}


def validate_tasks(tasks: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    ids: list[str] = []
    for number, task in enumerate(tasks, 1):
        if not isinstance(task, dict):
            errors.append(f"Task #{number} is not a mapping")
            continue
        missing = REQUIRED - set(task)
        if missing:
            errors.append(f"{task.get('id', f'#{number}')} missing: {sorted(missing)}")
        task_id = task.get("id")
        if not isinstance(task_id, str) or not task_id:
            errors.append(f"Task #{number} has invalid id")
        else:
            ids.append(task_id)
        if not isinstance(task.get("depends_on"), list):
            errors.append(f"{task_id}: depends_on must be a list")
        for key in ("acceptance", "validation"):
            value = task.get(key)
            if not isinstance(value, list) or not value or not all(isinstance(x, str) and x for x in value):
                errors.append(f"{task_id}: {key} must be a non-empty string list")
    duplicates = sorted({task_id for task_id in ids if ids.count(task_id) > 1})
    if duplicates:
        errors.append(f"Duplicate task IDs: {duplicates}")
    id_set = set(ids)
    for task in tasks:
        for dependency in task.get("depends_on", []):
            if dependency not in id_set:
                errors.append(f"{task.get('id')}: unknown dependency {dependency}")
            if dependency == task.get("id"):
                errors.append(f"{task.get('id')}: self dependency")

    graph = {task["id"]: task.get("depends_on", []) for task in tasks if "id" in task}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(task_id: str, trail: list[str]) -> None:
        if task_id in visiting:
            errors.append("Dependency cycle: " + " -> ".join(trail + [task_id]))
            return
        if task_id in visited or task_id not in graph:
            return
        visiting.add(task_id)
        for dependency in graph[task_id]:
            visit(dependency, trail + [task_id])
        visiting.remove(task_id)
        visited.add(task_id)

    for task_id in graph:
        visit(task_id, [])
    return errors


def status_of(state: dict[str, Any], task_id: str) -> str:
    return state["tasks"].get(task_id, {}).get("status", "pending")


def is_ready(task: dict[str, Any], state: dict[str, Any]) -> bool:
    return status_of(state, task["id"]) == "pending" and all(
        status_of(state, dependency) == "completed" for dependency in task["depends_on"]
    )


def print_task(task: dict[str, Any], state: dict[str, Any], verbose: bool = False) -> None:
    entry = state["tasks"][task["id"]]
    ready = " ready" if is_ready(task, state) else ""
    print(
        f"{task['id']:7} {entry['status']:11}{ready:6} "
        f"P{task['phase']} {task['priority']:3} {task['workstream']:12} {task['title']}"
    )
    if verbose:
        print(f"  milestone: {task['milestone']}")
        print(f"  depends: {', '.join(task['depends_on']) or '-'}")
        print(f"  {task['description']}")
        print("  acceptance:")
        for item in task["acceptance"]:
            print(f"    - {item}")
        print("  validation:")
        for item in task["validation"]:
            print(f"    $ {item}")
        if entry.get("blocker"):
            print(f"  blocker: {entry['blocker']}")
        for note in entry.get("notes", []):
            print(f"  note [{note['at']}]: {note['text']}")


def get_task(task_id: str, tasks_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    try:
        return tasks_by_id[task_id]
    except KeyError:
        raise SystemExit(f"Unknown task: {task_id}") from None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate")
    list_parser = sub.add_parser("list")
    list_parser.add_argument("--milestone")
    list_parser.add_argument("--status", choices=sorted(VALID_STATUSES))
    sub.add_parser("ready")
    show = sub.add_parser("show")
    show.add_argument("task_id")
    for command in ("start", "complete", "unblock"):
        child = sub.add_parser(command)
        child.add_argument("task_id")
    block = sub.add_parser("block")
    block.add_argument("task_id")
    block.add_argument("reason")
    note = sub.add_parser("note")
    note.add_argument("task_id")
    note.add_argument("text")
    add = sub.add_parser("add")
    add.add_argument("path", type=Path)
    args = parser.parse_args()

    tasks = load_backlog()
    errors = validate_tasks(tasks)
    if errors:
        print("Backlog validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    state = load_state(tasks)
    tasks_by_id = index(tasks)

    if args.command == "validate":
        unknown_state = sorted(set(state["tasks"]) - set(tasks_by_id))
        bad_statuses = sorted(
            task_id for task_id, entry in state["tasks"].items() if entry.get("status") not in VALID_STATUSES
        )
        if unknown_state or bad_statuses:
            if unknown_state:
                print(f"Unknown state task IDs: {unknown_state}", file=sys.stderr)
            if bad_statuses:
                print(f"Invalid state statuses: {bad_statuses}", file=sys.stderr)
            return 1
        save_state(state)
        print(f"OK: {len(tasks)} tasks, acyclic dependencies, valid state")
        return 0

    if args.command == "list":
        selected = tasks
        if args.milestone:
            selected = [task for task in selected if task["milestone"] == args.milestone]
        if args.status:
            selected = [task for task in selected if status_of(state, task["id"]) == args.status]
        for task in sorted(selected, key=lambda item: (-item["priority"], item["id"])):
            print_task(task, state)
        return 0

    if args.command == "ready":
        ready = sorted((task for task in tasks if is_ready(task, state)), key=lambda item: (-item["priority"], item["id"]))
        for task in ready:
            print_task(task, state)
        if not ready:
            print("No ready tasks")
        return 0

    if args.command == "show":
        print_task(get_task(args.task_id, tasks_by_id), state, verbose=True)
        return 0

    if args.command == "add":
        incoming = load_json(args.path)
        if isinstance(incoming, dict):
            incoming = [incoming]
        if not isinstance(incoming, list):
            raise SystemExit("Add file must contain a task mapping or task list")
        combined = tasks + incoming
        add_errors = validate_tasks(combined)
        if add_errors:
            print("Cannot add tasks:", file=sys.stderr)
            for error in add_errors:
                print(f"- {error}", file=sys.stderr)
            return 1
        BACKLOG.write_text(json.dumps(combined, indent=2) + "\n")
        updated_state = load_state(combined)
        save_state(updated_state)
        print(f"Added {len(incoming)} task(s)")
        return 0

    task = get_task(args.task_id, tasks_by_id)
    entry = state["tasks"][task["id"]]

    if args.command == "start":
        if not is_ready(task, state):
            unmet = [dependency for dependency in task["depends_on"] if status_of(state, dependency) != "completed"]
            raise SystemExit(f"Task is not ready; unmet dependencies: {unmet or 'status is not pending'}")
        entry.update(status="in_progress", started_at=now())
        entry.pop("blocker", None)
    elif args.command == "complete":
        if entry["status"] != "in_progress":
            raise SystemExit("Only an in-progress task can be completed")
        if not entry.get("notes"):
            raise SystemExit("Record validation evidence with the note command before completion")
        entry.update(status="completed", completed_at=now())
        entry.pop("blocker", None)
    elif args.command == "block":
        if entry["status"] not in {"pending", "in_progress"}:
            raise SystemExit("Only a pending or in-progress task can be blocked")
        entry.update(status="blocked", blocker=args.reason, blocked_at=now())
    elif args.command == "unblock":
        if entry["status"] != "blocked":
            raise SystemExit("Task is not blocked")
        entry.update(status="pending")
        entry.pop("blocker", None)
    elif args.command == "note":
        entry.setdefault("notes", []).append({"at": now(), "text": args.text})
    save_state(state)
    print_task(task, state, verbose=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
