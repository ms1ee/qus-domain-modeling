"""Repair responses at L2 vs L3: how often no file was returned, and how often the response says the PRD
is inconsistent/conflicting/ambiguous (keyword matching; a first count to be replaced by manual coding).
Usage: python analysis/paper/response_flags.py output/Claude-Haiku-5.5/kg-1216"""
import glob, os, re, sys
FLAG = re.compile(r"(PRD|requirement|spec)[^.\n]{0,80}(inconsisten|conflict|contradict|ambiguous|disagree)"
                  r"|(inconsisten|conflict|contradict|ambiguous)[^.\n]{0,80}(PRD|requirement|spec)", re.I)
root = sys.argv[1]
for lvl in (2, 3):
    tot = nofile = flag = 0
    by = {}
    for f in sorted(glob.glob(os.path.join(root, f"*-fb{lvl}-iter-*", "rounds", "0[1-9]", "response.txt"))):
        t = open(f, encoding="utf-8", errors="replace").read()
        tot += 1; nofile += '<file ' not in t
        hit = bool(FLAG.search(t)); flag += hit
        cond = os.path.basename(f.split("/rounds/")[0]).split("-fb")[0].rsplit("-", 1)[0]
        a = by.setdefault(cond, [0, 0]); a[0] += hit; a[1] += 1
    print(f"L{lvl}: repairs {tot}, no file {nofile}, PRD issue flagged {flag}")
    for k, (h, n) in sorted(by.items()): print(f"   {k}: {h}/{n}")
