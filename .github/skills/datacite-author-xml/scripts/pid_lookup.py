#!/usr/bin/env python3
"""Look up ORCIDs (people) and RORs (institutions) for DataCite creators.

Stdlib only, no dependencies. Deterministic matching and API calls are done
here; interpreting messy author text and final judgement calls are left to the
agent. Confirmed PIDs, "none" decisions and institution roll-up aliases are
cached so they are never re-asked.

Sources (in order), then APIs as fallback:
  1. Local CSV cache (cache/people.csv, cache/institutions.csv) - confirmed and
     "none" decisions. Searched first; no network.
  2. ORCID and ROR public APIs - fallback when not cached.

Institution aliases (cache/institution_aliases.csv) roll sub-units up to a
canonical institution before matching (e.g. AIMS@JCU -> James Cook University).

Subcommands
-----------
resolve                Read a JSON spec of authors (stdin or --in), emit an
                       enriched JSON result with matches, API fallbacks, flags.
person                 Look up one person by --first/--last (debug).
institution            Look up one institution by --name (debug).
cache-add-person       Append a confirmed/none person decision.
cache-add-institution  Append a confirmed/none institution decision.
cache-add-alias        Append an institution roll-up alias.

JSON input for `resolve`:
{
  "authors": [
    {
      "id": 1,
      "name_type": "Personal",                 # or "Organizational"
      "first": "Madison", "last": "Becker",     # persons only
      "org_name": "Madison Becker",             # organisational authors only
      "given_orcid": "https://orcid.org/0000-...",   # optional
      "institutions": ["Australian Institute of Marine Science"]
    }
  ]
}
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = SKILL_ROOT / "cache"
PEOPLE_CACHE = CACHE_DIR / "people.csv"
INSTITUTIONS_CACHE = CACHE_DIR / "institutions.csv"
ALIASES_CACHE = CACHE_DIR / "institution_aliases.csv"

PEOPLE_FIELDS = ["name", "first", "last", "orcid", "decision"]
INSTITUTION_FIELDS = ["name", "ror_name", "ror", "decision"]
ALIAS_FIELDS = ["alias", "canonical_name"]

NULL_TOKENS = {"", "not found", "none", "n/a", "tbd", "unable to determine"}

PERSON_MATCH = 0.90
PERSON_AMBIG_DELTA = 0.06
PERSON_FLOOR = 0.62
INST_MATCH = 0.88
INST_FLOOR = 0.60


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------
def norm(s) -> str:
    if s is None:
        return ""
    return re.sub(r"[^a-z0-9 ]", "", str(s).lower()).strip()


def ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


def clean_id(value, must_contain: str):
    if value is None:
        return None
    v = str(value).strip()
    if v.lower() in NULL_TOKENS:
        return None
    return v if must_contain in v.lower() else None


def is_initials(s) -> bool:
    """True for initials-only given names like 'JC', 'M.R.', 'VZ'."""
    t = re.sub(r"[.\s]", "", str(s or ""))
    return 1 <= len(t) <= 3 and t.isalpha() and t.isupper()


def given_initials(s) -> str:
    """First letter of each token in a given name, e.g. 'Julie C' -> 'JC'."""
    return "".join(p[0] for p in re.split(r"[\s.\-]+", str(s or "").strip()) if p).upper()


# --------------------------------------------------------------------------
# Cache loading
# --------------------------------------------------------------------------
def _load_csv(path: Path) -> list:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_sources():
    people = _load_csv(PEOPLE_CACHE)
    insts = _load_csv(INSTITUTIONS_CACHE)
    aliases = {norm(r.get("alias")): r.get("canonical_name", "").strip()
               for r in _load_csv(ALIASES_CACHE) if r.get("alias")}
    meta = {
        "cache_people": len(people),
        "cache_institutions": len(insts),
        "cache_aliases": len(aliases),
    }
    return people, insts, aliases, meta


def _append_csv(path: Path, fields: list, record: dict, key_fields: list) -> bool:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    existing = _load_csv(path)

    def key(row):
        return tuple(norm(row.get(f, "")) for f in key_fields)

    rec_key = key(record)
    for row in existing:
        if key(row) == rec_key:
            return False
    write_header = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        if write_header:
            w.writeheader()
        w.writerow({k: record.get(k, "") for k in fields})
    return True


# --------------------------------------------------------------------------
# Person matching
# --------------------------------------------------------------------------
def score_person(q_first, q_last, r_first, r_last, r_name) -> float:
    qf, ql = norm(q_first), norm(q_last)
    rf, rl = norm(r_first), norm(r_last)
    if not rl and r_name:
        parts = norm(r_name).split()
        if parts:
            rl, rf = parts[-1], parts[0]
    last_score = ratio(ql, rl)
    if qf and rf:
        if qf == rf:
            first_score = 1.0
        elif len(qf) == 1 or len(rf) == 1:
            first_score = 1.0 if qf[0] == rf[0] else 0.25
        elif qf.startswith(rf) or rf.startswith(qf):
            first_score = 0.92
        else:
            first_score = ratio(qf, rf)
    else:
        first_score = 0.5
    return round(0.6 * last_score + 0.4 * first_score, 4)


def match_person(author: dict, people: list) -> dict:
    qf, ql = author.get("first", ""), author.get("last", "")
    scored = []
    for p in people:
        s = score_person(qf, ql, p.get("first"), p.get("last"), p.get("name"))
        if s >= PERSON_FLOOR:
            scored.append((s, p))
    scored.sort(key=lambda x: x[0], reverse=True)

    candidates = [
        {"name": p.get("name") or f"{p.get('first', '')} {p.get('last', '')}".strip(),
         "orcid": clean_id(p.get("orcid"), "orcid.org"),
         "decision": p.get("decision"), "score": s}
        for s, p in scored[:5]
    ]
    flags, status, selected = [], "not_found", None
    if candidates:
        best = candidates[0]["score"]
        within = [c for c in candidates if best - c["score"] <= PERSON_AMBIG_DELTA]
        if best >= PERSON_MATCH and len(within) == 1:
            status = "matched"
            selected = candidates[0]["orcid"]
            if candidates[0]["decision"] == "none":
                flags.append("cached decision: no ORCID (none)")
        elif best >= PERSON_FLOOR:
            status = "ambiguous"
            flags.append(f"{len(within)} candidate(s) within score range; manual review")
    given = clean_id(author.get("given_orcid"), "orcid.org")
    conflict = None
    if given and selected and norm(given) != norm(selected):
        conflict = {"author_text": given, "cache": selected}
        flags.append("ORCID in text differs from cache")
    return {"status": status, "selected_orcid": selected, "given_orcid": given,
            "orcid_conflict": conflict, "candidates": candidates, "flags": flags}


def match_institution(query: str, institutions: list) -> dict:
    q = norm(query)
    scored = []
    for inst in institutions:
        s_name = ratio(q, norm(inst.get("name")))
        s_ror = ratio(q, norm(inst.get("ror_name")))
        boost = 0.0
        for field in (inst.get("name"), inst.get("ror_name")):
            nf = norm(field)
            if nf and (nf in q or q in nf):
                boost = max(boost, 0.08)
        s = round(min(max(s_name, s_ror) + boost, 1.0), 4)
        if s >= INST_FLOOR:
            scored.append((s, inst))
    scored.sort(key=lambda x: x[0], reverse=True)
    candidates = [
        {"name": i.get("name"), "ror_name": i.get("ror_name"),
         "ror": clean_id(i.get("ror"), "ror.org"),
         "decision": i.get("decision"), "score": s}
        for s, i in scored[:5]
    ]
    flags, status, selected = [], "not_found", None
    if candidates:
        best = candidates[0]["score"]
        within = [c for c in candidates if best - c["score"] <= 0.05]
        if best >= INST_MATCH and len(within) == 1:
            status, selected = "matched", candidates[0]
            if not selected["ror"]:
                flags.append("matched institution has no ROR (none)")
        else:
            status = "ambiguous"
            flags.append(f"{len(within)} candidate(s) within score range; manual review")
    return {"status": status,
            "selected_ror": (selected["ror"] if selected else None),
            "selected_ror_name": (selected["ror_name"] if selected else None),
            "candidates": candidates, "flags": flags}


# --------------------------------------------------------------------------
# API fallbacks
# --------------------------------------------------------------------------
def _get_json(url: str, timeout: float = 15.0):
    req = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": "datacite-author-xml"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def orcid_api_search(first, last, limit=5) -> dict:
    initials = is_initials(first)
    if initials and last:
        # ORCID stores full given names, so an initials-only query (e.g.
        # "JC") never matches. Search by family name and rank by initials.
        q = f'family-name:{last}'
        rows = 25
    elif first and last:
        q = f'given-names:{first} AND family-name:{last}'
        rows = limit
    else:
        q = f'family-name:{last}'
        rows = max(limit, 15)
    url = "https://pub.orcid.org/v3.0/expanded-search/?" + urllib.parse.urlencode(
        {"q": q, "rows": rows})
    try:
        data = _get_json(url)
    except Exception as e:  # noqa: BLE001
        return {"error": str(e), "candidates": []}
    want = re.sub(r"[.\s]", "", str(first or "")).upper()
    out = []
    for r in data.get("expanded-result") or []:
        oid = r.get("orcid-id")
        given = r.get("given-names") or ""
        family = r.get("family-names") or ""
        cand = {"orcid": (f"https://orcid.org/{oid}" if oid else None),
                "name": " ".join(x for x in [given, family] if x),
                "given_names": given, "family_names": family,
                "institutions": r.get("institution-name") or []}
        if initials:
            cand["initials_match"] = given_initials(given).startswith(want)
        out.append(cand)
    if initials:
        # Surface initials matches first, then trim to the limit.
        out.sort(key=lambda c: not c.get("initials_match"))
        out = out[:max(limit, 8)]
    return {"num_found": data.get("num-found"), "candidates": out}


def ror_api_search(query, limit=5) -> dict:
    url = "https://api.ror.org/organizations?" + urllib.parse.urlencode({"query": query})
    try:
        data = _get_json(url)
    except Exception as e:  # noqa: BLE001
        return {"error": str(e), "candidates": []}
    out = []
    for i in (data.get("items") or [])[:limit]:
        name = i.get("name")
        if not name:  # ROR v2: names is a list, prefer ror_display
            names = i.get("names") or []
            display = next((n.get("value") for n in names if "ror_display" in (n.get("types") or [])), None)
            name = display or (names[0].get("value") if names else None)
        country = (i.get("country") or {}).get("country_name")
        if not country:  # ROR v2: locations list
            locs = i.get("locations") or []
            if locs:
                country = (locs[0].get("geonames_details") or {}).get("country_name")
        out.append({"ror": i.get("id"), "name": name, "country": country})
    return {"num_found": data.get("number_of_results"), "candidates": out}


# --------------------------------------------------------------------------
# Resolve
# --------------------------------------------------------------------------
def resolve_institution(name, institutions, aliases, use_api):
    canonical = aliases.get(norm(name))
    query = canonical or name
    inst = match_institution(query, institutions)
    inst["query"] = name
    if canonical:
        inst["alias_to"] = canonical
    if use_api and inst["status"] in ("not_found", "ambiguous"):
        inst["api"] = ror_api_search(query)
        inst["flags"].append("not cached; check API, then cache-add to remember")
    return inst


def resolve(spec, people, institutions, aliases, use_api, meta) -> dict:
    results = []
    for author in spec.get("authors", []):
        nt = author.get("name_type", "Personal")
        if nt == "Organizational":
            person = {"status": "organizational", "candidates": [], "flags": []}
        else:
            person = match_person(author, people)
            if use_api and person["status"] in ("not_found", "ambiguous"):
                person["api"] = orcid_api_search(author.get("first", ""), author.get("last", ""))
                person["flags"].append("not cached; check API, then cache-add to remember")
            if is_initials(author.get("first")):
                matches = [c for c in (person.get("api") or {}).get("candidates", [])
                           if c.get("initials_match") and c.get("given_names")]
                person["expand_given"] = matches[0]["given_names"] if len(matches) == 1 else None
                person["flags"].append(
                    "initials-only name; expand given name from ORCID record"
                    if matches else "initials-only name; no ORCID given name to expand")
        insts = [resolve_institution(n, institutions, aliases, use_api)
                 for n in author.get("institutions", [])]
        results.append({"id": author.get("id"), "name_type": nt,
                        "query": {"first": author.get("first"), "last": author.get("last"),
                                  "org_name": author.get("org_name")},
                        "person": person, "institutions": insts})
    return {"sources": meta, "results": results}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-api", action="store_true", help="Disable ORCID/ROR API fallback.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("resolve"); p.add_argument("--in", dest="infile")
    pp = sub.add_parser("person"); pp.add_argument("--first", required=True); pp.add_argument("--last", required=True)
    pi = sub.add_parser("institution"); pi.add_argument("--name", required=True)

    cp = sub.add_parser("cache-add-person")
    cp.add_argument("--first", default=""); cp.add_argument("--last", default="")
    cp.add_argument("--orcid", default=""); cp.add_argument("--decision", default="confirmed")
    cp.add_argument("--name", default="")

    ci = sub.add_parser("cache-add-institution")
    ci.add_argument("--name", required=True); ci.add_argument("--ror-name", dest="ror_name", default="")
    ci.add_argument("--ror", default=""); ci.add_argument("--decision", default="confirmed")

    ca = sub.add_parser("cache-add-alias")
    ca.add_argument("--alias", required=True); ca.add_argument("--canonical", required=True)

    args = ap.parse_args(argv)
    use_api = not args.no_api

    if args.cmd == "cache-add-person":
        name = args.name or ", ".join(x for x in [args.last, args.first] if x)
        added = _append_csv(PEOPLE_CACHE, PEOPLE_FIELDS,
                            {"name": name, "first": args.first, "last": args.last,
                             "orcid": args.orcid, "decision": args.decision},
                            ["orcid"] if args.orcid else ["name"])
        print(json.dumps({"added": added, "cache": str(PEOPLE_CACHE)}, indent=2)); return
    if args.cmd == "cache-add-institution":
        added = _append_csv(INSTITUTIONS_CACHE, INSTITUTION_FIELDS,
                            {"name": args.name, "ror_name": args.ror_name or args.name,
                             "ror": args.ror, "decision": args.decision},
                            ["ror"] if args.ror else ["name"])
        print(json.dumps({"added": added, "cache": str(INSTITUTIONS_CACHE)}, indent=2)); return
    if args.cmd == "cache-add-alias":
        added = _append_csv(ALIASES_CACHE, ALIAS_FIELDS,
                            {"alias": args.alias, "canonical_name": args.canonical}, ["alias"])
        print(json.dumps({"added": added, "cache": str(ALIASES_CACHE)}, indent=2)); return

    people, institutions, aliases, meta = load_sources()
    if args.cmd == "resolve":
        raw = open(args.infile, encoding="utf-8").read() if args.infile else sys.stdin.read()
        out = resolve(json.loads(raw), people, institutions, aliases, use_api, meta)
    elif args.cmd == "person":
        out = match_person({"first": args.first, "last": args.last}, people)
        if use_api and out["status"] in ("not_found", "ambiguous"):
            out["api"] = orcid_api_search(args.first, args.last)
    else:
        out = resolve_institution(args.name, institutions, aliases, use_api)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    json.dump(out, sys.stdout, indent=2, ensure_ascii=False); sys.stdout.write("\n")


if __name__ == "__main__":
    main()
