"""Temporärer Test: Struktur der mediaComposition und Untertitel der SRF-Videos aus den Snapshots, startTime im Player."""
import glob, json, re, sys
sys.path.insert(0, "pipeline")
import requests
from channels import srf_video

s = requests.Session(); s.headers["User-Agent"] = srf_video.UA
urns = set()
for f in glob.glob("public/data/history/*.json"):
    for row in json.load(open(f))["werte"].values():
        for h in ((row or {}).get("news") or {}).get("schlagzeilen", []):
            u = srf_video.video_urn(h)
            if u: urns.add(u)
for urn in sorted(urns):
    r = s.get(srf_video.IL.format(urn=urn), timeout=30)
    print("==", urn, r.status_code)
    if r.status_code != 200: continue
    mc = r.json()
    print("  chapterUrn", mc.get("chapterUrn"), "segmentUrn", mc.get("segmentUrn"), "chapters", len(mc.get("chapterList") or []))
    for ch in (mc.get("chapterList") or [])[:3]:
        print("  ch", ch.get("urn"), ch.get("title"), ch.get("duration"), "fullLength", ch.get("fullLengthUrn"), ch.get("fullLengthMarkIn"),
              "subs", [(x.get("format"), x.get("locale"), x.get("type"), (x.get("url") or "")[:90]) for x in ch.get("subtitleList") or []])
    res = srf_video.laden(urn, s)
    print("  laden:", res["status"], res.get("fehler"), len(res.get("cues", [])), "cues", res.get("cues", [])[:3])
    if res.get("cues"):
        txt = " ".join(c[1] for c in res["cues"])
        for w in ("silber", "schmid", "andri"):
            print("   ", w, [txt[max(0, m.start()-60):m.start()+60] for m in re.finditer(w, txt, re.I)][:4])
# Positivtest: Arena-Artikel mit Silberschmidt, eingebettetes Video
import json as _j
cfg = _j.load(open("pipeline/config.json"))
P = {p["id"]: p for p in cfg["kandidierende"]}
art = s.get("https://www.srf.ch/news/schweiz/arena-zu-bundesbudget-2027-schon-vor-dem-showdown-im-parlament-fliegen-die-fetzen", timeout=30).text
vids = sorted(set(m.lower() for m in srf_video.URN_RE.findall(art)))
print("Arena-Artikel: Video-URNs", vids)
for urn in vids[:4]:
    res = srf_video.laden(urn, s)
    print(" ", urn, res["status"], res.get("fehler"), len(res.get("cues", [])))
    for pid in ("andri-silberschmidt", "priska-seiler-graf", "mario-fehr"):
        if res.get("cues"):
            print("   ", pid, srf_video.suchen(res["cues"], P[pid]))
# Player: versteht SRF Play den Parameter startTime?
page = s.get("https://www.srf.ch/play/tv/late-night-switzerland/video/x?urn=" + sorted(urns)[0], timeout=30).text
print("startTime in HTML:", [page[max(0, m.start()-100):m.start()+100] for m in re.finditer("startTime|start_time|position=", page)][:5])
js = set(re.findall(r'<script[^>]+src="([^"]+)"', page)) | set(re.findall(r'"(/play/[^"]+\.js)"', page)) | set(re.findall(r'(https://[^"\s]+srf[^"\s]+\.js)', page))
print("JS-Dateien", len(js), list(js)[:20])
for j in list(js)[:60]:
    u = j if j.startswith("http") else "https://www.srf.ch" + j
    try:
        t = s.get(u, timeout=30).text
    except Exception:
        continue
    for m in list(re.finditer(r"startTime", t))[:3]:
        print("  startTime in", u[-60:], t[max(0, m.start()-120):m.start()+120].replace("\n", " "))
