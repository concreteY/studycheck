# make-thread

수집된 X 인기 게시글을 스레드 형식으로 가공합니다.
`output/` 폴더의 최신 `collected_*.json` 파일을 자동으로 찾아 처리합니다.

## 사용법
```
/make-thread
/make-thread --topic "AI 트렌드" --num-tweets 12
/make-thread output/collected_20240101.json --lang en
```

## 인자 옵션
- `[파일경로]` : 특정 collected JSON 파일 지정 (생략 시 최신 파일)
- `--topic "주제"` : 스레드 주제 힌트 (Claude에게 방향 제시)
- `--num-tweets N` : 트윗 수 (기본값: 10)
- `--lang ko|en` : 스레드 언어 (기본값: ko)
- `--output 경로` : 출력 파일 경로 지정

## 실행

아래 명령어를 실행하세요. `$ARGUMENTS`에 위 옵션들을 전달할 수 있습니다.

```bash
python scripts/make_thread.py $ARGUMENTS
```

실행 후 생성된 스레드를 화면에 출력하고, `output/thread_YYYYMMDD_HHMMSS.json`과 `.txt` 파일로 저장합니다.

## 출력 파일 구조
- `output/thread_*.json` : 메타데이터 포함 전체 결과
- `output/thread_*.txt` : 복사/붙여넣기용 텍스트

## 사전 조건
- `.env`에 `ANTHROPIC_API_KEY` 설정 필요
- `output/collected_*.json` 파일이 존재해야 함 (없으면 `/x-workflow` 실행)
