#!/usr/bin/env python3
"""每月查核法規：讀全國法規資料庫開放資料（zip），比對後更新 laws.json。
用法：python3 scripts/update_laws.py law.zip order.zip [laws.json]
資料來源：法務部全國法規資料庫 https://law.moj.gov.tw/
任何一部找不到、日期或條文異常就整批停止、不寫檔，避免用壞資料蓋掉正常資料。"""
import datetime, io, json, os, re, sys, zipfile

WATCH = {
    "D0120001": "消防法",
    "D0120002": "消防法施行細則",
    "D0120054": "消防安全設備檢修及申報辦法",
    "D0120079": "防火管理人訓練與專業機構登錄及管理辦法",
}

def load(path):
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".json")]
        if len(names) != 1:
            raise SystemExit(f"{path}：預期 1 個 JSON，實際 {names}")
        d = json.loads(z.read(names[0]).decode("utf-8-sig"))
    if not isinstance(d.get("Laws"), list) or not d["Laws"]:
        raise SystemExit(f"{path}：沒有 Laws 清單，欄位可能改了：{list(d)[:8]}")
    return d

def clean(t):
    return re.sub(r"[ \t\u3000]+", " ", str(t or "").replace("\r", "")).strip()

def pick(docs):
    out = {}
    for d in docs:
        for law in d["Laws"]:
            m = re.search(r"pcode=([A-Z]\d{7})", str(law.get("LawURL", "")), re.I)
            code = m.group(1).upper() if m else ""
            if code not in WATCH:
                continue
            arts = {clean(a.get("ArticleNo")): clean(a.get("ArticleContent"))
                    for a in law.get("LawArticles") or [] if a.get("ArticleType") == "A"}
            date = str(law.get("LawModifiedDate") or "")
            if not re.fullmatch(r"\d{8}", date) or len(arts) < 5 or not all(arts.values()):
                raise SystemExit(f"{WATCH[code]}：日期或條文異常（{date!r}，{len(arts)} 條）")
            out[code] = {"name": clean(law.get("LawName")), "modified": date,
                         "abandoned": bool(clean(law.get("LawAbandonNote"))),
                         "note": clean(law.get("LawEffectiveNote")), "articles": arts}
    miss = [WATCH[c] for c in WATCH if c not in out]
    if miss:
        raise SystemExit("找不到法規：" + "、".join(miss))
    return out

def diff(old, new):
    keys = list(new) + [k for k in old if k not in new]
    return [{"no": k, "old": old.get(k, ""), "new": new.get(k, "")} for k in keys if old.get(k, "") != new.get(k, "")]

def main():
    path = sys.argv[3] if len(sys.argv) > 3 else "laws.json"
    docs = [load(sys.argv[1]), load(sys.argv[2])]
    now = pick(docs)
    prev = {"laws": {}, "changes": []}
    if os.path.exists(path):
        prev = json.load(open(path, encoding="utf-8"))
        if prev.get("app") != "fire-laws":
            raise SystemExit("laws.json 不是本系統的檔案")
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    changes = list(prev.get("changes") or [])
    for code, law in now.items():
        o = prev["laws"].get(code)
        if not o:
            continue
        if law["modified"] < o["modified"]:
            raise SystemExit(f"{law['name']}：新資料日期比舊的早，停止更新")
        arts = diff(o["articles"], law["articles"])
        if len(law["articles"]) * 2 < len(o["articles"]):
            raise SystemExit(f"{law['name']}：條文少一半以上，請人工確認")
        if law["modified"] != o["modified"] or arts or law["abandoned"] != o.get("abandoned", False):
            changes.insert(0, {"pcode": code, "name": law["name"], "from": o["modified"], "to": law["modified"],
                               "at": today.strftime("%Y-%m-%d"), "abandoned": law["abandoned"], "articles": arts})
            print("有修正：", law["name"], o["modified"], "→", law["modified"], len(arts), "條")
    out = {"app": "fire-laws", "v": 1, "checkedAt": today.isoformat(timespec="seconds"),
           "source": "法務部全國法規資料庫", "sourceDate": clean(docs[1].get("UpdateDate")),
           "laws": now, "changes": changes[:20]}
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    print("查核完成：", "、".join(f"{v['name']} {v['modified']}" for v in now.values()))

if __name__ == "__main__":
    main()
