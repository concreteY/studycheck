#!/usr/bin/env python3
"""
X (Twitter) Trending Posts Collector
키워드 리스트로 X에서 인기 게시글을 수집합니다.

사용법:
    python scripts/collect_trending.py
    python scripts/collect_trending.py --max-per-keyword 30 --min-likes 20
    python scripts/collect_trending.py --hours-back 48 --output output/my_posts.json
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import tweepy
from dotenv import load_dotenv

load_dotenv()

ROOT_DIR = Path(__file__).parent.parent
CONFIG_DIR = ROOT_DIR / "config"
OUTPUT_DIR = ROOT_DIR / "output"
OUTPUT_DIR.mkdir(exist_ok=True)


def load_config() -> dict:
    keywords_file = CONFIG_DIR / "keywords.json"
    if not keywords_file.exists():
        print(f"Error: {keywords_file} not found.")
        sys.exit(1)
    with open(keywords_file, encoding="utf-8") as f:
        return json.load(f)


def create_client() -> tweepy.Client:
    bearer_token = os.getenv("X_BEARER_TOKEN")
    if not bearer_token:
        print("Error: X_BEARER_TOKEN not set. Copy .env.example to .env and fill in your credentials.")
        sys.exit(1)
    return tweepy.Client(bearer_token=bearer_token, wait_on_rate_limit=True)


def build_query(keyword: str, config: dict) -> str:
    """키워드와 설정을 바탕으로 검색 쿼리를 생성합니다."""
    lang_filter = config.get("lang_filter", "")
    exclude_terms = config.get("exclude_terms", [])

    parts = [f"({keyword})", "-is:retweet"]

    if lang_filter:
        parts.append(f"lang:{lang_filter}")

    for term in exclude_terms:
        parts.append(f'-"{term}"')

    return " ".join(parts)


def collect_posts_for_keyword(
    client: tweepy.Client,
    keyword: str,
    config: dict,
    max_results: int,
    min_likes: int,
    min_retweets: int,
    hours_back: int,
) -> list[dict]:
    """특정 키워드에 대한 인기 게시글을 수집합니다."""
    query = build_query(keyword, config)
    start_time = datetime.now(timezone.utc) - timedelta(hours=hours_back)

    # API 제한: max_results는 10~100 사이
    api_max = max(10, min(max_results, 100))

    try:
        response = client.search_recent_tweets(
            query=query,
            max_results=api_max,
            start_time=start_time,
            tweet_fields=["id", "text", "created_at", "author_id", "public_metrics", "lang", "entities"],
            expansions=["author_id"],
            user_fields=["name", "username", "public_metrics"],
            sort_order="relevancy",
        )
    except tweepy.TweepyException as e:
        print(f"  Warning: API error for keyword '{keyword}': {e}")
        return []

    if not response.data:
        return []

    # 사용자 정보 맵 구성
    users: dict[int, tweepy.User] = {}
    if response.includes and "users" in response.includes:
        for user in response.includes["users"]:
            users[user.id] = user

    results = []
    for tweet in response.data:
        metrics = tweet.public_metrics

        # 최소 인게이지먼트 필터
        if metrics["like_count"] < min_likes and metrics["retweet_count"] < min_retweets:
            continue

        user = users.get(tweet.author_id)
        author_info = {
            "id": str(tweet.author_id),
            "name": user.name if user else "Unknown",
            "username": user.username if user else "unknown",
            "followers_count": user.public_metrics["followers_count"] if user else 0,
        }

        # 해시태그 추출
        hashtags = []
        if tweet.entities and "hashtags" in tweet.entities:
            hashtags = [ht["tag"] for ht in tweet.entities["hashtags"]]

        results.append(
            {
                "id": str(tweet.id),
                "url": f"https://x.com/i/web/status/{tweet.id}",
                "text": tweet.text,
                "created_at": tweet.created_at.isoformat() if tweet.created_at else None,
                "lang": tweet.lang,
                "keyword": keyword,
                "hashtags": hashtags,
                "author": author_info,
                "metrics": {
                    "likes": metrics["like_count"],
                    "retweets": metrics["retweet_count"],
                    "replies": metrics["reply_count"],
                    "quotes": metrics["quote_count"],
                    "impressions": metrics.get("impression_count", 0),
                },
                "engagement_score": metrics["like_count"] + metrics["retweet_count"] * 2 + metrics["quote_count"] * 3,
            }
        )

    # 인게이지먼트 점수 내림차순 정렬
    results.sort(key=lambda x: x["engagement_score"], reverse=True)

    # max_results 적용 (필터 후)
    return results[:max_results]


def deduplicate(posts: list[dict]) -> list[dict]:
    """중복 게시글 제거 (ID 기준)"""
    seen: set[str] = set()
    unique = []
    for post in posts:
        if post["id"] not in seen:
            seen.add(post["id"])
            unique.append(post)
    return unique


def main() -> str:
    parser = argparse.ArgumentParser(
        description="X(Twitter) 인기 게시글 수집기",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--max-per-keyword", type=int, default=None, help="키워드당 최대 수집 게시글 수")
    parser.add_argument("--min-likes", type=int, default=None, help="최소 좋아요 수")
    parser.add_argument("--min-retweets", type=int, default=None, help="최소 리트윗 수")
    parser.add_argument("--hours-back", type=int, default=None, help="검색 시간 범위 (시간 단위)")
    parser.add_argument("--output", type=str, default=None, help="출력 파일 경로")
    args = parser.parse_args()

    print("=== X 인기 게시글 수집기 ===\n")

    config = load_config()
    keywords: list[str] = config.get("keywords", [])
    settings: dict = config.get("settings", {})

    if not keywords:
        print("Error: keywords.json에 키워드가 없습니다.")
        sys.exit(1)

    # 설정 우선순위: CLI 인자 > keywords.json settings > 기본값
    max_per_keyword = args.max_per_keyword or settings.get("max_per_keyword", 20)
    min_likes = args.min_likes if args.min_likes is not None else settings.get("min_likes", 10)
    min_retweets = args.min_retweets if args.min_retweets is not None else settings.get("min_retweets", 3)
    hours_back = args.hours_back or settings.get("hours_back", 24)

    print(f"키워드: {keywords}")
    print(f"설정: 키워드당 최대 {max_per_keyword}개, 최소 좋아요 {min_likes}, 최소 리트윗 {min_retweets}, 최근 {hours_back}시간\n")

    client = create_client()

    all_posts: list[dict] = []
    for keyword in keywords:
        print(f"검색 중: '{keyword}'", end=" ... ", flush=True)
        posts = collect_posts_for_keyword(
            client=client,
            keyword=keyword,
            config=config,
            max_results=max_per_keyword,
            min_likes=min_likes,
            min_retweets=min_retweets,
            hours_back=hours_back,
        )
        print(f"{len(posts)}개 수집")
        all_posts.extend(posts)

    # 중복 제거 후 전체 인게이지먼트 점수 정렬
    unique_posts = deduplicate(all_posts)
    unique_posts.sort(key=lambda x: x["engagement_score"], reverse=True)

    print(f"\n총 {len(unique_posts)}개 게시글 수집 완료 (중복 제거 후)")

    # 출력 파일 저장
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = args.output or str(OUTPUT_DIR / f"collected_{timestamp}.json")

    output_data = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "keywords": keywords,
        "settings": {
            "max_per_keyword": max_per_keyword,
            "min_likes": min_likes,
            "min_retweets": min_retweets,
            "hours_back": hours_back,
        },
        "total_count": len(unique_posts),
        "posts": unique_posts,
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"저장 완료: {output_path}")
    return output_path


if __name__ == "__main__":
    result = main()
    # 다른 스크립트에서 파이프로 사용할 수 있도록 마지막 줄에 경로 출력
    print(f"OUTPUT_FILE:{result}")
