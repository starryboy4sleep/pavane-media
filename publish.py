"""queue.json 에서 시각이 된 글을 인스타에 올린다 (Meta 공식 게시 API).

  account 칸이 없으면 @pavaneapp, "account": "starryboy4sleep" 이면 @starryboy4sleep.

  python3 publish.py            시각이 된 pending 글을 올린다 (GitHub Actions 가 15분마다 실행)
  kind: reel / image / story (스토리는 사진 또는 영상 하나, 캡션 없음)
  python3 publish.py --dry-run  아무것도 올리지 않고, 대기열 검사와 "지금 돌리면 무엇을 올릴지"만 출력

토큰: 환경 변수 META_PAGE_TOKEN, META_TOKEN_STARRYBOY (GitHub 저장소 secret). 올릴 글이 없으면 토큰 없이 그냥 끝난다.
한 글은 한 번만 시도한다. 실패하거나 중간에 끊기면 failed / publishing 으로 남고 다시 올리지 않는다.
"""
import json, os, struct, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

G = 'https://graph.facebook.com/v26.0'
RAW = 'https://raw.githubusercontent.com/starryboy4sleep/pavane-media/main/'
HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(HERE, 'queue.json')
LATE = timedelta(hours=6)      # 예약 시각에서 이만큼 지나면 올리지 않고 missed
DRY = '--dry-run' in sys.argv
# 계정: (토큰 환경 변수, 인스타 계정 id. None 이면 페이지 토큰으로 찾음)
ACCOUNTS = {'pavaneapp': ('META_PAGE_TOKEN', None),
            'starryboy4sleep': ('META_TOKEN_STARRYBOY', '17841478194412549')}
tok = ''


def call(path, post=False, **params):
    data = urllib.parse.urlencode({'access_token': tok, **params})
    req = urllib.request.Request(f'{G}/{path}', data=data.encode()) if post else f'{G}/{path}?{data}'
    try:
        return json.load(urllib.request.urlopen(req, timeout=60))
    except urllib.error.HTTPError as e:
        body = json.load(e)
        raise RuntimeError(body.get('error', {}).get('message', str(body)))


def save(q):
    json.dump(q, open(QUEUE, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    open(QUEUE, 'a').write('\n')


def moov_first(path):
    """릴스 조건: moov 가 mdat 앞 (ffmpeg -movflags +faststart)."""
    with open(path, 'rb') as f:
        while True:
            h = f.read(8)
            if len(h) < 8:
                return False
            n, t = struct.unpack('>I4s', h)
            if t in (b'moov', b'mdat'):
                return t == b'moov'
            if n == 1:
                n = struct.unpack('>Q', f.read(8))[0] - 8
            if n < 8:
                return False
            f.seek(n - 8, 1)


def problems(p):
    """올리기 전에 잡을 수 있는 문제. Meta 문서 기준: 사진·커버는 JPEG 만, 캡션 2200자·해시태그 30개."""
    out = []
    kind, f = p.get('kind'), p.get('file', '')
    if p.get('account', 'pavaneapp') not in ACCOUNTS:
        out.append(f"모르는 account: {p['account']}")
    if kind not in ('reel', 'image', 'story'):
        out.append(f'kind 는 reel, image, story 중 하나: {kind}')
    for name in filter(None, [f, p.get('cover')]):
        if not name.isascii():
            out.append(f'파일 이름은 영문·숫자만: {name}')
        elif not os.path.exists(os.path.join(HERE, name)):
            out.append(f'파일 없음: {name}')
    jpg = ('.jpg', '.jpeg')
    if kind == 'image' and not f.lower().endswith(jpg):
        out.append(f'사진은 JPEG 만 됨: {f}')
    if kind == 'story':
        if not f.lower().endswith(jpg + ('.mp4',)):
            out.append(f'스토리는 JPEG 또는 mp4: {f}')
        if p.get('caption') or p.get('cover'):
            out.append('스토리는 캡션·커버를 못 붙임 (API에 칸이 없음)')
    if p.get('cover') and not p['cover'].lower().endswith(jpg):
        out.append(f"커버는 JPEG 만 됨: {p['cover']}")
    if kind == 'reel' and not f.lower().endswith('.mp4'):
        out.append(f'릴스는 mp4: {f}')
    if f.lower().endswith('.mp4') and kind in ('reel', 'story') and not out:
        if not moov_first(os.path.join(HERE, f)):
            out.append(f'moov 가 앞에 없음 (ffmpeg -movflags +faststart 로 다시): {f}')
    cap = p.get('caption', '')
    if len(cap) > 2200 or cap.count('#') > 30:
        out.append('캡션 2200자 또는 해시태그 30개 초과')
    try:
        if datetime.fromisoformat(p['at']).tzinfo is None:
            out.append(f"at 에 시간대가 없음: {p['at']}")
    except (KeyError, ValueError):
        out.append(f"at 형식이 틀림: {p.get('at')}")
    return out


def publish(ig, p):
    params = {'caption': p.get('caption', '')}
    if p['kind'] == 'story':
        # 스토리: 사진 또는 영상 하나, 캡션·스티커 없음
        params = {'media_type': 'STORIES'}
        key = 'video_url' if p['file'].lower().endswith('.mp4') else 'image_url'
        params[key] = RAW + p['file']
    elif p['kind'] == 'reel':
        params.update(media_type='REELS', video_url=RAW + p['file'], share_to_feed='true')
        if p.get('cover'):
            params['cover_url'] = RAW + p['cover']
    else:
        params['image_url'] = RAW + p['file']
    cid = call(f'{ig}/media', post=True, **params)['id']
    for _ in range(20):                      # 영상 처리 대기, 최대 10분
        st = call(cid, fields='status_code').get('status_code')
        if st == 'FINISHED':
            break
        if st != 'IN_PROGRESS':
            raise RuntimeError(f'컨테이너 상태 {st}')
        time.sleep(30)
    else:
        raise RuntimeError('컨테이너가 10분 안에 준비되지 않음')
    mid = call(f'{ig}/media_publish', post=True, creation_id=cid)['id']
    return call(mid, fields='permalink').get('permalink', mid)


q = json.load(open(QUEUE, encoding='utf-8'))
now = datetime.now(timezone.utc)
pending = [p for p in q['posts'] if p.get('status') == 'pending']
bad = {p['id']: problems(p) for p in pending}
for pid, errs in bad.items():
    for e in errs:
        print(f'[{pid}] 문제: {e}')
due = [p for p in pending if not bad[p['id']] and datetime.fromisoformat(p['at']) <= now]

if DRY:
    for p in pending:
        if not bad[p['id']]:
            when = '지금 올림' if p in due else '아직 시각 전'
            if p in due and now - datetime.fromisoformat(p['at']) > LATE:
                when = '6시간 넘게 지나 missed 처리'
            print(f"[{p['id']}] {p['at']} @{p.get('account', 'pavaneapp')} {p['kind']} {p['file']}: {when}")
    print(f'대기 {len(pending)}건, 문제 {sum(1 for e in bad.values() if e)}건 (모의 실행, 아무것도 안 올림)')
    sys.exit(1 if any(bad.values()) else 0)

if not due:
    sys.exit(1 if any(bad.values()) else 0)
failed = False
for name, (env, ig) in ACCOUNTS.items():
    mine = [p for p in due if p.get('account', 'pavaneapp') == name]
    if not mine:
        continue
    tok = os.environ.get(env, '').strip()
    if not tok:
        print(f'{env} 이 없어요 (저장소 secret)')
        failed = True
        continue
    try:
        ig = ig or call('me', fields='instagram_business_account')['instagram_business_account']['id']
        recent = [m.get('caption') for m in call(f'{ig}/media', fields='caption,timestamp', limit=10).get('data', [])
                  if datetime.fromisoformat(m['timestamp'].replace('+0000', '+00:00')) > now - timedelta(hours=24)]
    except Exception as e:             # 한 계정이 막혀도 다른 계정은 올린다
        print(f'@{name} 계정 확인 실패: {e}')
        failed = True
        continue
    for p in mine:
        if now - datetime.fromisoformat(p['at']) > LATE:
            p['status'] = 'missed'
            print(f"[{p['id']}] 예약 시각에서 6시간 넘게 지나 올리지 않음")
            failed = True
        elif p['kind'] != 'story' and p.get('caption') in recent:
            p['status'] = 'failed'
            p['error'] = '같은 캡션 글이 24시간 안에 이미 올라가 있어 올리지 않음'
            print(f"[{p['id']}] {p['error']}")
            failed = True
        else:
            p['status'] = 'publishing'
            save(q)
            try:
                p['permalink'] = publish(ig, p)
                p['status'] = 'published'
                p['published_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
                print(f"[{p['id']}] 올림: {p['permalink']}")
            except Exception as e:
                p['status'] = 'failed'
                p['error'] = str(e)
                print(f"[{p['id']}] 실패: {e}")
                failed = True
        save(q)
sys.exit(1 if failed or any(bad.values()) else 0)
