"""부산 학원·교습소 목록을 나이스 교육정보 개방 포털에서 받아 data.json 으로 저장합니다.
GitHub Actions 가 매주 실행합니다.
인증키는 환경변수로만 받습니다: NEIS_KEY(나이스), KAKAO_REST_KEY(카카오 REST API 키, 주소→좌표 변환용)."""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta

NEIS_KEY = os.environ.get("NEIS_KEY", "").strip()
KAKAO_KEY = os.environ.get("KAKAO_REST_KEY", "").strip()
URL = "https://open.neis.go.kr/hub/acaInsTiInfo"
OUT, CACHE = "data.json", "geocache.json"
MAX_GEOCODE = 30000  # 한 번 실행에 새로 좌표를 찾는 최대 주소 수 (카카오 하루 한도 안쪽)
TIME_BUDGET = 25 * 60  # 좌표 찾기에 쓸 최대 시간(초). 넘으면 찾은 데까지 저장하고 끝냄

GUS = ["중구", "서구", "동구", "영도구", "부산진구", "동래구", "남구", "북구", "해운대구",
       "사하구", "금정구", "강서구", "연제구", "수영구", "사상구", "기장군"]


def has(text, pat):
    return re.search(pat, text or "", re.I) is not None


def classify(name, field, order, course):
    """(대분류, 세부분류, [대상]) 을 돌려줍니다. 독서실은 None."""
    allt = " ".join([name, field, order, course])
    if has(field + course + name, "독서실|스터디카페"):
        return None
    arts_words = "미술|드로잉|웹툰|만화|디자인|공예|피아노|음악|성악|바이올린|기악|실용음악|드럼|기타|첼로|플루트|국악|가야금|무용|발레|댄스|체육|체조|줄넘기|운동|필라테스|요가"
    if has(field, "예능|기예") or has(course + order, arts_words):
        m = "예체능"
        if has(allt, "미술|드로잉|웹툰|만화|디자인|공예|그림"):
            s = "미술"
        elif has(allt, "무용|발레|댄스|체육|체조|줄넘기|운동|필라테스|요가|태권|수영"):
            s = "체육·무용"
        elif has(allt, "음악|피아노|성악|바이올린|기악|실용|드럼|기타|첼로|플루트|국악|가야금|보컬"):
            s = "음악"
        else:
            m, s = "기타", "직업·자격"
    elif has(field, "직업|인문사회|기예") and not has(allt, "초등|키즈|어린이|코딩|중등|고등"):
        m, s = "기타", "직업·자격"
    else:
        m = "학습"
        s = "종합" if has(field + order + name, "종합") else "단과"

    # 대상: 학원 이름에 적힌 말이 있으면 그것만, 없으면 교습과정으로 추정
    t = []
    nm = name + " " + order
    if has(nm, "유아|유치|키즈|kids|영유아|베이비"):
        t.append("유치")
    if has(nm, "초등|어린이|주니어"):
        t.append("초등")
    if has(nm, "중등|중학"):
        t.append("중등")
    if has(nm, "고등|입시|수능|재수|고입|대입"):
        t.append("고등")
    if has(nm, "성인|공무원|취업|자격|직장인|어른"):
        t.append("성인")
    if not t:
        if m == "기타" or has(course, "성인|고시|편입|조무사|미용|바리스타|소믈리에|자동차|부동산|경매|건축|전기|기계|금속|토목|도배|미장|관광|항공|안전관리"):
            t = ["성인"]
        elif has(course, "유아/초·중·고"):
            t = ["유치", "초등", "중등", "고등"]
        elif has(course, "입시|진학"):
            t = ["고등"]
        elif has(course, "보습|보통교과|논술|속독"):
            t = ["초등", "중등", "고등"]
    return m, s, t


def fetch(page):
    q = {"Type": "json", "pIndex": page, "pSize": 1000, "ATPT_OFCDC_SC_CODE": "C10"}
    if NEIS_KEY:
        q["KEY"] = NEIS_KEY
    with urllib.request.urlopen(URL + "?" + urllib.parse.urlencode(q), timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def rows_of(d):
    if "acaInsTiInfo" not in d:
        res = d.get("RESULT", {})
        if res.get("CODE") == "INFO-200":  # 데이터 없음
            return 0, []
        sys.exit("나이스 API 오류: %s %s" % (res.get("CODE"), res.get("MESSAGE")))
    head, body = d["acaInsTiInfo"][0]["head"], d["acaInsTiInfo"][1]["row"]
    return int(head[0]["list_total_count"]), body


def geocode(addr):
    url = "https://dapi.kakao.com/v2/local/search/address.json?" + urllib.parse.urlencode({"query": addr})
    req = urllib.request.Request(url, headers={"Authorization": "KakaoAK " + KAKAO_KEY})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            docs = json.loads(r.read().decode("utf-8")).get("documents", [])
    except urllib.error.HTTPError as e:
        raise RuntimeError("HTTP %s %s" % (e.code, e.read().decode("utf-8", "replace")[:200]))
    if not docs:
        return None
    return [round(float(docs[0]["y"]), 6), round(float(docs[0]["x"]), 6)]


def geocode_safe(addr):
    try:
        return geocode(addr), None
    except Exception as e:
        return None, e


def main():
    if not NEIS_KEY:
        sys.exit("NEIS_KEY 가 비어 있습니다. GitHub Secrets 를 확인하세요.")

    raw, page, total = [], 1, None
    while page <= 50:
        total_now, rows = rows_of(fetch(page))
        total = total if total is not None else total_now
        if page == 1 and rows:
            print("응답 항목 이름:", sorted(rows[0].keys()))  # 필드명 확인용 로그
        raw += rows
        if not rows or len(raw) >= total:
            break
        page += 1
    print("받은 행: %d / 전체 %s" % (len(raw), total))

    acas = {}
    for o in raw:
        g = lambda k: (o.get(k) or "").strip()
        if g("REG_STTUS_NM") and "개원" not in g("REG_STTUS_NM"):
            continue  # 휴원·폐원 제외
        name, addr = g("ACA_NM"), g("FA_RDNMA")
        gu = g("ADMST_ZONE_NM")
        if gu not in GUS:
            gu = next((x for x in sorted(GUS, key=len, reverse=True) if (" " + x + " ") in (" " + addr + " ")), "")
        if not name or gu not in GUS:
            continue
        cls = classify(name, g("REALM_SC_NM"), g("LE_ORD_NM"), g("LE_CRSE_NM"))
        if cls is None:
            continue
        key = g("ACA_ASNUM") or (name + addr)
        a = acas.get(key)
        if a is None:
            m, s, t = cls
            acas[key] = {"n": name, "g": gu, "m": m, "s": s, "t": t,
                         "c": [g("LE_CRSE_NM")] if g("LE_CRSE_NM") else [],
                         "k": g("ACA_INSTI_SC_NM") or "학원", "a": addr}
        else:  # 같은 학원의 다른 교습과정 행은 합치기
            if g("LE_CRSE_NM") and g("LE_CRSE_NM") not in a["c"]:
                a["c"].append(g("LE_CRSE_NM"))
            for x in cls[2]:
                if x not in a["t"]:
                    a["t"].append(x)

    items = list(acas.values())
    if not items:
        sys.exit("받아온 학원이 0곳이라 기존 파일을 유지합니다.")

    cache = {}
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            cache = json.load(f)

    def save_cache():
        with open(CACHE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)

    clean = lambda a: re.sub(r"\s*\(.*?\)\s*$", "", a).strip()
    todo = sorted({clean(it["a"]) for it in items if clean(it["a"]) and clean(it["a"]) not in cache})[:MAX_GEOCODE]
    print("좌표를 새로 찾을 주소: %d곳" % len(todo))
    new, fail, start = 0, 0, time.time()
    if todo and not KAKAO_KEY:
        print("KAKAO_REST_KEY 가 비어 있어 좌표를 찾지 않습니다. GitHub Secrets 를 확인하세요.")
    if todo and KAKAO_KEY:
        # 먼저 3곳만 시험해서 키·설정 문제면 1만 번 헛호출하지 않고 바로 알려 줌
        probe = [geocode_safe(a) for a in todo[:3]]
        if all(err for _, err in probe):
            print("카카오 좌표 변환이 모두 실패했습니다:", probe[0][1])
            print("→ KAKAO_REST_KEY 에 'REST API 키'를 넣었는지, 카카오 앱의 '카카오맵' 사용 설정이 켜져 있는지 확인하세요.")
            todo = []
    if todo and KAKAO_KEY:
        def job(addr):
            try:
                return addr, geocode(addr), None
            except Exception as e:
                return addr, None, e
        with ThreadPoolExecutor(max_workers=6) as ex:
            for addr, pos, err in ex.map(job, todo):
                if err is not None:  # 실패한 주소는 저장하지 않고 다음 실행 때 다시 시도
                    fail += 1
                    if fail <= 5:
                        print("좌표 실패:", addr, err)
                    continue
                cache[addr] = pos
                new += 1
                if new % 500 == 0:
                    save_cache()
                    print("  좌표 %d곳 완료 (%.0f초)" % (new, time.time() - start))
                if time.time() - start > TIME_BUDGET:
                    print("시간이 다 돼서 여기까지 저장합니다. 나머지는 다음 실행 때 이어서 찾습니다.")
                    ex.shutdown(wait=False, cancel_futures=True)
                    break
    print("새로 찾은 좌표: %d곳, 실패 %d곳" % (new, fail))
    save_cache()
    for it in items:
        pos = cache.get(clean(it["a"]))
        if pos:
            it["y"], it["x"] = pos
        it["c"] = ", ".join(it["c"])

    items.sort(key=lambda x: (x["g"], x["n"]))
    old = None
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f).get("items")
    if old == items:
        print("바뀐 내용이 없어 저장하지 않습니다.")
        return
    kst = datetime.now(timezone(timedelta(hours=9))).strftime("%Y-%m-%d")
    with open(OUT, "w", encoding="utf-8") as f:
        f.write('{"updated": "%s", "source": "나이스 교육정보 개방 포털 학원교습소정보", "items": [\n' % kst)
        f.write(",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in items))
        f.write("\n]}\n")
    print("저장 완료: %d곳 (좌표 있음 %d곳)" % (len(items), sum(1 for x in items if "y" in x)))


if __name__ == "__main__":
    main()
