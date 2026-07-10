#!/usr/bin/env python3
"""
conversations.json 진단 도구
빈 text/content 메시지가 얼마나 섞여있는지 확인합니다.
(평균 토큰/메시지가 비정상적으로 낮게 나올 때 원인 파악용)

사용법:
    python scripts/diagnose_export.py
    python scripts/diagnose_export.py --input data/conversations.json
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from parse_usage import DEFAULT_INPUT, _extract_text  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="conversations.json 빈 메시지 진단")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    args = parser.parse_args()

    if not args.input.exists():
        print(f"Error: {args.input} 를 찾을 수 없습니다.", file=sys.stderr)
        sys.exit(1)

    with open(args.input, encoding="utf-8") as f:
        conversations = json.load(f)
    if isinstance(conversations, dict):
        conversations = conversations.get("conversations", [])

    total = Counter()
    empty = Counter()
    convs_total = 0
    convs_all_empty = 0
    sample_empty = []
    sample_nonempty = []

    for conv in conversations:
        convs_total += 1
        messages = conv.get("chat_messages") or conv.get("messages") or []
        conv_all_empty = True
        for msg in messages:
            sender = (msg.get("sender") or msg.get("role") or "").lower()
            sender = "human" if sender in ("human", "user") else (
                "assistant" if sender in ("assistant", "ai") else "other"
            )
            total[sender] += 1
            text = _extract_text(msg)
            if text.strip():
                conv_all_empty = False
                if len(sample_nonempty) < 3:
                    sample_nonempty.append((sender, text[:60]))
            else:
                empty[sender] += 1
                if len(sample_empty) < 3:
                    sample_empty.append((sender, msg.get("created_at")))
        if messages and conv_all_empty:
            convs_all_empty += 1

    print(f"=== {args.input} 진단 결과 ===\n")
    print(f"전체 대화 수: {convs_total:,}")
    print(f"모든 메시지가 비어있는 대화 수: {convs_all_empty:,}\n")

    for sender in ("human", "assistant"):
        t = total[sender]
        e = empty[sender]
        pct = (e / t * 100) if t else 0
        print(f"[{sender}] 전체 {t:,}개 중 빈 메시지 {e:,}개 ({pct:.1f}%)")

    if sample_empty:
        print("\n--- 빈 메시지 샘플 (sender, created_at) ---")
        for s in sample_empty:
            print(f"  {s}")
    if sample_nonempty:
        print("\n--- 내용 있는 메시지 샘플 (sender, 앞부분) ---")
        for s in sample_nonempty:
            print(f"  {s}")

    print(
        "\n※ 빈 메시지는 text/content 필드가 비어있어 토큰이 0으로 잡힙니다.\n"
        "  비율이 높다면 '평균 토큰/메시지' 계산 시 분모를 왜곡시킵니다."
    )


if __name__ == "__main__":
    main()
