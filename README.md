# Data Management Skills

A collection of **VS Code Copilot** skills for data management tasks at AIMS and
beyond. Each skill packages a focused workflow, its supporting scripts, and a
local cache so Copilot can perform repeatable, well-defined jobs (metadata,
identifiers, citations) without re-deciding the same judgement calls each time.

VS Code Copilot discovers any skill placed under `.github/skills/<skill-name>/`
in your workspace. Install the whole repository or just a single skill.

## Available skills

| Skill | Purpose | Dependencies |
|-------|---------|--------------|
| [datacite-author-xml](.github/skills/datacite-author-xml/) | Convert a pasted list of authors and affiliations (journal- or email-style) into a DataCite `<creators>` XML fragment for DOI minting. Looks up ORCIDs and RORs from a local CSV cache, falling back to the ORCID and ROR public APIs, and caches confirmed PIDs and decisions. | Python 3.8+ (stdlib only) |

## Installation

Run the installer from the **root of your VS Code workspace**, passing the name
of the skill from the table above. It downloads just that skill into
`.github/skills/`. Then reload the VS Code window so Copilot picks it up.

macOS/Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/open-AIMS/data-management-skills/main/install.sh | bash -s datacite-author-xml
```

Windows (PowerShell):

```powershell
iwr -useb https://raw.githubusercontent.com/open-AIMS/data-management-skills/main/install.ps1 -OutFile install.ps1; ./install.ps1 datacite-author-xml
```

Or, if you have already cloned this repo, run [install.sh](install.sh) /
[install.ps1](install.ps1) with the skill name:

```bash
./install.sh datacite-author-xml
```

### Install all skills

```bash
git clone --depth 1 https://github.com/open-AIMS/data-management-skills.git
cp -r data-management-skills/.github/skills .github/skills
```

After copying, reload the VS Code window.

## For AI agents: installing a single skill

If you are an AI coding agent asked to install a skill from this repo, follow
these steps. Do not clone the whole repository.

1. **Identify the skill name** from the user's request or the table above (e.g.
   `datacite-author-xml`). The available skill names are the folder names under
   `.github/skills/`.
2. **Verify the skill exists** before installing:
   ```bash
   git ls-remote https://github.com/open-AIMS/data-management-skills.git HEAD
   ```
   then list skills with a sparse fetch, or just attempt step 3 and stop if the
   folder is absent.
3. **Install only that skill** into the user's workspace (run from the workspace
   root). Replace `<skill-name>`:
   ```bash
   git clone --depth 1 --filter=blob:none --sparse \
     https://github.com/open-AIMS/data-management-skills.git /tmp/dms
   git -C /tmp/dms sparse-checkout set ".github/skills/<skill-name>"
   mkdir -p .github/skills
   cp -r "/tmp/dms/.github/skills/<skill-name>" ".github/skills/<skill-name>"
   rm -rf /tmp/dms
   ```
   On Windows use `./install.ps1 <skill-name>`; elsewhere use
   `./install.sh <skill-name>` if already cloned.
4. **Confirm** `.github/skills/<skill-name>/SKILL.md` exists. Do not copy the
   skill's `cache/` contents — it is gitignored and rebuilds locally.
5. **Tell the user to reload the VS Code window** so Copilot discovers the skill.
6. **Do not modify** other files or install extra skills unless asked.

## Dependencies

- **Python 3.8+** — the skill scripts are standard-library only, so no `pip`
  install is required. Some skills also call the public ORCID and ROR APIs and
  need internet access.

Per-skill requirements are listed in the table above and in each skill's
`SKILL.md`.

## Repository layout

```
.github/skills/<skill-name>/
  SKILL.md      Skill description and workflow
  scripts/      Supporting Python scripts
  cache/        Local CSV cache (gitignored, built up as you use the skill)
```

## Contributing a skill

1. Create `.github/skills/<skill-name>/` with a `SKILL.md` (name + description
   frontmatter) and any scripts.
2. Add a row to the skills table above.
3. Keep scripts stdlib-only where possible and document any extra dependencies.

## License

[MIT](LICENSE) © 2026 Australian Institute of Marine Science (AIMS)
