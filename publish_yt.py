"""queue.json 에서 시각이 된 릴스를 @pavaneapp 유튜브 쇼츠로도 올린다 (YouTube Data API, 바로 공개).

  python3 publish_yt.py            시각이 된 글 중 youtube 칸이 있는 것을 올린다 (GitHub Actions 가 15분마다 실행)
  python3 publish_yt.py --dry-run  아무것도 올리지 않고 검사와 "지금 돌리면 무엇을 올릴지"만 출력

인스타(publish.py)와 상태를 따로 적는다: 글의 yt_status. 인스타가 실패해도 쇼츠는 올라가고 반대도 같다.
queue.json 항목에 붙이는 칸:
  "youtube": {"title": "훅 #shorts", "description": "설명·링크·해시태그", "ai": false}
youtube 칸이 없는 글은 건너뛴다. 한 글은 한 번만 시도한다(실패·중단은 yt_status 에 남고 다시 안 올림).

비밀값(GitHub 저장소 secret): YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN. 올릴 글이 없으면 없어도 그냥 끝난다.
"""
import json, os, sys, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

OAUTH = os.environ.get('YT_OAUTH_URL', 'https://oauth2.googleapis.com/token')
UPLOAD = os.environ.get('YT_UPLOAD_URL', 'https://www.googleapis.com/upload/youtube/v3/videos')
HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(HERE, 'queue.json')
LATE = timedelta(hours=6)      # publish.py 와 같은 기준
DRY = '--dry-run' in sys.argv


def save(q):
    json.dump(q, open(QUEUE, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(QUEUE, 'a').write('\n')


def problems(p):
    """YouTube 문서 기준: 제목 100자, 설명 5000자, 제목·설명에 < > 안 됨. 쇼츠는 세로·3분 이하(영상은 릴스와 같은 파일)."""
    y, out = p['youtube'], []
    t, d = y.get('title', ''), y.get('description', '')
    if not t.strip():
        out.append('youtube.title 이 비었음')
    if len(t) > 100:
        out.append(f'youtube.title 100자 초과 ({len(t)})')
    if len(d) > 5000:
        out.append('youtube.description 5000자 초과')
    if any(c in t + d for c in '<>'):
        out.append('youtube 제목·설명에 < > 는 못 씀')
    if p.get('kind') != 'reel':
        out.append('쇼츠는 릴스(kind reel)만')
    f = p.get('file', '')
    if not f.lower().endswith('.mp4') or not os.path.exists(os.path.join(HERE, f)):
        out.append(f'영상 파일 없음 또는 mp4 아님: {f}')
    try:
        if datetime.fromisoformat(p['at']).tzinfo is None:
            out.append(f"at 에 시간대가 없음: {p['at']}")
    except (KeyError, ValueError):
        out.append(f"at 형식이 틀림: {p.get('at')}")
    return out


def token():
    need = ['YT_CLIENT_ID', 'YT_CLIENT_SECRET', 'YT_REFRESH_TOKEN']
    if not all(os.environ.get(k, '').strip() for k in need):
        sys.exit('YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN 이 없어요 (저장소 secret)')
    data = urllib.parse.urlencode({
        'client_id': os.environ['YT_CLIENT_ID'].strip(), 'client_secret': os.environ['YT_CLIENT_SECRET'].strip(),
        'refresh_token': os.environ['YT_REFRESH_TOKEN'].strip(), 'grant_type': 'refresh_token'}).encode()
    try:
        return json.load(urllib.request.urlopen(urllib.request.Request(OAUTH, data=data), timeout=60))['access_token']
    except urllib.error.HTTPError as e:
        sys.exit(f'토큰 갱신 실패 {e.code}: {e.read().decode()[:300]}')


def upload(at, p):
    """재개 가능 업로드 한 번에: 세션 열기 → 파일 통째로 PUT. 응답의 영상 id 를 돌려줌."""
    y = p['youtube']
    meta = {
        'snippet': {'title': y['title'], 'description': y.get('description', ''), 'categoryId': '22'},
        'status': {'privacyStatus': 'public', 'selfDeclaredMadeForKids': False,
                   'containsSyntheticMedia': bool(y.get('ai', False))},
    }
    path = os.path.join(HERE, p['file'])
    size = os.path.getsize(path)
    req = urllib.request.Request(
        UPLOAD + '?uploadType=resumable&part=snippet,status', data=json.dumps(meta).encode(), method='POST',
        headers={'Authorization': f'Bearer {at}', 'Content-Type': 'application/json; charset=UTF-8',
                 'X-Upload-Content-Type': 'video/mp4', 'X-Upload-Content-Length': str(size)})
    try:
        loc = urllib.request.urlopen(req, timeout=60).headers['Location']
        with open(path, 'rb') as f:
            put = urllib.request.Request(loc, data=f.read(), method='PUT',
                                         headers={'Content-Type': 'video/mp4', 'Content-Length': str(size)})
            return json.load(urllib.request.urlopen(put, timeout=600))['id']
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'{e.code}: {e.read().decode()[:300]}')


q = json.load(open(QUEUE, encoding='utf-8'))
now = datetime.now(timezone.utc)
cand = [p for p in q['posts'] if p.get('youtube') and p.get('yt_status', 'pending') == 'pending'
        and p.get('status') not in ('missed',)]
bad = {p['id']: problems(p) for p in cand}
for pid, errs in bad.items():
    for e in errs:
        print(f'[{pid}] 쇼츠 문제: {e}')
due = [p for p in cand if not bad[p['id']] and datetime.fromisoformat(p['at']) <= now]

if DRY:
    for p in cand:
        if not bad[p['id']]:
            when = '지금 올림' if p in due else '아직 시각 전'
            if p in due and now - datetime.fromisoformat(p['at']) > LATE:
                when = '6시간 넘게 지나 missed 처리'
            print(f"[{p['id']}] {p['at']} 쇼츠 {p['file']} 「{p['youtube']['title']}」: {when}")
    print(f'쇼츠 대기 {len(cand)}건, 문제 {sum(1 for e in bad.values() if e)}건 (모의 실행, 아무것도 안 올림)')
    sys.exit(1 if any(bad.values()) else 0)

if not due:
    sys.exit(1 if any(bad.values()) else 0)

at = token()
failed = False
for p in due:
    if now - datetime.fromisoformat(p['at']) > LATE:
        p['yt_status'] = 'missed'
        print(f"[{p['id']}] 쇼츠: 예약 시각에서 6시간 넘게 지나 올리지 않음")
        failed = True
    else:
        p['yt_status'] = 'publishing'
        save(q)
        try:
            vid = upload(at, p)
            p['yt_status'] = 'published'
            p['yt_url'] = f'https://youtube.com/shorts/{vid}'
            p['yt_published_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
            print(f"[{p['id']}] 쇼츠 올림: {p['yt_url']}")
        except Exception as e:
            p['yt_status'] = 'failed'
            p['yt_error'] = str(e)
            print(f"[{p['id']}] 쇼츠 실패: {e}")
            failed = True
    save(q)
sys.exit(1 if failed or any(bad.values()) else 0)
