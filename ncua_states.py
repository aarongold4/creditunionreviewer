#!/usr/bin/env python3
"""Refresh data/state_cus.json from NCUA's quarterly 5300 Call Report data.

Lists the largest federally insured credit unions headquartered in each state
that are NOT already on the site (matched by NCUA charter number), with the
facts NCUA publishes: name, city, members, total assets, charter type, year
organized and website. Nothing here is editorial; every field comes from NCUA.

Usage:
    python3 ncua_states.py              # newest quarter NCUA has published
    python3 ncua_states.py 2026-06      # a specific quarter (YYYY-MM)
    python3 ncua_states.py --zip FILE   # a zip you already downloaded

Run it when NCUA publishes a new quarter (about 8 weeks after quarter end),
then build. CU_TYPE 3 (not NCUA insured) is always excluded.
"""
import csv, datetime, io, json, re, sys, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).parent
PER_STATE = 15
URL = "https://ncua.gov/files/publications/analysis/call-report-data-{q}.zip"

# NCUA's call-report website field is cut off for long domains; full addresses from mapping.ncua.gov (keyed by charter).
WEBSITE_OVERRIDES = {
    63613: "https://www.dakotaplainscreditunion.com",
    242: "https://www.gulfcoastcommunityfcu.org",
    13476: "https://www.carolinafoothillsfcu.coop",
    8428: "https://www.advantagepluscreditunion.com",
    68442: "https://www.peopleschoicecreditunion.com",
    3391: "https://www.richlandfederalcreditunion.com",
    61336: "https://www.community-credit-union.org",
    7573: "https://www.cofcu.org",
    61522: "https://vibecu.com",  # www.vibecu.com returned 404 on 2026-12-21
    # www. host fails to connect or TLS handshake (2026-12-24); the bare domain loads the credit union's site.
    4746: "https://nhfcu.org",
    66710: "https://heartlandcu.org",
    63899: "https://members1cu.com",
    64462: "https://nshcu.virtualcu.net",
}

# NCUA's call-report CITY field is cut at 15 characters; full names confirmed on mapping.ncua.gov.
CITY_OVERRIDES = {
    "South Sioux Cit": "South Sioux City",
    "Fort Walton Bea": "Fort Walton Beach",
    "South Charlesto": "South Charleston",
    "North Charlesto": "North Charleston",
    "West Valley Cit": "West Valley City",
    "Huntington Beac": "Huntington Beach",
    "Colorado Spring": "Colorado Springs",
    "Clinton Townshi": "Clinton Township",
    "Farmington Hill": "Farmington Hills",
    "Fort Leonard Wo": "Fort Leonard Wood",
    "International F": "International Falls",
    "Charlotte Amali": "Charlotte Amalie",
    "South Burlingto": "South Burlington",
}

# Display-name fixes for NCUA's 35-character, all-caps legal names (keyed by charter).
NAME_OVERRIDES = {
    18550: "RTP Federal Credit Union",
    68750: "UBI Financial Credit Union",
    24223: "USF Federal Credit Union",
}
# Whole-name fixes keyed by the NCUA CU_NAME string (state-independent).
LEGAL_OVERRIDES = {
    "SOOPER CU DBA CLIMB CU": "Climb Credit Union",
    "DENVER COMMUNITY CU D.B.A. ZING CU": "Zing Credit Union",
    "METRO CU": "Metro Credit Union",
    "VERVE, A CREDIT UNION": "Verve, a Credit Union",
    "MUNICIPAL EMPL.CREDIT UNION OF BALT": "Municipal Employees Credit Union of Baltimore",
    "UNIVERSITY OF VA COMMUNITY CU": "University of Virginia Community Credit Union",
    "COMMUNITY FIRST CREDIT UNION OF FLO": "Community First Credit Union of Florida",
    "CENTRAL VERMONT MEDICAL CENTER,INC.": "Central Vermont Medical Center Credit Union",
    "MEMBERS FIRST CREDIT UNION OF N.H.": "Members First Credit Union of New Hampshire",
    "NEW CASTLE COUNTY DELAWARE EM": "New Castle County Delaware Employees Federal Credit Union",
    "DELAWARE RIVER & BAY AUTH EMP": "Delaware River & Bay Authority Employees Federal Credit Union",
    "MISSOURI ELECTRIC COOPERATIVES EMPL": "Missouri Electric Cooperatives Employees Credit Union",
    "CREDIT UNION OF SOUTHERN CA, A": "Credit Union of Southern California",
    "CREDIT UNION OF COLORADO, A": "Credit Union of Colorado",
    "CREDIT UNION OF NEW JERSEY, A": "Credit Union of New Jersey",
    "U. S. EMPLOYEES O. C.": "U.S. Employees O.C. Federal Credit Union",
    "F R B": "FRB Federal Credit Union",
    "DEPT OF LABOR": "Department of Labor Federal Credit Union",
    "I. H. MISSISSIPPI VALLEY": "IH Mississippi Valley Credit Union",
    "R.I.A.": "RIA Federal Credit Union",
    "O.A.S. STAFF": "OAS Staff Federal Credit Union",
    "N G M EMPLOYEES": "NGM Employees Federal Credit Union",
    "A.C.P.E.": "A.C.P.E. Federal Credit Union",
    "L & N": "L&N Federal Credit Union",
    "S. C. STATE": "S.C. State Federal Credit Union",
    "U. T.": "U.T. Federal Credit Union",
    "CU HAWAII": "CU Hawaii Federal Credit Union",
    "UNITED STATES SENATE": "United States Senate Federal Credit Union",
    "ALASKA DIST ENGINEERS": "Alaska District Engineers Federal Credit Union",
    "U.S. EAGLE": "U.S. Eagle Federal Credit Union",
    "AFL CIO EMPLOYEES": "AFL-CIO Employees Federal Credit Union",
    "FEDEX EMPLOYEES CREDIT ASSOCIATION": "FedEx Employees Credit Association",
    "JEANNE D'ARC": "Jeanne D'Arc Credit Union",
}
# Word-level casing (brands NCUA stores in caps).
WORDS = {
    "ONEAZ": "OneAZ", "USALLIANCE": "USAlliance", "ITHINK": "iThink", "LINCONE": "LincOne",
    "AMERICU": "AmeriCU", "COREPLUS": "CorePlus", "BLUCURRENT": "BluCurrent",
    "SELFRELIANCE": "SelfReliance", "TRUWEST": "TruWest", "MEMBERSFIRST": "MembersFirst",
    "MEMBERSOWN": "MembersOwn", "ONENEBRASKA": "OneNebraska", "PEOPLESCHOICE": "PeoplesChoice",
    "SECURITYPLUS": "SecurityPlus", "TRUSERVICE": "TruService", "TRUGROCER": "TruGrocer",
    "ALLSOUTH": "AllSouth", "CENTURYFIRST": "CenturyFirst", "RIVERTRUST": "RiverTrust",
    "WINSOUTH": "WinSouth", "SUNWEST": "SunWest", "TOPLINE": "TopLine", "TRUSTONE": "TruStone",
    "TRUSTAR": "TruStar", "ONPATH": "OnPath", "BRIGHTBRIDGE": "BrightBridge",
    "STAGEPOINT": "StagePoint", "UNIWYO": "UniWyo", "CPORT": "cPort", "OKUNITY": "OKUnity",
    "COAST360": "Coast360", "COASTAL1": "Coastal1", "MEMBERS1ST": "Members1st",
    "WESTCONSIN": "WESTconsin", "COVANTAGE": "CoVantage", "LISTERHILL": "Listerhill",
    "MULTIPLI": "Multipli", "SHAREFAX": "Sharefax", "WESTREET": "WeStreet",
    "SELF-HELP": "Self-Help", "Y-12": "Y-12", "MID-HUDSON": "Mid-Hudson", "DOVER-PHILA": "Dover-Phila",
    "KEMBA": "KEMBA", "DUTRAC": "DuTrac", "DUPONT": "DuPont", "WESTSTAR": "WestStar",
    "NUVISION": "NuVision", "PENAIR": "PenAir", "PROFED": "ProFed", "MIDAMERICA": "MidAmerica",
    "SKY": "Sky",
    "1ST": "1st", "OF": "of", "AND": "and", "THE": "the", "A": "a", "ST.": "St.", "D.C.": "D.C.",
}
ACRONYMS = {"BMI", "EECU", "GECU", "JSC", "DATCU", "APL", "IDB", "LGE", "CDC", "HAPO", "SELCO",
            "IQ", "EDU", "ABNB", "CAMC", "WYHY", "REV", "SAFE", "MAX", "GTE", "CSE", "AFL", "CIO",
            "HFS", "CU", "UARK", "SRP", "CPM", "MTC", "SPC", "DC", "EP", "FD", "NASA", "ELGA",
            "USA", "VAPR", "AERO", "ALL", "IN", "MSD", "TVA", "OAS", "MY", "ONE", "UW", "AFCU",
            "US", "TDECU", "NJ", "NY", "NH", "WV", "ACBA", "IBEW", "EFCU", "CIT-CO", "SIU"}
# Words kept capitalized normally even though short (avoid making ordinary words acronyms).
NOT_ACRONYM = {"ALL", "IN", "ONE", "MY", "SAFE", "MAX", "REV", "AERO"}
BRAND_CAPS = {("ALL", "IN"): "ALL IN", ("MAX",): "MAX", ("SAFE",): "SAFE", ("AERO",): "AERO",
              ("REV",): "REV", ("ONE",): "ONE", ("MY",): "MY"}


def word(w):
    if w in WORDS:
        return WORDS[w]
    letters = re.sub(r"[^A-Z]", "", w)
    if w in ACRONYMS and w not in NOT_ACRONYM:
        return w
    if letters and len(letters) <= 4 and not re.search(r"[AEIOU]", letters):
        return w  # SRP, CPM, ... (no vowels → initialism)
    return "-".join(p[:1] + p[1:].lower() for p in w.split("-"))


def display_name(legal, cu_type, charter):
    if charter in NAME_OVERRIDES:
        return NAME_OVERRIDES[charter]
    if legal in LEGAL_OVERRIDES:
        return LEGAL_OVERRIDES[legal]
    toks = legal.replace(",", " ,").split()
    if tuple(toks) in BRAND_CAPS:
        base = BRAND_CAPS[tuple(toks)]
    else:
        out = [word(t) for t in toks]
        if out and out[0] in ("of", "and", "a", "the"):
            out[0] = out[0].capitalize()
        base = " ".join(out).replace(" ,", ",")
    if re.search(r"\b(CREDIT UNION|CREDIT ASSOCIATION|CREDIT ASSN)\b", legal):
        return base
    return base + (" Federal Credit Union" if cu_type == "1" else " Credit Union")


def clean_site(u):
    u = (u or "").strip().strip("/")
    if not u or u.lower() in ("n/a", "na", "none"):
        return None
    u = re.sub(r"^https?://", "", u, flags=re.I).strip("/")
    if " " in u or "." not in u:
        return None
    return "https://" + u.lower()


def fetch(quarter=None):
    if quarter:
        qs = [quarter]
    else:
        today = datetime.date.today()
        qs = []
        y, m = today.year, (today.month - 1) // 3 * 3
        for _ in range(6):
            if m == 0:
                y, m = y - 1, 12
            qs.append(f"{y}-{m:02d}")
            m -= 3
    for q in qs:
        try:
            with urllib.request.urlopen(URL.format(q=q), timeout=120) as r:
                data = r.read()
            if data[:2] == b"PK":
                return q, data
        except Exception:
            continue
    raise SystemExit(f"No NCUA call report zip found for {qs}")


def main():
    args = sys.argv[1:]
    if args[:1] == ["--zip"]:
        data = Path(args[1]).read_bytes()
        m = re.search(r"(\d{4}-\d{2})", args[1])
        quarter = m.group(1) if m else "unknown"
    else:
        quarter, data = fetch(args[0] if args else None)
    z = zipfile.ZipFile(io.BytesIO(data))

    def rows(name):
        return csv.DictReader(io.TextIOWrapper(z.open(name), encoding="latin-1"))

    fs = {r["CU_NUMBER"]: r for r in rows("FS220.txt")}
    fd = {r["CU_NUMBER"]: r for r in rows("FS220D.txt")}
    cus = json.load(open(ROOT / "data/creditunions.json"))["credit_unions"]
    on_site = {c.get("ncua_charter") for c in cus}
    by, totals = {}, {}
    for r in rows("FOICU.txt"):
        if r["CU_TYPE"] not in ("1", "2"):
            continue  # 3 = not federally insured
        st = r["STATE"]
        totals[st] = totals.get(st, 0) + 1
        n = int(r["CU_NUMBER"])
        if n in on_site:
            continue
        f = fs.get(r["CU_NUMBER"], {})
        try:
            assets = float(f.get("ACCT_010") or 0)
            members = int(float(f.get("ACCT_083") or 0))
        except ValueError:
            continue
        yr = r["YEAR_OPENED"].strip()
        by.setdefault(st, []).append({
            "charter": n,
            "name": display_name(r["CU_NAME"].strip(), r["CU_TYPE"], n),
            "ncua_name": r["CU_NAME"].strip(),
            "city": (lambda t: CITY_OVERRIDES.get(t, t))(" ".join(w.capitalize() for w in r["CITY"].strip().split())),
            "charter_type": "federal" if r["CU_TYPE"] == "1" else "state",
            "founded": int(yr) if yr.isdigit() and int(yr) > 1800 else None,
            "members": members,
            "assets": round(assets),
            "website": WEBSITE_OVERRIDES.get(n) or clean_site(fd.get(r["CU_NUMBER"], {}).get("Acct_891")),
        })
    out = {"source": "NCUA 5300 Call Report quarterly data",
           "quarter": quarter, "generated": datetime.date.today().isoformat(),
           "per_state": PER_STATE, "totals": totals, "states": {}}
    for st, lst in by.items():
        lst.sort(key=lambda x: -x["assets"])
        out["states"][st] = lst[:PER_STATE]
    (ROOT / "data/state_cus.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"quarter {quarter}: wrote {sum(len(v) for v in out['states'].values())} credit unions "
          f"across {len(out['states'])} states/territories")


if __name__ == "__main__":
    main()
