"""릴스 준비(고냥이): 방금 만든 쇼츠 mp4 를 R2 에 올려 (영상 + 문구 json) 인스타 릴스 발행 대기열에 넣는다.
autopilot 직후 별도 단계로 돌며, 실패해도 YouTube 쪽에는 영향 없음 (workflow 에서 continue-on-error).

  python reels_stage.py            # output/ 의 새 영상 중 아직 안 올린 것 (history.json 기준)
  python reels_stage.py --dry      # R2 에 안 올리고 문구만 출력
"""
import argparse
import json
from datetime import datetime, timedelta, timezone

import reels_r2
from settings import BASE

KST = timezone(timedelta(hours=9))
TAGS = {
    "health": ["고양이건강", "고양이이상신호", "집사필수"],
    "food": ["고양이사료", "고양이간식", "고양이밥"],
    "care": ["초보집사", "고양이키우기", "고양이돌봄"],
    "danger": ["고양이안전", "고양이위험", "집사주의"],
    "behavior": ["고양이행동", "고양이속마음", "고양이습관"],
    "breed": ["고양이품종", "고양이성격", "묘종"],
    "trivia": ["고양이잡학", "고양이상식", "고양이이야기"],
    "jipsa": ["집사일상", "집사", "냥집사"],
}


def slot_id(publish_at: str) -> str:
    return datetime.fromisoformat(publish_at).strftime("%Y%m%dT%H%M")


def caption(rec: dict) -> str:
    tags = list(dict.fromkeys(["릴스", "고냥이", "고양이", "집사"] + TAGS.get(rec.get("category"), ["고양이상식"])))
    return (rec["title"] + "\n\n🐱 고양이에 대한 모든 것 — 고냥이가 짧게, 매일\n팔로우하고 놓치지 마세요!\n\n"
            "※ 일반적인 고양이 상식이며 수의사의 진단·치료를 대신하지 않습니다. 아픈 증상이 있으면 동물병원에 꼭 문의하세요.\n\n"
            + " ".join("#" + t for t in tags))


def pending(history: list[dict]) -> list[dict]:
    now = datetime.now(KST)
    out = []
    for h in history:
        if not (h.get("publish_at") and h.get("video_id") and h.get("file")):
            continue
        at = datetime.fromisoformat(h["publish_at"])
        if at < now - timedelta(hours=2):  # 이미 지난 회차는 안 올림
            continue
        if not (BASE / "output" / h["file"]).exists():
            continue
        out.append(h)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dry", action="store_true")
    a = p.parse_args()
    history = json.loads((BASE / "history.json").read_text(encoding="utf-8"))
    todo = pending(history)
    print(f"릴스 준비 대상 {len(todo)}편")
    for h in todo:
        sid = slot_id(h["publish_at"])
        meta = {"id": sid, "publish_at": h["publish_at"], "title": h["title"], "caption": caption(h),
                "category": h.get("category"), "video_key": f"gonyang/{sid}.mp4"}
        if a.dry:
            print(json.dumps(meta, ensure_ascii=False, indent=1))
            continue
        if reels_r2.get(f"gonyang/{sid}.json") is not None or reels_r2.get(f"gonyang/done/{sid}") is not None:
            print(f"  {sid} 이미 준비됨 — 건너뜀")
            continue
        reels_r2.put(meta["video_key"], (BASE / "output" / h["file"]).read_bytes(), "video/mp4")
        meta["video_url"] = reels_r2.public_url(meta["video_key"])
        reels_r2.put(f"gonyang/{sid}.json", json.dumps(meta, ensure_ascii=False).encode(), "application/json")  # 영상 뒤에
        print(f"  ✅ {sid} {h['title']}")


if __name__ == "__main__":
    main()
