// 15분마다:
// 1) pavane-media queue.json에 시각이 된 글(6시간 안)이 남아 있고, publish가 돌고 있지 않으면 publish.yml 실행
// 2) 매일 13:15 UTC(22:15 KST) 칸에 pavane-reels x-daily.yml 실행 (X·Threads. 같은 날 두 번 안 올리는 건 그쪽 posted.json이 막음)
const GH = 'https://api.github.com';
const LATE_MS = 6 * 3600 * 1000;

async function gh(env, path, init = {}) {
  const r = await fetch(GH + path, {
    ...init,
    headers: {
      authorization: `Bearer ${env.GH_TOKEN}`,
      accept: 'application/vnd.github+json',
      'user-agent': 'pavane-publish-wake',
      ...(init.headers || {}),
    },
  });
  if (!r.ok && r.status !== 204) throw new Error(`${path} ${r.status} ${await r.text()}`);
  return r.status === 204 ? null : r.json();
}

async function dispatch(env, repo, wf) {
  await gh(env, `/repos/${repo}/actions/workflows/${wf}/dispatches`, {
    method: 'POST',
    body: JSON.stringify({ ref: 'main' }),
  });
  console.log('dispatched', repo, wf);
}

async function media(env, now) {
  const repo = 'starryboy4sleep/pavane-media';
  const f = await gh(env, `/repos/${repo}/contents/queue.json?ref=main`);
  const q = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(f.content.replace(/\n/g, '')), c => c.charCodeAt(0))));
  const due = q.posts.filter(p => {
    const t = Date.parse(p.at);
    if (!(t <= now && now - t < LATE_MS)) return false;
    return p.status === 'pending' || (p.youtube && (p.yt_status ?? 'pending') === 'pending');
  });
  if (!due.length) return;
  for (const s of ['queued', 'in_progress']) {
    const r = await gh(env, `/repos/${repo}/actions/workflows/publish.yml/runs?status=${s}&per_page=1`);
    if (r.total_count) { console.log('publish already', s); return; }
  }
  console.log('due', due.map(p => p.id).join(','));
  await dispatch(env, repo, 'publish.yml');
}

export default {
  async scheduled(event, env, ctx) {
    const now = event.scheduledTime;
    const d = new Date(now);
    const jobs = [media(env, now)];
    if (d.getUTCHours() === 13 && d.getUTCMinutes() === 15) jobs.push(dispatch(env, 'thetla-studio/pavane-reels', 'x-daily.yml'));
    const res = await Promise.allSettled(jobs);
    const bad = res.filter(r => r.status === 'rejected');
    if (bad.length) throw new Error(bad.map(r => r.reason.message).join(' | '));
  },
};
