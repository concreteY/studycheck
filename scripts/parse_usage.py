#!/usr/bin/env python3
"""
Claude.ai 사용량 파서
claude.ai 데이터 내보내기(conversations.json)를 읽어 기간별 메시지/토큰 통계를 계산합니다.

데이터 내보내기 방법:
    claude.ai → Settings → Privacy → Export data
    → 이메일로 받은 zip 안의 conversations.json 을 data/ 폴더에 복사

사용법:
    python scripts/parse_usage.py
    python scripts/parse_usage.py --input data/conversations.json --period week
    python scripts/parse_usage.py --period month --tz Asia/Seoul --json
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT_DIR = Path(__file__).parent.parent
DATA_DIR = ROOT_DIR / "data"
DEFAULT_INPUT = DATA_DIR / "conversations.json"
DEFAULT_TZ = "Asia/Seoul"

# CJK(한중일) 문자 범위 - 토큰 밀도가 높아 별도로 계산
_CJK_RE = re.compile(
    r"[　-〿぀-ヿ㄰-㆏가-힣"
    r"一-鿿＀-￯]"
)


def estimate_tokens(text: str) -> int:
    """토큰 수 추정치.

    공식 tokenizer 없이 로컬에서 근사합니다.
    - CJK(한글/한자/가나) 문자: 약 0.7 토큰/글자
    - 그 외(영문/공백/기호): 약 1 토큰 / 4글자
    실제 사용량과는 오차가 있는 '추정치'입니다.
    """
    if not text:
        return 0
    cjk = len(_CJK_RE.findall(text))
    other = len(text) - cjk
    return round(cjk * 0.7 + other / 4)


def _extract_text(msg: dict) -> str:
    """메시지에서 텍스트 본문을 추출한다 (여러 export 포맷 지원)."""
    text = msg.get("text") or ""
    if text.strip():
        return text
    # 신규 포맷: content 배열 안의 text 블록들을 합침
    parts = []
    for block in msg.get("content") or []:
        if isinstance(block, dict) and block.get("type") == "text":
            parts.append(block.get("text") or "")
    return "\n".join(p for p in parts if p)


def _parse_ts(value: str):
    """ISO8601 문자열을 timezone-aware datetime(UTC)으로 변환."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_messages(input_path: Path, tz: ZoneInfo) -> list:
    """conversations.json 을 읽어 메시지 단위 레코드 리스트로 변환한다."""
    if not input_path.exists():
        raise FileNotFoundError(
            f"{input_path} 를 찾을 수 없습니다. claude.ai → Settings → Privacy "
            "→ Export data 로 받은 conversations.json 을 data/ 폴더에 넣어주세요."
        )

    with open(input_path, encoding="utf-8") as f:
        conversations = json.load(f)

    if isinstance(conversations, dict):
        # 일부 export 는 {"conversations": [...]} 형태
        conversations = conversations.get("conversations", [])

    records = []
    for conv in conversations:
        conv_uuid = conv.get("uuid") or conv.get("id")
        conv_name = conv.get("name") or "(제목 없음)"
        messages = conv.get("chat_messages") or conv.get("messages") or []
        for msg in messages:
            ts = _parse_ts(msg.get("created_at") or msg.get("timestamp"))
            if ts is None:
                continue
            sender = (msg.get("sender") or msg.get("role") or "").lower()
            if sender in ("human", "user"):
                sender = "human"
            elif sender in ("assistant", "ai"):
                sender = "assistant"
            else:
                continue
            text = _extract_text(msg)
            local_ts = ts.astimezone(tz)
            records.append(
                {
                    "conversation": conv_uuid,
                    "conversation_name": conv_name,
                    "sender": sender,
                    "ts": ts,
                    "local_ts": local_ts,
                    "chars": len(text),
                    "tokens": estimate_tokens(text),
                    "has_content": bool(text.strip()),
                }
            )
    records.sort(key=lambda r: r["ts"])
    return records


def _bucket_key(dt: datetime, period: str) -> str:
    """로컬 datetime 을 기간 버킷 키(문자열)로 변환."""
    if period == "day":
        return dt.strftime("%Y-%m-%d")
    if period == "week":
        iso = dt.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    if period == "month":
        return dt.strftime("%Y-%m")
    raise ValueError(f"알 수 없는 period: {period}")


def aggregate(records: list, period: str) -> dict:
    """기간별로 메시지/토큰을 집계한다."""
    buckets = defaultdict(
        lambda: {
            "human_messages": 0,
            "assistant_messages": 0,
            "human_tokens": 0,
            "assistant_tokens": 0,
            "conversations": set(),
        }
    )

    for r in records:
        key = _bucket_key(r["local_ts"], period)
        b = buckets[key]
        b[f"{r['sender']}_messages"] += 1
        b[f"{r['sender']}_tokens"] += r["tokens"]
        if r["conversation"]:
            b["conversations"].add(r["conversation"])

    series = []
    for key in sorted(buckets):
        b = buckets[key]
        series.append(
            {
                "period": key,
                "human_messages": b["human_messages"],
                "assistant_messages": b["assistant_messages"],
                "total_messages": b["human_messages"] + b["assistant_messages"],
                "human_tokens": b["human_tokens"],
                "assistant_tokens": b["assistant_tokens"],
                "total_tokens": b["human_tokens"] + b["assistant_tokens"],
                "conversations": len(b["conversations"]),
            }
        )
    return series


def summarize(records: list) -> dict:
    """전체 요약 통계."""
    total = {
        "human_messages": 0,
        "assistant_messages": 0,
        "human_tokens": 0,
        "assistant_tokens": 0,
        "human_messages_with_content": 0,
        "assistant_messages_with_content": 0,
    }
    convs = set()
    for r in records:
        total[f"{r['sender']}_messages"] += 1
        total[f"{r['sender']}_tokens"] += r["tokens"]
        if r["has_content"]:
            total[f"{r['sender']}_messages_with_content"] += 1
        if r["conversation"]:
            convs.add(r["conversation"])

    empty_messages = (
        total["human_messages"]
        + total["assistant_messages"]
        - total["human_messages_with_content"]
        - total["assistant_messages_with_content"]
    )

    first = records[0]["local_ts"].isoformat() if records else None
    last = records[-1]["local_ts"].isoformat() if records else None
    return {
        "total_messages": total["human_messages"] + total["assistant_messages"],
        "human_messages": total["human_messages"],
        "assistant_messages": total["assistant_messages"],
        "human_messages_with_content": total["human_messages_with_content"],
        "assistant_messages_with_content": total["assistant_messages_with_content"],
        "empty_messages": empty_messages,
        "total_tokens": total["human_tokens"] + total["assistant_tokens"],
        "human_tokens": total["human_tokens"],
        "assistant_tokens": total["assistant_tokens"],
        "conversations": len(convs),
        "first_message": first,
        "last_message": last,
    }


def build_report(input_path: Path, period: str, tz_name: str) -> dict:
    """대시보드/CLI 공용 리포트 생성."""
    tz = ZoneInfo(tz_name)
    records = load_messages(input_path, tz)
    return {
        "period": period,
        "timezone": tz_name,
        "summary": summarize(records),
        "series": aggregate(records, period),
        "note": "토큰 수는 로컬 추정치입니다 (공식 tokenizer 아님).",
    }


def _print_table(report: dict) -> None:
    s = report["summary"]
    print(f"\n=== Claude.ai 사용량 요약 (tz={report['timezone']}) ===")
    if not s["total_messages"]:
        print("메시지가 없습니다.")
        return
    print(f"기간: {s['first_message']} ~ {s['last_message']}")
    print(f"대화 수: {s['conversations']:,}")
    print(
        f"메시지: 총 {s['total_messages']:,} "
        f"(나 {s['human_messages']:,} / Claude {s['assistant_messages']:,})"
    )
    print(
        f"토큰(추정): 총 {s['total_tokens']:,} "
        f"(나 {s['human_tokens']:,} / Claude {s['assistant_tokens']:,})"
    )
    if s["empty_messages"]:
        print(
            f"내용 없는 메시지: {s['empty_messages']:,}개 "
            "(평균 계산에서 제외됨)"
        )
    if s["human_messages_with_content"]:
        avg = round(s["human_tokens"] / s["human_messages_with_content"])
        print(f"내 평균 토큰/메시지: {avg:,} (내용 있는 메시지 기준)")
    print(f"\n=== 기간별({report['period']}) ===")
    print(f"{'기간':<12}{'메시지':>10}{'토큰(추정)':>14}{'대화':>8}")
    for row in report["series"]:
        print(
            f"{row['period']:<12}{row['total_messages']:>10,}"
            f"{row['total_tokens']:>14,}{row['conversations']:>8,}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="claude.ai 데이터 내보내기로 사용량 통계를 계산합니다."
    )
    parser.add_argument(
        "--input", type=Path, default=DEFAULT_INPUT,
        help="conversations.json 경로 (기본: data/conversations.json)",
    )
    parser.add_argument(
        "--period", choices=["day", "week", "month"], default="day",
        help="집계 단위 (기본: day)",
    )
    parser.add_argument(
        "--tz", default=DEFAULT_TZ,
        help=f"타임존 (기본: {DEFAULT_TZ})",
    )
    parser.add_argument(
        "--json", action="store_true", help="JSON 으로 출력",
    )
    args = parser.parse_args()

    try:
        report = build_report(args.input, args.period, args.tz)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        _print_table(report)


if __name__ == "__main__":
    main()
