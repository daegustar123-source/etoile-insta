"""에뜨왈 인스타 자동 게시: queue.json에서 시간이 된 게시물을 올리고 posted.json에 기록."""
import json, os, sys, time, datetime, urllib.request, urllib.parse

TOKEN = os.environ["IG_ACCESS_TOKEN"].strip()
# EAA로 시작하면 페이스북 그래프(통합 로그인·시스템 사용자 토큰), 아니면 인스타 그래프
API = "https://graph.facebook.com/v22.0" if TOKEN.startswith("EAA") else "https://graph.instagram.com/v22.0"
USER = os.environ["IG_USER_ID"].strip()
REPO = os.environ["GITHUB_REPOSITORY"]
RAW = f"https://raw.githubusercontent.com/{REPO}/main/posts"

def call(path, params, method="POST"):
    params = dict(params, access_token=TOKEN)
    data = urllib.parse.urlencode(params).encode()
    url = f"{API}/{path}"
    if method == "GET":
        req = urllib.request.Request(url + "?" + data.decode())
    else:
        req = urllib.request.Request(url, data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print("API error:", e.read().decode(), file=sys.stderr); raise

def wait_ready(cid):
    for _ in range(30):
        st = call(cid, {"fields": "status_code"}, "GET").get("status_code")
        if st == "FINISHED": return
        if st == "ERROR": raise RuntimeError(f"container {cid} error")
        time.sleep(5)
    raise RuntimeError("timeout")

def publish(post):
    pid = post["id"]
    cap = open(f"posts/{pid}/caption.txt", encoding="utf-8").read().strip()
    urls = [f"{RAW}/{pid}/{i}.jpg" for i in range(1, post["images"] + 1)]
    if len(urls) == 1:
        c = call(f"{USER}/media", {"image_url": urls[0], "caption": cap})["id"]
    else:
        tags = post.get("user_tags", {})
        kids = []
        for i, u in enumerate(urls, 1):
            prm = {"image_url": u, "is_carousel_item": "true"}
            if str(i) in tags: prm["user_tags"] = json.dumps(tags[str(i)])
            kids.append(call(f"{USER}/media", prm)["id"])
        for k in kids: wait_ready(k)
        prm = {"media_type": "CAROUSEL", "children": ",".join(kids), "caption": cap}
        if post.get("collaborators"): prm["collaborators"] = json.dumps(post["collaborators"])
        try:
            c = call(f"{USER}/media", prm)["id"]
        except Exception:
            prm.pop("collaborators", None)  # 공동작업 초대가 막히면 태그만 두고 게시
            c = call(f"{USER}/media", prm)["id"]
    wait_ready(c)
    return call(f"{USER}/media_publish", {"creation_id": c})["id"]

def main():
    q = json.load(open("queue.json", encoding="utf-8"))
    done = json.load(open("posted.json", encoding="utf-8"))
    now = datetime.datetime.now(datetime.timezone.utc)
    force = os.environ.get("FORCE_ID", "")
    for p in q["posts"]:
        if p["id"] in done["posted"]: continue
        due = datetime.datetime.fromisoformat(p["publish_at"]) <= now
        if not (due or p["id"] == force): continue
        mid = publish(p)
        done["posted"][p["id"]] = {"media_id": mid, "at": now.isoformat()}
        print("published", p["id"], mid)
        break  # 한 번 실행에 1개만
    json.dump(done, open("posted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
