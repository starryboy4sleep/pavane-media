# pavane-media

Pavane 인스타 게시용 파일. 인스타에 공개될 파일만 넣는다.

- `ig/`: 올릴 사진·영상. 사진과 릴스 커버는 JPEG, 릴스는 mp4(`-movflags +faststart`).
- `queue.json`: 예약 대기열. `publish.py`가 15분마다 돌며 시각이 된 글을 올리고 상태를 적는다.
- 올리기 전 검사: `python3 publish.py --dry-run`

## 유튜브 쇼츠도 같은 시각에 (2026-12-07)

- 릴스 항목에 `"youtube": {"title": "훅 #shorts", "description": "…pavaneapp.com…", "ai": false}`를 붙이면 `publish_yt.py`가 같은 실행에서 같은 mp4를 @pavaneapp 쇼츠로 **바로 공개** 올린다(예약 기능 안 씀). 상태는 `yt_status`·`yt_url`에 따로 적는다. 인스타가 실패해도 쇼츠는 올라가고 반대도 같다
- 한 글은 한 번만 시도. 제목 100자, `< >` 못 씀, 예약 시각에서 6시간 넘으면 `missed`
- 비밀값: `YT_CLIENT_ID`·`YT_CLIENT_SECRET`·`YT_REFRESH_TOKEN`. 맥에서 한 번 `python3 yt_secrets.py <클라이언트 json> <토큰 json>`
- 올리기 전 검사: `python3 publish_yt.py --dry-run`

## 스토리 (2026-12-07)

- `kind: "story"`, `file`은 JPEG 또는 mp4(`+faststart`) 하나. 캡션·커버·스티커(링크·투표·음악·멘션)는 API로 못 붙여서 넣으면 검사에서 막힌다
- 세로 1080x1920 권장. 스토리는 24시간 뒤 사라지고, 같은 캡션 중복 검사는 건너뛴다
- 주간 묶음: 결재함 카드 하나(`marketing-stories-<주 시작일>`)에 7개를 싣고 `예약해` 한 번으로 7개 모두 대기열에 넣는다
