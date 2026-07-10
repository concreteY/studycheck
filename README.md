# Claude.ai 사용량 모니터

claude.ai(chat)에서 주고받은 **메시지 수**와 **추정 토큰 사용량**을
기간별(일/주/월)로 로컬 웹 대시보드에서 확인합니다.

> ⚠️ claude.ai(소비자용 chat)의 사용량을 가져오는 **공식 API는 없습니다.**
> 이 도구는 claude.ai가 제공하는 **데이터 내보내기(Export data)** 파일을
> 로컬에서 파싱해 통계를 만듭니다. 토큰 수는 공식 tokenizer가 아닌
> **로컬 추정치**이며, 메시지/대화 수는 정확합니다.

## 1. 데이터 내보내기

1. claude.ai 접속 → 좌측 하단 프로필 → **Settings**
2. **Privacy** 탭 → **Export data** 클릭
3. 잠시 후 이메일로 다운로드 링크가 도착합니다 (zip)
4. zip 안의 **`conversations.json`** 을 이 프로젝트의 **`data/`** 폴더에 복사

```
data/conversations.json
```

> `data/*.json` 은 `.gitignore` 에 등록되어 있어 커밋되지 않습니다 (개인정보 보호).

## 2. 설치

```bash
pip install -r requirements.txt
```

## 3. 웹 대시보드 실행

```bash
python scripts/dashboard.py
```

브라우저에서 http://127.0.0.1:5000 접속 → 일/주/월 버튼으로 기간을 전환합니다.

옵션:

```bash
python scripts/dashboard.py --port 8080 --tz Asia/Seoul
python scripts/dashboard.py --input data/conversations.json
```

## 4. 터미널에서 바로 통계 보기 (선택)

웹 없이 CLI로도 확인할 수 있습니다.

```bash
python scripts/parse_usage.py --period day     # 일별
python scripts/parse_usage.py --period week     # 주별
python scripts/parse_usage.py --period month    # 월별
python scripts/parse_usage.py --period month --json   # JSON 출력
```

## 보이는 지표

- **메시지 수**: 내가 보낸 것 / Claude가 답한 것 (기간별 누적 막대)
- **토큰 사용량(추정)**: 내 입력 / Claude 출력 토큰 (기간별 누적 막대)
- **대화 수**, **내 평균 토큰/메시지** 등 요약 타일
- 타임존 기준으로 버킷팅 (기본 `Asia/Seoul`)

## 토큰 추정 방식

공식 tokenizer 없이 텍스트 길이로 근사합니다
(한글 등 CJK 문자 ≈ 0.7 토큰/글자, 그 외 ≈ 0.25 토큰/글자).
실제 API 과금 토큰과는 오차가 있으며 **경향 파악용**입니다.
관련 로직은 `scripts/parse_usage.py` 의 `estimate_tokens()` 에 있습니다.
