# Design: datacite-author-xml skill

## Goal

Speed up DOI minting by turning a set of author names + affiliations (free-form
text pasted in chat) into a DataCite `<creators>` XML fragment, with ORCIDs for
people and RORs for institutions looked up automatically and cached so
judgement calls are never repeated.

## Division of labour

- **Agent**: parse the messy author text (journal-style superscript numbers, or
  email-style prose) into a structured JSON spec; reconcile ambiguous matches;
  decide affiliation roll-ups; write filename; confirm cache additions.
- **Python CLI** (stdlib only, no deps, plain `python`/`python3`): cache lookup,
  ORCID/ROR API fallback, cache writes, deterministic DataCite XML rendering.

## Output (decision 1, A)

**One output file per run** containing **all** authors. A single `<creators>`
block with every author in input order as a `<creator>`. Namespace free, paste
into an existing DataCite record. No contributors.

```xml
<creators>
  <creator>
    <creatorName nameType="Personal">Becker, Madison</creatorName>
    <givenName>Madison</givenName>
    <familyName>Becker</familyName>
    <nameIdentifier nameIdentifierScheme="ORCID" schemeURI="https://orcid.org">https://orcid.org/0000-0001-9403-054X</nameIdentifier>
    <affiliation affiliationIdentifier="https://ror.org/03x57gn41" affiliationIdentifierScheme="ROR" schemeURI="https://ror.org">Australian Institute of Marine Science</affiliation>
  </creator>
</creators>
```

## Decisions

1. Output = `<creators>` wrapper only (A).
2. Names: **drop middle names/initials** (B). "Heidi M. Luter" -> given `Heidi`,
   family `Luter`.
3. Multiple affiliations: one `<affiliation>` element per institution, in order.
4. Organisational authors: `nameType="Organizational"`, single `<creatorName>`,
   no given/family; ROR in `<nameIdentifier>` if available.
5. Roll-up rules cached: alias -> canonical institution + ROR (e.g. AIMS@JCU ->
   James Cook University). Persisted, so re-runs reuse the judgement.
6. Cache confirmed PIDs **and** "none/skip" decisions, so no re-asking.
7. Filename `YYYY-MM-DD_FirstAuthorLast.xml` in `scratch/` of the workspace.
8. Plain Python 3.8+, stdlib only, no conda.
9. Skill name `datacite-author-xml`.

## Files

```
datacite-author-xml/
  SKILL.md
  cache/
    people.csv               name,first,last,orcid,decision   (decision: confirmed|none)
    institutions.csv         name,ror_name,ror,decision
    institution_aliases.csv  alias,canonical_name             (roll-ups)
  scripts/
    pid_lookup.py            resolve / cache-add / aliases (stdlib, APIs)
    generate_xml.py          spec.json -> <creators> XML
```

Scripts/cache live in the skill dir (paths self-resolved). Temp JSON + output
XML go in workspace `scratch/`.

## Cache schemas

- people.csv: `name,first,last,orcid,decision` (decision = `confirmed` | `none`)
- institutions.csv: `name,ror_name,ror,decision`
- institution_aliases.csv: `alias,canonical_name` (e.g. `AIMS@JCU,James Cook University`)

## Ambiguity resolution

The CLI never auto-picks among ties; it only auto-uses a single confident
match. Anything else is surfaced to the user, and the user's choice is cached
(real PID or `none`) so it is never re-asked. Resolution order per person:

1. ORCID in the author text -> trust it, no search.
2. Cache hit (`confirmed` or `none`) -> reuse, no API call.
3. ORCID API returns exactly one -> use it.
4. ORCID API returns several -> disambiguate by matching the paper affiliation
   against each candidate's institution-name.
5. Tie unresolved -> flag for the user; no guessing.

When ORCID has no institution (employment often blank): try other signals
(works, country); if still ambiguous, leave the ORCID blank and flag. The
`<creator>` still emits name + affiliation, only the `nameIdentifier` is
omitted. Institutions are matched independently from the paper text, so the ROR
fills even when the person's ORCID is unresolved.

## Workflow

1. Agent parses pasted text -> `scratch/dc_authors.json` (per author: first,
   last, org_name, given_orcid, name_type, multiple institutions).
2. `pid_lookup.py resolve` -> matches from cache, ROR/ORCID API fallback,
   ambiguous/none flags; resolves aliases to canonical institution.
3. Agent reconciles; ambiguous + missing-institution cases flagged for the user.
4. `pid_lookup.py cache-add-*` records confirmed PIDs and aliases.
5. Agent writes `scratch/dc_spec.json`; `generate_xml.py` emits `<creators>`.
6. Save XML to `scratch/YYYY-MM-DD_FirstAuthorLast.xml`; short report in chat.
