# x-workflow

X(Twitter) 인기 게시글 수집부터 스레드 생성까지 전체 워크플로우를 한 번에 실행합니다.

## 사용법
```
/x-workflow
/x-workflow --topic "AI 트렌드" --num-tweets 12
/x-workflow --hours-back 48 --min-likes 50 --lang en
```

## 인자 옵션
**수집 단계 (collect_trending.py)**
- `--max-per-keyword N` : 키워드당 최대 수집 수 (기본값: keywords.json 설정)
- `--min-likes N` : 최소 좋아요 수 (기본값: 10)
- `--min-retweets N` : 최소 리트윗 수 (기본값: 3)
- `--hours-back N` : 검색 시간 범위 (기본값: 24시간)

**스레드 생성 단계 (make_thread.py)**
- `--topic "주제"` : 스레드 주제 힌트
- `--num-tweets N` : 트윗 수 (기본값: 10)
- `--lang ko|en` : 스레드 언어 (기본값: ko)

## 실행

다음 두 단계를 순서대로 실행하세요:

**1단계: 게시글 수집**
```bash
python scripts/collect_trending.py $ARGUMENTS
```

**2단계: 스레드 생성**
수집이 완료되면 출력된 `OUTPUT_FILE:` 경로를 확인하고, 해당 파일로 스레드를 생성합니다:
```bash
python scripts/make_thread.py $ARGUMENTS
```

## 전체 실행 흐름
1. `config/keywords.json`에서 키워드 로드
2. Twitter API v2로 각 키워드 검색 (최근 N시간, 인게이지먼트 필터링)
3. 중복 제거 후 `output/collected_YYYYMMDD_HHMMSS.json` 저장
4. Claude Sonnet으로 수집된 게시글 분석 및 스레드 작성
5. `output/thread_YYYYMMDD_HHMMSS.json` / `.txt` 저장

## 사전 조건
```
# .env 파일에 필요한 환경변수:
X_BEARER_TOKEN=your_twitter_api_bearer_token
ANTHROPIC_API_KEY=your_anthropic_api_key
```

키워드는 `config/keywords.json`에서 관리합니다.
