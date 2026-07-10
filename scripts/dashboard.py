#!/usr/bin/env python3
"""
Claude.ai 사용량 대시보드 (로컬 웹)
브라우저에서 기간별 메시지/토큰 통계를 차트로 확인합니다.

사용법:
    python scripts/dashboard.py
    python scripts/dashboard.py --port 5000 --tz Asia/Seoul
    python scripts/dashboard.py --input data/conversations.json

실행 후 브라우저에서 http://127.0.0.1:5000 접속.
"""

import argparse
import sys
from pathlib import Path

from flask import Flask, jsonify, render_template, request

# 같은 scripts/ 폴더의 parse_usage 모듈 임포트
sys.path.insert(0, str(Path(__file__).parent))
from parse_usage import DEFAULT_INPUT, DEFAULT_TZ, build_report  # noqa: E402

ROOT_DIR = Path(__file__).parent.parent

app = Flask(
    __name__,
    template_folder=str(ROOT_DIR / "templates"),
    static_folder=str(ROOT_DIR / "static"),
)

# CLI 인자로 채워지는 런타임 설정
CONFIG = {"input": DEFAULT_INPUT, "tz": DEFAULT_TZ}


@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/stats")
def api_stats():
    period = request.args.get("period", "day")
    if period not in ("day", "week", "month"):
        period = "day"
    tz = request.args.get("tz", CONFIG["tz"])
    try:
        report = build_report(CONFIG["input"], period, tz)
    except FileNotFoundError:
        return jsonify({"error": "conversations.json 을 찾을 수 없습니다."}), 404
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": str(exc)}), 500
    return jsonify(report)


def main() -> None:
    parser = argparse.ArgumentParser(description="Claude.ai 사용량 대시보드")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--tz", default=DEFAULT_TZ)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    CONFIG["input"] = args.input
    CONFIG["tz"] = args.tz

    if not args.input.exists():
        print(f"경고: {args.input} 가 아직 없습니다.")
        print(
            "claude.ai → Settings → Privacy → Export data 로 받은 "
            "conversations.json 을 data/ 폴더에 넣어주세요."
        )

    print(f"대시보드: http://{args.host}:{args.port}")
    app.run(host=args.host, port=args.port, debug=args.debug)


if __name__ == "__main__":
    main()
