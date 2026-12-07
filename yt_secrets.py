"""맥에서 한 번: 유튜브 토큰을 이 저장소 GitHub secret 세 개로 넣는다. 값은 화면에 안 찍힘.

  python3 yt_secrets.py ~/Downloads/Keys/youtube-client.json ~/Downloads/Keys/youtube-token-1.json

@pavaneapp 채널(kangsirang 계정)로 받은 토큰이어야 한다. gh 로그인이 필요하다.
"""
import json, subprocess, sys

client = json.load(open(sys.argv[1]))
client = client.get('installed') or client.get('web') or client
tok = json.load(open(sys.argv[2]))
vals = {
    'YT_CLIENT_ID': tok.get('client_id') or client['client_id'],
    'YT_CLIENT_SECRET': tok.get('client_secret') or client['client_secret'],
    'YT_REFRESH_TOKEN': tok['refresh_token'],
}
for k, v in vals.items():
    subprocess.run(['gh', 'secret', 'set', k, '-R', 'starryboy4sleep/pavane-media'], input=v.encode(), check=True)
    print(k, '넣음')
