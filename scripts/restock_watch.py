"""彩虹社官方商店補貨監控：每 60 秒檢查 watch/restock.txt 的商品，有貨就推 LINE（失敗退回 Telegram）。"""
import os, re, sys, time, json, urllib.request, urllib.parse, subprocess

LIST = os.path.join(os.path.dirname(__file__), "..", "watch", "restock.txt")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
DURATION = int(os.environ.get("WATCH_SECONDS", "2100"))  # 每次 job 監看 35 分鐘
INTERVAL = 60


def load():
    with open(LIST, encoding="utf-8") as f:
        return [l.strip() for l in f if l.strip() and not l.startswith("#")]


def remove(url):
    with open(LIST, encoding="utf-8") as f:
        lines = f.readlines()
    with open(LIST, "w", encoding="utf-8") as f:
        f.writelines(l for l in lines if l.strip() != url)


def check(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ja"})
    html = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    m = re.search(r'<meta property="og:title" content="([^"｜]+)', html)
    title = m.group(1) if m else url
    # 任一規格 js-is-available=true 即視為有貨
    avail = re.search(r'js-is-available"\s+value="true"', html) is not None
    if not avail and "js-is-available" not in html:
        raise RuntimeError("頁面結構改變，找不到庫存標記")
    return title, avail


def line(text):
    body = json.dumps({"to": os.environ["LINE_USER_ID"],
                       "messages": [{"type": "text", "text": text}]}).encode()
    req = urllib.request.Request("https://api.line.me/v2/bot/message/push", body, {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {os.environ['LINE_CHANNEL_ACCESS_TOKEN']}",
    })
    urllib.request.urlopen(req, timeout=20)


def notify(text):
    """優先 LINE，失敗或沒設定才退回 Telegram。"""
    if os.environ.get("LINE_CHANNEL_ACCESS_TOKEN") and os.environ.get("LINE_USER_ID"):
        try:
            line(text); print("已推 LINE"); return
        except Exception as e:
            print("LINE 失敗，改推 Telegram：", e, file=sys.stderr)
            text += "\n（LINE 推播失敗，改用 Telegram）"
    tg(text); print("已推 Telegram")


def tg(text):
    data = urllib.parse.urlencode({
        "chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text,
        "disable_web_page_preview": "false",
    }).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage", data, timeout=20)


def commit(msg):
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    subprocess.run(["git", "config", "user.name", "github-actions[bot]"])
    subprocess.run(["git", "config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com"])
    subprocess.run(["git", "add", LIST])
    subprocess.run(["git", "commit", "-m", msg])
    subprocess.run(["git", "pull", "--rebase"])
    subprocess.run(["git", "push"])


def main():
    end = time.time() + DURATION
    fails = {}
    while True:
        urls = load()
        if not urls:
            print("清單是空的，結束"); return
        for url in urls:
            try:
                title, avail = check(url)
                fails[url] = 0
                print(time.strftime("%H:%M:%S"), "有貨" if avail else "缺貨", title)
                if avail:
                    notify(f"🔔 補貨了！快去買！\n{title}\n{url}")
                    remove(url)
                    commit(f"restock: {title} 已補貨，移出監控")
            except Exception as e:
                fails[url] = fails.get(url, 0) + 1
                print("檢查失敗", url, e, file=sys.stderr)
                if fails[url] == 10:  # 連續 10 分鐘失敗才提醒一次
                    notify(f"⚠️ 補貨監控連續失敗：{url}\n{e}")
        if time.time() + INTERVAL > end:
            return
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
