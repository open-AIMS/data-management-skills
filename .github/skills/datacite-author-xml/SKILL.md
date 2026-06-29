---
name: datacite-author-xml
description: >-
  Convert a pasted list of authors and affiliations (free-form journal-style or
  email-style text) into a DataCite <creators> XML fragment to speed up DOI
  minting. Looks up ORCIDs for people and RORs for institutions from a local CSV
  cache, falling back to the ORCID and ROR public APIs, and renders one file per
  run with all authors. Caches confirmed PIDs, "none" decisions, and institution
  roll-up aliases so judgement calls are never repeated. Use when the user wants
  to generate the DataCite creator block from a list of names and affiliations.
---

# DataCite author XML

Generate the DataCite `<creators>` block for a set of authors. People are
matched to ORCIDs and institutions to RORs from a local CSV cache, with the
ORCID/ROR APIs as fallback. All authors go in **one** file per run.

The Python scripts do deterministic work (cache lookup, API calls, cache
writes, XML rendering). The agent parses the messy author text, reconciles
ambiguous matches, decides affiliation roll-ups, and confirms cache additions.

## Files and paths

- **Scripts and `cache/`** live in the skill directory; scripts self-resolve
  their cache paths so the working directory does not matter.
- **Temp JSON and output XML** go in `scratch/` inside the workspace. Create it
  if missing.

## Environment

Plain **Python 3.8+**, stdlib only, no dependencies. Use `python` or `python3`.

```bash
python "<skill-dir>/scripts/pid_lookup.py" ...
python "<skill-dir>/scripts/generate_xml.py" ...
```

## Cache (cache/)

- `people.csv`: `name,first,last,orcid,decision` (`decision` = `confirmed` | `none`)
- `institutions.csv`: `name,ror_name,ror,decision`
- `institution_aliases.csv`: `alias,canonical_name` (roll-ups, e.g. `AIMS@JCU,James Cook University`)

## Workflow

### 1. Parse author text (agent)

Input comes in different shapes: journal-style with superscript numbers linking
affiliations, or email-style prose. Build one author per person:

- `first`, `last`: split the name, **drop middle names/initials and titles**
  (e.g. "Heidi M. Luter" -> first `Heidi`, last `Luter`). Initials-only names
  (e.g. "Gijsbers JC") keep `JC` as the given name; if an ORCID is later
  confirmed, expand the given name from the ORCID record (see step 3).
- `institutions`: list the top-level organisation(s) for that person, in the
  order their superscripts appear. Use the alias cache for roll-ups (AIMS@JCU
  rolls into James Cook University).
- `name_type`: `Personal`, or `Organizational` for org authors.
- `given_orcid`: an ORCID if present in the text.

Write to `scratch/dc_authors.json`:

```json
{"authors": [
  {"id": 1, "name_type": "Personal", "first": "Madison", "last": "Becker",
   "institutions": ["Australian Institute of Marine Science"]}
]}
```

### 2. Resolve (Python)

```bash
python "<skill-dir>/scripts/pid_lookup.py" resolve --in scratch/dc_authors.json
```

Per author: a `person` and a list of `institutions`, each with `status`
(`matched`, `ambiguous`, `not_found`, `organizational`), ranked `candidates`,
selected ORCID/ROR when confident, alias resolution, `orcid_conflict`, and
`flags`. API blocks are added on misses. `--no-api` skips network calls.

### 3. Resolve ambiguities (agent)

Never auto-pick a tie. Order: text ORCID -> cache hit -> single API result ->
disambiguate by affiliation -> flag for the user. If ORCID has no institution,
try other signals; if still ambiguous, leave the ORCID blank and flag. Emit the
`<creator>` with name + affiliation regardless. Institutions resolve
independently, so a ROR can fill even if the ORCID is unresolved.

**Initials-only names:** the resolver searches ORCID by surname, ranks
candidates whose given-name initials match, and suggests `expand_given`. When
the ORCID is confident, replace the initials with the ORCID record's given name
(first name only; drop middle names absent from the record). E.g. `JC` ->
`Johanna Camila`, `P` (CalAcademy match) -> `Pim`.

### 4. Remember decisions (Python)

```bash
python "<skill-dir>/scripts/pid_lookup.py" cache-add-person --first Madison --last Becker --orcid https://orcid.org/0000-0001-9403-054X
python "<skill-dir>/scripts/pid_lookup.py" cache-add-person --first Foo --last Bar --decision none
python "<skill-dir>/scripts/pid_lookup.py" cache-add-institution --name "AIMS" --ror https://ror.org/03x57gn41
python "<skill-dir>/scripts/pid_lookup.py" cache-add-alias --alias "AIMS@JCU" --canonical "James Cook University"
```

### 5. Generate XML (Python)

Write the resolved spec to `scratch/dc_spec.json`, then:

```bash
python "<skill-dir>/scripts/generate_xml.py" --in scratch/dc_spec.json
```

Spec per author: `name_type`, `individual_name` (`Family, Given`),
`given_name`, `family_name`, `orcid`, `affiliations` (list of `{name, ror}`).
Organisational authors use `org_name` + optional `ror`. Omit fields that do not
apply.

### 6. Save and report (agent)

Save the XML to `scratch/YYYY-MM-DD_FirstAuthorLast.xml` (date + first author's
surname). Brief report: people/institutions left blank, ambiguous items needing
your call, ORCID conflicts, new cache entries.

## Scope

Generates the DataCite `<creators>` block only, namespace free. One file per
run, all authors.
