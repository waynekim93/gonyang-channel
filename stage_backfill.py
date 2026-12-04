"""지난 영상 일괄 R2 대기열 올리기 (wrangler 로그인 사용 → R2 키 불필요). 1분 간격 publish_at 부여.
사용: python stage_backfill.py --repo C:/경로/채널repo --bucket 버킷 --pub https://pub-xxx.r2.dev --prefix 슬러그 --wrangler-dir C:/wrangler로그인된폴더 [--skip id1,id2] [--only-new]
- 영상: ~/.gonyang/backfill/<video_id>.mp4 (--dir 로 변경) (backfill_download.py 가 받음)
- 오래된 것부터 올려서 최신 영상이 피드 맨 위에 오게 함
"""
import argparse, json, os, subprocess, sys
from datetime import datetime, timedelta, timezone

p = argparse.ArgumentParser()
p.add_argument("--repo", required=True); p.add_argument("--bucket", required=True)
p.add_argument("--pub", required=True); p.add_argument("--prefix", required=True)
p.add_argument("--wrangler-dir", required=True); p.add_argument("--skip", default="")
p.add_argument("--dir", default=os.path.expanduser("~/.gonyang/backfill"))
a = p.parse_args()
sys.path.insert(0, a.repo); os.environ.setdefault("R2_ACCOUNT_ID", "x")
import reels_stage
KST = timezone(timedelta(hours=9))
skip = set(filter(None, a.skip.split(",")))
hist = [h for h in json.load(open(a.repo + "/history.json", encoding="utf-8"))
        if h.get("video_id") and os.path.exists(f"{a.dir}/{h['video_id']}.mp4") and h["video_id"] not in skip]
hist.sort(key=lambda h: h.get("date", ""))
t0 = datetime.now(KST)

def put(key, f, ct):
    r = subprocess.run(f'npx --yes wrangler r2 object put "{a.bucket}/{key}" --file "{f}" --content-type {ct} --remote',
                       shell=True, cwd=a.wrangler_dir, capture_output=True, text=True)
    return "Upload complete" in r.stdout

for i, h in enumerate(hist):
    sid = "backfill_" + h["video_id"]
    m = {"id": sid, "publish_at": (t0 + timedelta(minutes=i)).isoformat(timespec="seconds"), "title": h["title"],
         "caption": reels_stage.caption(h), "category": h.get("category"),
         "video_key": f"{a.prefix}/{sid}.mp4", "video_url": f"{a.pub}/{a.prefix}/{sid}.mp4"}
    tmp = os.path.expanduser("~/.reels-stage-meta.json")
    open(tmp, "w", encoding="utf-8").write(json.dumps(m, ensure_ascii=False))
    ok = put(f"{a.prefix}/{sid}.mp4", f"{a.dir}/{h['video_id']}.mp4", "video/mp4") and put(f"{a.prefix}/{sid}.json", tmp, "application/json")
    print(("OK " if ok else "FAIL ") + f"{i+1}/{len(hist)} {h['title']}", flush=True)
print("DONE", flush=True)
