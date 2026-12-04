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
# Player: versteht SRF Play den Parameter startTime?
page = s.get("https://www.srf.ch/play/tv/late-night-switzerland/video/x?urn=" + sorted(urns)[0], timeout=30).text
js = set(re.findall(r'src="([^"]+\.js)"', page))
print("JS-Dateien", len(js))
for j in list(js)[:40]:
    u = j if j.startswith("http") else "https://www.srf.ch" + j
    try:
        t = s.get(u, timeout=30).text
    except Exception:
        continue
    for m in re.finditer(r"startTime", t):
        print("  startTime in", u[-60:], t[max(0, m.start()-80):m.start()+80].replace("\n", " "))
        break
