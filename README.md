# pavane-media

Pavane 인스타 게시용 파일. 인스타에 공개될 파일만 넣는다.

- `ig/`: 올릴 사진·영상. 사진과 릴스 커버는 JPEG, 릴스는 mp4(`-movflags +faststart`).
- `queue.json`: 예약 대기열. `publish.py`가 15분마다 돌며 시각이 된 글을 올리고 상태를 적는다.
- 올리기 전 검사: `python3 publish.py --dry-run`
