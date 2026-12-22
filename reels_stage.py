"""릴스 준비(고냥이): 방금 만든 쇼츠 mp4 를 R2 에 올려 (영상 + 문구 json) 인스타 릴스 발행 대기열에 넣는다.
autopilot 직후 별도 단계로 돌며, 실패해도 YouTube 쪽에는 영향 없음 (workflow 에서 continue-on-error).

  python reels_stage.py            # output/ 의 새 영상 중 아직 안 올린 것 (history.json 기준)
  python reels_stage.py --dry      # R2 에 안 올리고 문구만 출력
"""
import argparse
import json
from datetime import datetime, timedelta, timezone

import os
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
    "quiz": ["고양이퀴즈", "고양이상식", "냥이"],
}


def slot_id(publish_at: str) -> str:
    return datetime.fromisoformat(publish_at).strftime("%Y%m%dT%H%M")


TAG_PROMPT = """인스타그램 릴스 문구를 만들어줘. 고양이 지식 채널 '고냥이'의 영상이야.
영상 제목: {title}
영상 주제: {topic}
카테고리: {category}

- intro: 제목을 반복하지 말고, 영상을 보고 싶게 만드는 다른 말로 한 줄 소개 (40자 이내, 이모지 없이, 해시태그 없이)
- tags: 이 영상 내용에 딱 맞는 구체적인 해시태그 8개 (# 없이, 띄어쓰기 없이, 한국어).
  '고양이' 같은 넓은 태그만 쓰지 말고, 영상에 나온 품종(러시안블루, 코리안숏헤어, 페르시안 등)·증상·행동·음식·물건처럼
  세밀한 것을 우선. 영상과 무관한 품종·태그는 절대 넣지 말 것. 넓은 태그는 최대 2개.
JSON으로만 답해: {{"intro": "...", "tags": ["...", ...]}}"""


def smart_text(rec: dict) -> dict | None:
    """영상 제목·주제로 맞춤 소개 문구 + 세부 해시태그를 만든다 (실패하면 None → 카테고리 기본 태그)."""
    try:
        if not os.environ.get("GEMINI_API_KEY"):
            return None
        from google import genai
        from google.genai import types
        import script_writer as sw
        client = genai.Client(api_key=os.environ["GEMINI_API_KEY"], http_options=sw.HTTP)
        prompt = TAG_PROMPT.format(title=rec.get("title", ""), topic=rec.get("topic", ""), category=rec.get("category", ""))
        config = types.GenerateContentConfig(response_mime_type="application/json", temperature=0.4)
        fixed = os.environ.get("GEMINI_MODEL")
        resp = sw._generate(client, [fixed] if fixed else sw.FALLBACK_MODELS, prompt, config)
        d = json.loads(resp.text)
        tags = [str(t).lstrip("#").replace(" ", "") for t in d["tags"] if str(t).strip()][:8]
        intro = str(d["intro"]).strip().replace("#", "")
        return {"intro": intro, "tags": tags} if intro and len(tags) >= 3 else None
    except BaseException as e:  # SystemExit 포함 — 문구 생성 실패가 릴스 준비를 막으면 안 됨
        print(f"  (맞춤 문구 실패 → 기본 태그: {str(e)[:80]})")
        return None


def caption(rec: dict) -> str:
    smart = smart_text(rec)
    if smart:
        intro = f"🐱 {smart['intro']}"
        tags = list(dict.fromkeys(["릴스", "고냥이"] + smart["tags"]))
    else:
        intro = "🐱 고양이에 대한 모든 것 — 고냥이가 짧게, 매일"
        tags = list(dict.fromkeys(["릴스", "고냥이", "고양이", "집사"] + TAGS.get(rec.get("category"), ["고양이상식"])))
    return (rec["title"] + "\n\n" + intro + "\n팔로우하고 놓치지 마세요!\n\n"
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
