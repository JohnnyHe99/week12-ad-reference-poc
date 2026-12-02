"""Persist a LangGraph review of the existing reference and treatment workers."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
from typing import Literal, TypedDict

from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from ad_pipeline import run_worker, text_field


class ReviewState(TypedDict):
    brief: dict
    reference: dict
    reference_analysis: dict
    treatment: dict
    qa: dict
    revision: int
    decisions: list[dict]
    status: str


def analyze_reference(state):
    return {"reference_analysis": run_worker("reference", {"reference": state["reference"]})}


def draft_treatment(state):
    inputs = {"brief": state["brief"], "reference_analysis": state["reference_analysis"]}
    return {"treatment": run_worker("treatment", inputs)}


def evaluate_treatment(state):
    inputs = {"reference_analysis": state["reference_analysis"], "treatment": state["treatment"]}
    return {"qa": run_worker("qa", inputs)}


def available_decisions(state):
    return ["approve", "revise", "reject"] if state["qa"]["status"] == "pass" else ["revise", "reject"]


def review_treatment(state) -> Command[Literal["optimizer", "__end__"]]:
    decision = interrupt({
        "revision": state["revision"],
        "reference_analysis": state["reference_analysis"],
        "treatment": state["treatment"],
        "qa": state["qa"],
        "available_decisions": available_decisions(state),
    })
    action = decision["action"]
    if action not in available_decisions(state) or decision["revision"] != state["revision"]:
        raise ValueError("The decision does not apply to this revision.")
    history = [*state["decisions"], decision]
    if action == "revise":
        return Command(update={"decisions": history}, goto="optimizer")
    status = "approved" if action == "approve" else "rejected"
    return Command(update={"decisions": history, "status": status}, goto=END)


def apply_revision(state):
    decision = state["decisions"][-1]
    treatment = state["treatment"]
    shots = list(treatment["shots"])
    index = decision["shot"] - 1
    shots[index] = {**shots[index], "direction": decision["direction"]}
    return {"treatment": {**treatment, "shots": shots}, "revision": state["revision"] + 1}


def build_graph(checkpointer):
    graph = StateGraph(ReviewState)
    graph.add_node("reference", analyze_reference)
    graph.add_node("draft", draft_treatment)
    graph.add_node("evaluator", evaluate_treatment)
    graph.add_node("human_review", review_treatment)
    graph.add_node("optimizer", apply_revision)
    graph.add_edge(START, "reference")
    graph.add_edge("reference", "draft")
    graph.add_edge("draft", "evaluator")
    graph.add_edge("evaluator", "human_review")
    graph.add_edge("optimizer", "evaluator")
    return graph.compile(checkpointer=checkpointer)


def review_decision(args, state):
    if args.revision != state["revision"]:
        raise ValueError(f"Current revision is {state['revision']}. Read status before deciding.")
    if args.action not in available_decisions(state):
        raise ValueError("Approval requires a passing automated evaluation.")
    result = {"revision": args.revision, "action": args.action}
    if args.note is not None or args.action in ("revise", "reject"):
        result["note"] = text_field(args.note, "--note")
    if args.action == "revise":
        if args.shot is None or not 1 <= args.shot <= len(state["treatment"]["shots"]):
            raise ValueError("--shot: select a one-based shot number from the review.")
        direction = text_field(args.direction, "--direction")
        if direction == state["treatment"]["shots"][args.shot - 1]["direction"]:
            raise ValueError("--direction: provide a changed shot direction.")
        result.update(shot=args.shot, direction=direction)
    elif args.shot is not None or args.direction is not None:
        raise ValueError("--shot and --direction are only for revise.")
    return result


def status_report(snapshot, thread):
    state = snapshot.values
    report = {
        "thread": thread,
        "status": state["status"],
        "revision": state["revision"],
        "decisions": state["decisions"],
    }
    if snapshot.interrupts:
        return {**report, "status": "awaiting_review", **snapshot.interrupts[0].value}
    if snapshot.next:
        return {**report, "status": "incomplete", "next": list(snapshot.next)}
    return report


def run_command(args, graph):
    config = {"configurable": {"thread_id": args.thread}}
    snapshot = graph.get_state(config)
    operation = args.review_command
    if operation == "start":
        if snapshot.values:
            raise ValueError("This review already exists. Use status or a new --thread.")
        inputs = json.loads(args.input.read_text(encoding="utf-8"))
        state = {
            "brief": inputs["brief"], "reference": inputs["reference"],
            "revision": 1, "decisions": [], "status": "pending",
        }
        graph.invoke(state, config, durability="sync")
    elif not snapshot.values:
        raise ValueError("Review not found. Start it with the same --db and --thread.")
    elif operation == "decide":
        if not snapshot.interrupts:
            raise ValueError("There is no pending human review for this thread.")
        action = review_decision(args, snapshot.values)
        graph.invoke(Command(resume=action), config, durability="sync")
    elif operation == "continue":
        if snapshot.interrupts or not snapshot.next:
            raise ValueError("No interrupted worker to continue. Read status for the next action.")
        graph.invoke(None, config, durability="sync")
    elif operation == "export":
        state = snapshot.values
        if snapshot.next or state["status"] != "approved" or state["qa"]["status"] != "pass":
            raise ValueError("Export requires human approval and a passing evaluation.")
        return {
            "reference_analysis": state["reference_analysis"],
            "treatment": state["treatment"],
            "qa": state["qa"],
            "review": status_report(snapshot, args.thread),
        }
    return status_report(graph.get_state(config), args.thread)


def run_review(args):
    database = args.db.resolve()
    if args.review_command != "start" and not database.is_file():
        raise ValueError("Review database not found. Use review start first.")
    # Lock decision validation and checkpoint advancement across CLI processes.
    # A separate SQLite file lets the checkpointer commit while the lock is held.
    guard_path = database.with_name(database.name + ".lock")
    with closing(sqlite3.connect(guard_path, timeout=60)) as guard:
        guard.execute("BEGIN IMMEDIATE")
        with closing(sqlite3.connect(database, check_same_thread=False)) as connection:
            serializer = JsonPlusSerializer(allowed_msgpack_modules=[])
            return run_command(args, build_graph(SqliteSaver(connection, serde=serializer)))
