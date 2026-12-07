"""@pavaneapp 인스타 릴스 전부를 읽어 ig_reels.json 에 적고, 영상을 ig/igreel-<id>.mp4 로 받는다 (Meta 공식 API, 읽기만).

GitHub Actions 에서 저장소에 `ig_list.request` 파일이 있을 때만 돈다. 다 돌면 그 파일을 지운다.
쇼츠 따라잡기용: 어떤 릴스가 아직 유튜브에 없는지 사람이(Claude 가) 보고 queue.json 에 넣는다. 여기서는 아무것도 안 올린다.
토큰: META_PAGE_TOKEN (publish.py 와 같은 저장소 secret).
"""
import json, os, sys, urllib.parse, urllib.request

G = 'https://graph.facebook.com/v26.0'
HERE = os.path.dirname(os.path.abspath(__file__))
REQ = os.path.join(HERE, 'ig_list.request')
if not os.path.exists(REQ):
    sys.exit(0)
tok = os.environ.get('META_PAGE_TOKEN', '').strip()
if not tok:
    sys.exit('META_PAGE_TOKEN 이 없어요 (저장소 secret)')


def call(path, **params):
    q = urllib.parse.urlencode({'access_token': tok, **params})
    return json.load(urllib.request.urlopen(f'{G}/{path}?{q}', timeout=60))


ig = call('me', fields='instagram_business_account')['instagram_business_account']['id']
out, url = [], f'{ig}/media'
params = {'fields': 'id,media_type,media_product_type,caption,timestamp,permalink,media_url,thumbnail_url', 'limit': 50}
while url:
    page = call(url, **params) if not url.startswith('http') else json.load(urllib.request.urlopen(url, timeout=60))
    out += page.get('data', [])
    url, params = page.get('paging', {}).get('next'), {}

reels = []
for m in out:
    if m.get('media_product_type') != 'REELS':
        continue
    r = {k: m.get(k) for k in ('id', 'timestamp', 'permalink', 'caption')}
    name = f"ig/igreel-{m['id']}.mp4"
    if m.get('media_url'):
        try:
            if not os.path.exists(os.path.join(HERE, name)):
                urllib.request.urlretrieve(m['media_url'], os.path.join(HERE, name))
            r['file'] = name
        except Exception as e:
            r['file_error'] = str(e)
    reels.append(r)
reels.sort(key=lambda r: r['timestamp'])
json.dump({'reels': reels, 'all_media': len(out)}, open(os.path.join(HERE, 'ig_reels.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=2)
os.remove(REQ)
print(f'릴스 {len(reels)}개 / 전체 게시물 {len(out)}개')
