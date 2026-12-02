"""Run a local, source-aware ad treatment workflow as separate Python workers."""

import argparse
import json
import math
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from urllib.parse import parse_qs, urlencode, urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parent
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")


def text_field(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field}: enter non-empty text")
    return value.strip()


def clean_reference_url(value):
    url = urlsplit(text_field(value, "reference.url"))
    if url.scheme != "https" or url.hostname not in YOUTUBE_HOSTS or url.netloc != url.hostname:
        raise ValueError("reference.url: use an HTTPS YouTube or youtu.be link")
    video = url.path.strip("/") if url.hostname == "youtu.be" else parse_qs(url.query).get("v", [""])[0]
    valid_path = url.hostname == "youtu.be" or url.path == "/watch"
    if not valid_path or not VIDEO_ID.fullmatch(video):
        raise ValueError("reference.url: provide a link to one YouTube video")
    return urlunsplit(("https", "www.youtube.com", "/watch", urlencode({"v": video}), ""))


def positive_duration(value, field):
    if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
        raise ValueError(f"{field}: enter a finite positive number")
    return value


def reference_worker(data):
    ref = data["reference"]
    watch_url = clean_reference_url(ref["url"])
    duration = positive_duration(ref["duration_s"], "reference.duration_s")
    evidence = ref["evidence"]
    status = evidence["timecode_status"]
    if status not in ("observed", "unverified"):
        raise ValueError("reference.evidence.timecode_status: use observed or unverified")
    details = evidence["visual_details"]
    if not isinstance(details, list) or not details:
        raise ValueError("reference.evidence.visual_details: provide at least one visual detail")
    result = {
        "title": text_field(ref["title"], "reference.title"),
        "publisher": text_field(ref["publisher"], "reference.publisher"),
        "watch_url": watch_url,
        "duration_s": duration,
        "timecode_status": status,
        "evidence_basis": text_field(evidence["basis"], "reference.evidence.basis"),
        "observed_shot": text_field(evidence["shot"], "reference.evidence.shot"),
        "visual_details": [text_field(detail, "visual_details") for detail in details],
        "why_it_works": text_field(evidence["why_it_works"], "reference.evidence.why_it_works"),
    }
    if status == "observed":
        time = evidence["time_s"]
        if type(time) not in (float, int) or not math.isfinite(time) or not 0 <= time < duration:
            raise ValueError("reference.evidence.time_s: observed time must fall inside the clip")
        result["time_s"] = time
        result["anchor_url"] = f"{watch_url}&t={math.floor(time)}s"
    else:
        result["time_s"] = None
        result["anchor_url"] = watch_url
        result["review_note"] = "정확한 시간은 미확인. 위 화면 묘사로 장면을 찾는다."
    return result


def treatment_worker(data):
    brief = data["brief"]
    category = text_field(brief["category"], "brief.category")
    product = text_field(brief["product"], "brief.product")
    mood = text_field(brief["style"], "brief.style")
    goal = text_field(brief["objective"], "brief.objective")
    duration = positive_duration(brief["target_duration_s"], "brief.target_duration_s")
    if not 15 <= duration <= 60:
        raise ValueError("brief.target_duration_s: this PoC supports 15–60 seconds")
    ref = data["reference_analysis"]
    beats = [
        ("도입", "손이 매트한 트레이 위로 들어온다. 인물의 준비 동작과 공간의 톤을 보여 준다."),
        ("제품 사용", f"‘{product}’ 사용 동작과 제품 외형이 동시에 보이는 사선 근접 숏. 손과 제품이 겹치지 않는 위치를 찾는다."),
        ("사용 후", "인물의 표정과 결과를 가까이 보여 준다. 한 컷 더 유지해 색과 질감을 볼 시간을 준다."),
        ("제품 컷", "제품을 트레이 위에 두고 상표와 자막이 읽히는 구도를 잡는다."),
    ]
    points = [0, round(duration * .20, 3), round(duration * .47, 3), round(duration * .77, 3), duration]
    shots = [
        {"start_s": points[index], "end_s": points[index + 1], "purpose": purpose, "direction": direction}
        for index, (purpose, direction) in enumerate(beats)
    ]
    return {
        "brief": {"category": category, "product": product, "style": mood, "objective": goal,
                  "target_duration_s": duration},
        "target_aspect_ratio": "9:16",
        "reference_anchor": ref["anchor_url"],
        "image_observation": ref["observed_shot"],
        "creative_application": "제품이 사용되는 순간에 인물의 동작과 제품 외형을 한 프레임에 읽히게 한다.",
        "original_choices": "사선 구도와 무광 트레이, 깔끔한 색 대비를 사용한다.",
        "shots": shots,
    }


def qa_worker(data):
    ref = data["reference_analysis"]
    plan = data["treatment"]
    shots = plan["shots"]
    duration = plan["brief"]["target_duration_s"]
    checks = {
        "source_link_carried_through": plan["reference_anchor"] == ref["anchor_url"],
        "timecode_handled": (
            ref["timecode_status"] == "observed" and 0 <= ref["time_s"] < ref["duration_s"]
            or ref["timecode_status"] == "unverified" and ref["time_s"] is None and bool(ref.get("review_note"))
        ),
        "continuous_storyboard": (
            bool(shots) and shots[0]["start_s"] == 0 and shots[-1]["end_s"] == duration
            and all(shot["start_s"] < shot["end_s"] for shot in shots)
            and all(left["end_s"] == right["start_s"] for left, right in zip(shots, shots[1:]))
        ),
        "planned_vertical_format": plan["target_aspect_ratio"] == "9:16",
    }
    return {
        "status": "pass" if all(checks.values()) else "review",
        "checks": checks,
        "evidence_scope": "제공된 원본 재생 확인 기록과 기획안 JSON의 일관성을 점검했다.",
        "production_checks_pending": [
            "실제 촬영이나 합성 결과의 구도·제품 가독성",
            "최종 편집본의 프레임, 음성, 자막, 재생 검수",
        ],
    }


WORKERS = {
    "reference": reference_worker,
    "treatment": treatment_worker,
    "qa": qa_worker,
}


def run_worker(role, inputs):
    result = subprocess.run(
        [sys.executable, "-B", str(ROOT / Path(__file__).name), "worker", role],
        input=json.dumps(inputs, ensure_ascii=False),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=20,
        check=False,
    )
    if result.returncode:
        raise ValueError(f"{role}: {result.stderr.strip()}")
    return json.loads(result.stdout)


def supervise(inputs):
    reference = run_worker("reference", {"reference": inputs["reference"]})
    treatment = run_worker("treatment", {"brief": inputs["brief"], "reference_analysis": reference})
    qa = run_worker("qa", {"reference_analysis": reference, "treatment": treatment})
    return {
        "execution": {"mode": "local_rule_based_subprocesses",
                      "completed_roles": ["reference", "treatment", "qa"]},
        "reference_analysis": reference,
        "treatment": treatment,
        "qa": qa,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="Run the complete supervised workflow")
    run.add_argument("input", type=Path)
    run.add_argument("--output", type=Path)
    review = commands.add_parser("review", help="Run the LangGraph human review workflow")
    review.add_argument("--db", type=Path, default=Path(".review.sqlite3"))
    review.add_argument("--thread", required=True, type=lambda value: text_field(value, "--thread"))
    review_commands = review.add_subparsers(dest="review_command", required=True)
    start = review_commands.add_parser("start", help="Generate and evaluate a draft, then pause")
    start.add_argument("input", type=Path)
    review_commands.add_parser("status", help="Read the current revision and review state")
    decide = review_commands.add_parser("decide", help="Record a decision on the displayed revision")
    decide.add_argument("action", choices=("approve", "revise", "reject"))
    decide.add_argument("--revision", type=int, required=True)
    decide.add_argument("--note")
    decide.add_argument("--shot", type=int)
    decide.add_argument("--direction")
    review_commands.add_parser("continue", help="Retry paused worker execution after a failure")
    review_commands.add_parser("export", help="Print the approved treatment and review history")
    worker = commands.add_parser("worker", help=argparse.SUPPRESS)
    worker.add_argument("role", choices=WORKERS)
    args = parser.parse_args()
    try:
        if args.command == "worker":
            print(json.dumps(WORKERS[args.role](json.load(sys.stdin)), ensure_ascii=False))
            return 0
        if args.command == "review":
            try:
                from review_workflow import run_review
            except ModuleNotFoundError as error:
                if error.name and error.name.startswith("langgraph"):
                    raise ValueError("Install the review dependencies with pip install -r requirements-review.txt.") from error
                raise
            print(json.dumps(run_review(args), ensure_ascii=False, indent=2))
            return 0
        output = supervise(json.loads(args.input.read_text(encoding="utf-8")))
        serialized = json.dumps(output, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            args.output.write_text(serialized, encoding="utf-8")
        else:
            print(serialized, end="")
        return 0 if output["qa"]["status"] == "pass" else 1
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
