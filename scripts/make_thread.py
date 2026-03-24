#!/usr/bin/env python3
"""
X Thread Generator
수집된 인기 게시글을 Claude AI로 분석하여 스레드 형식으로 가공합니다.

사용법:
    python scripts/make_thread.py
    python scripts/make_thread.py output/collected_20240101_120000.json
    python scripts/make_thread.py --topic "AI 트렌드" --num-tweets 12
    python scripts/make_thread.py --lang en
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).parent.parent
OUTPUT_DIR = ROOT_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)

THREAD_SYSTEM_PROMPT = """당신은 X(트위터) 스레드 작성 전문가입니다.
수집된 인기 게시글들을 분석하여 독자의 관심을 끌고 가치 있는 인사이트를 전달하는 스레드를 작성합니다.

스레드 작성 원칙:
- 첫 번째 트윗(훅): 강렬한 문장으로 시작, 숫자/질문/반전 활용
- 본문 트윗: 각각 독립적으로 읽힐 수 있되 전체 흐름 유지
- 근거 제시: 수집된 원문에서 구체적 수치, 사례 인용
- 마지막 트윗: 핵심 요약 + 팔로우/공유 유도 CTA
- 각 트윗은 한글 기준 140자 이내 (영문 280자 이내)
- 이모지는 내용을 강화할 때만 절제해서 사용"""


def load_collected_posts(input_file: str) -> dict:
    with open(input_file, "r", encoding="utf-8") as f:
        return json.load(f)


def find_latest_collected_file() -> str | None:
    files = sorted(OUTPUT_DIR.glob("collected_*.json"))
    return str(files[-1]) if files else None


def build_posts_context(posts: list[dict], max_posts: int = 30) -> str:
    """Claude에게 전달할 게시글 컨텍스트를 구성합니다."""
    selected = posts[:max_posts]
    lines = []
    for i, post in enumerate(selected, 1):
        author = post.get("author", {})
        metrics = post.get("metrics", {})
        lines.append(
            f"[게시글 {i}]\n"
            f"작성자: @{author.get('username', 'unknown')} "
            f"(팔로워 {author.get('followers_count', 0):,}명)\n"
            f"인게이지먼트: 좋아요 {metrics.get('likes', 0):,} | "
            f"리트윗 {metrics.get('retweets', 0):,} | "
            f"인용 {metrics.get('quotes', 0):,}\n"
            f"키워드: {post.get('keyword', '')}\n"
            f"내용: {post.get('text', '')}\n"
            f"URL: {post.get('url', '')}"
        )
    return "\n\n".join(lines)


def generate_thread(
    posts_data: dict,
    topic: str | None = None,
    num_tweets: int = 10,
    lang: str = "ko",
) -> dict:
    """Claude API를 사용하여 스레드를 생성합니다."""
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY not set. .env 파일에 API 키를 설정하세요.")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    keywords = ", ".join(posts_data.get("keywords", []))
    posts_context = build_posts_context(posts_data.get("posts", []))
    topic_hint = f"\n스레드 주제 힌트: {topic}" if topic else ""
    lang_instruction = "한국어" if lang == "ko" else "English"

    user_prompt = f"""다음은 X(트위터)에서 [{keywords}] 키워드로 수집한 인기 게시글입니다.{topic_hint}

이 게시글들을 분석하여 {lang_instruction}로 {num_tweets}개 트윗 스레드를 작성하세요.

[수집된 인기 게시글]
{posts_context}

반드시 아래 JSON 형식으로만 응답하세요 (추가 설명 없이):
{{
  "topic": "스레드의 핵심 주제 (한 줄)",
  "summary": "이 스레드를 통해 독자가 얻어가는 핵심 인사이트 (한 줄)",
  "tweets": [
    {{
      "number": 1,
      "text": "트윗 내용 (한글 140자/영문 280자 이내)",
      "type": "hook",
      "source_url": "인용한 원문 URL (없으면 null)"
    }},
    {{
      "number": 2,
      "text": "트윗 내용",
      "type": "content",
      "source_url": null
    }}
  ]
}}

tweet type 종류: hook(첫 번째), content(본문), stat(통계/수치), quote(인용), cta(마지막 CTA)"""

    print("Claude API로 스레드 생성 중...", end=" ", flush=True)
    message = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=4096,
        system=THREAD_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_prompt}],
    )

    response_text = message.content[0].text.strip()
    print("완료")

    # JSON 추출
    json_match = re.search(r"\{[\s\S]*\}", response_text)
    if not json_match:
        print("Error: Claude 응답에서 JSON을 찾을 수 없습니다.")
        print("Raw response:", response_text[:500])
        sys.exit(1)

    thread_data = json.loads(json_match.group())
    return thread_data


def format_thread_for_display(thread_data: dict) -> str:
    """스레드를 터미널 출력용으로 포맷합니다."""
    tweets = thread_data.get("tweets", [])
    total = len(tweets)

    lines = [
        "=" * 60,
        f"📌 주제: {thread_data.get('topic', '')}",
        f"💡 핵심: {thread_data.get('summary', '')}",
        "=" * 60,
    ]

    type_icons = {
        "hook": "🎣",
        "content": "📝",
        "stat": "📊",
        "quote": "💬",
        "cta": "📢",
    }

    for tweet in tweets:
        n = tweet.get("number", "?")
        text = tweet.get("text", "")
        tweet_type = tweet.get("type", "content")
        source_url = tweet.get("source_url")
        icon = type_icons.get(tweet_type, "📝")

        lines.append(f"\n{icon} [{n}/{total}]")
        lines.append(text)
        if source_url:
            lines.append(f"🔗 {source_url}")
        lines.append(f"({len(text)}자)")
        lines.append("-" * 40)

    return "\n".join(lines)


def format_thread_as_text(thread_data: dict) -> str:
    """스레드를 복사/붙여넣기용 텍스트로 포맷합니다."""
    tweets = thread_data.get("tweets", [])
    total = len(tweets)
    lines = [f"# {thread_data.get('topic', 'X 스레드')}", ""]

    for tweet in tweets:
        n = tweet.get("number", "?")
        text = tweet.get("text", "")
        source_url = tweet.get("source_url")

        lines.append(f"[{n}/{total}]")
        lines.append(text)
        if source_url:
            lines.append(source_url)
        lines.append("")

    return "\n".join(lines)


def main() -> str:
    parser = argparse.ArgumentParser(
        description="수집된 X 게시글을 스레드로 변환",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "input",
        nargs="?",
        help="입력 JSON 파일 경로 (기본값: output/ 폴더의 최신 collected_*.json)",
    )
    parser.add_argument("--topic", type=str, default=None, help="스레드 주제 힌트")
    parser.add_argument("--num-tweets", type=int, default=10, help="스레드 트윗 수 (기본값: 10)")
    parser.add_argument("--lang", choices=["ko", "en"], default="ko", help="스레드 언어 (기본값: ko)")
    parser.add_argument("--output", type=str, default=None, help="출력 JSON 파일 경로")
    args = parser.parse_args()

    print("=== X 스레드 생성기 ===\n")

    # 입력 파일 결정
    input_file = args.input
    if not input_file:
        input_file = find_latest_collected_file()
        if not input_file:
            print("Error: output/ 폴더에 collected_*.json 파일이 없습니다.")
            print("먼저 scripts/collect_trending.py를 실행하세요.")
            sys.exit(1)
        print(f"최신 수집 파일 사용: {input_file}")

    print(f"게시글 로딩 중: {input_file}")
    posts_data = load_collected_posts(input_file)
    total_posts = posts_data.get("total_count", len(posts_data.get("posts", [])))
    print(f"  총 {total_posts}개 게시글 로드 완료")
    print(f"  키워드: {', '.join(posts_data.get('keywords', []))}\n")

    thread_data = generate_thread(
        posts_data=posts_data,
        topic=args.topic,
        num_tweets=args.num_tweets,
        lang=args.lang,
    )

    # 터미널 출력
    print("\n" + format_thread_for_display(thread_data))

    # 파일 저장
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_json = args.output or str(OUTPUT_DIR / f"thread_{timestamp}.json")
    output_txt = output_json.replace(".json", ".txt")

    full_output = {
        "generated_at": datetime.now().isoformat(),
        "source_file": str(input_file),
        "config": {
            "topic": args.topic,
            "num_tweets": args.num_tweets,
            "lang": args.lang,
        },
        "thread": thread_data,
    }

    with open(output_json, "w", encoding="utf-8") as f:
        json.dump(full_output, f, ensure_ascii=False, indent=2)

    with open(output_txt, "w", encoding="utf-8") as f:
        f.write(format_thread_as_text(thread_data))

    print(f"\n저장 완료:")
    print(f"  JSON: {output_json}")
    print(f"  텍스트: {output_txt}")

    return output_json


if __name__ == "__main__":
    result = main()
    print(f"OUTPUT_FILE:{result}")
