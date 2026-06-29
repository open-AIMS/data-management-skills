#!/usr/bin/env python3
"""Render a DataCite <creators> block from a resolved JSON spec. Stdlib only.

One file per run, all authors in input order. Input (stdin or --in):
{
  "authors": [
    {
      "name_type": "Personal",
      "individual_name": "Becker, Madison",
      "given_name": "Madison",
      "family_name": "Becker",
      "orcid": "https://orcid.org/0000-0001-9403-054X",
      "affiliations": [
        {"name": "Australian Institute of Marine Science",
         "ror": "https://ror.org/03x57gn41"}
      ]
    },
    {
      "name_type": "Organizational",
      "org_name": "Australian Institute of Marine Science",
      "ror": "https://ror.org/03x57gn41"
    }
  ]
}
Omit any field that does not apply (no orcid, no ror, etc.).
"""
from __future__ import annotations

import argparse
import json
import sys
from xml.sax.saxutils import escape


def orcid_id(orcid):
    return (f'<nameIdentifier nameIdentifierScheme="ORCID" schemeURI="https://orcid.org">'
            f'{escape(orcid)}</nameIdentifier>')


def ror_id(ror):
    return (f'<nameIdentifier nameIdentifierScheme="ROR" schemeURI="https://ror.org">'
            f'{escape(ror)}</nameIdentifier>')


def affiliation(aff):
    name = escape(aff.get("name", ""))
    ror = aff.get("ror")
    if ror:
        return (f'<affiliation affiliationIdentifier="{escape(ror)}" '
                f'affiliationIdentifierScheme="ROR" schemeURI="https://ror.org">{name}</affiliation>')
    return f'<affiliation>{name}</affiliation>'


def creator(a):
    nt = a.get("name_type", "Personal")
    lines = ["  <creator>"]
    if nt == "Organizational":
        lines.append(f'    <creatorName nameType="Organizational">{escape(a.get("org_name", ""))}</creatorName>')
        if a.get("ror"):
            lines.append("    " + ror_id(a["ror"]))
    else:
        lines.append(f'    <creatorName nameType="Personal">{escape(a.get("individual_name", ""))}</creatorName>')
        if a.get("given_name"):
            lines.append(f'    <givenName>{escape(a["given_name"])}</givenName>')
        if a.get("family_name"):
            lines.append(f'    <familyName>{escape(a["family_name"])}</familyName>')
        if a.get("orcid"):
            lines.append("    " + orcid_id(a["orcid"]))
        for aff in a.get("affiliations", []):
            lines.append("    " + affiliation(aff))
    lines.append("  </creator>")
    return "\n".join(lines)


def render(spec):
    body = "\n".join(creator(a) for a in spec.get("authors", []))
    return f"<creators>\n{body}\n</creators>\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--in", dest="infile")
    args = ap.parse_args(argv)
    raw = open(args.infile, encoding="utf-8").read() if args.infile else sys.stdin.read()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    sys.stdout.write(render(json.loads(raw)))


if __name__ == "__main__":
    main()
