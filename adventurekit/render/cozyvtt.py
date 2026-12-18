"""adventurekit.render.cozyvtt — the CozyVTT backend.

This replaces `pipeline/ingest_cozyvtt.py`, `pipeline/import_cozyvtt.py` and
`scripts/pdf-to-cozyvtt.sh`, which were a second copy of the whole pipeline with
a CozyVTT-shaped prompt and its own truncation bug. There is one extraction now;
what CozyVTT needs is a rendering, and that is all this file is.

The output is the artifact CozyVTT's MCP bridge imports: a campaign scaffold
plus a JSON document set, and a printed call plan naming the MCP tools in the
order they should run. The import itself stays with the bridge, because CozyVTT
is a live server and a renderer that also wrote to it could not be re-run.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .. import ir, systems
from ..enrich import Enrichment
from .base import RenderResult


def _html(text: str) -> str:
    import html as html_mod

    blocks = [b.strip() for b in text.split("\n\n") if b.strip()]
    return "".join(f"<p>{html_mod.escape(b)}</p>" for b in blocks)


class CozyVttBackend:
    """Renders an adventure as a CozyVTT campaign import."""

    name = "cozyvtt"

    def describe(self) -> str:
        return "campaign scaffold and JSON document set for the CozyVTT MCP bridge to import"

    def render(
        self,
        adventure: ir.Adventure,
        enrichment: Enrichment | None,
        out_dir: Path,
        *,
        options: dict[str, Any] | None = None,
    ) -> RenderResult:
        options = options or {}
        profile = systems.resolve(adventure.system)
        campaign = options.get("campaign") or adventure.slug_or_title
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

        warnings: list[str] = []
        gaps = list(adventure.gaps)

        documents = []
        for entry in adventure.journals:
            for page in entry.pages:
                documents.append(
                    {
                        "title": f"{entry.name} — {page.name}",
                        "content": _html(page.content),
                        "gmOnly": entry.ownership != "all",
                        "source": page.provenance.to_dict(),
                    }
                )
        for scene in adventure.scenes:
            documents.append(
                {
                    "title": scene.name,
                    "content": _html(scene.read_aloud or scene.summary),
                    "gmOnly": True,
                    "kind": "scene",
                    "source": scene.provenance.to_dict(),
                }
            )

        characters = []
        for npc in adventure.npcs:
            entry: dict[str, Any] = {"name": npc.name, "kind": "npc"}
            if npc.role:
                entry["role"] = npc.role
            if npc.description:
                entry["description"] = npc.description
            if npc.statblock:
                entry["statblock"] = {"system": npc.statblock.system,
                                      "text": npc.statblock.text,
                                      "fields": npc.statblock.fields}
            else:
                gaps.append(
                    ir.Gap(
                        what=f"stat block for “{npc.name}”",
                        where=str(npc.provenance),
                        reason="not printed",
                        severity="partial",
                    )
                )
            if enrichment:
                card = next((c for c in enrichment.cards if c.npc_id == npc.id), None)
                if card:
                    entry["voiceCard"] = card.to_dict()
            characters.append(entry)

        creatures = [
            {"name": item.name, "kind": "item", "type": item.type, "description": item.description}
            for item in adventure.items
        ]

        for scene in adventure.scenes:
            if scene.map is None:
                gaps.append(
                    ir.Gap(
                        what=f"map for “{scene.name}”",
                        where=str(scene.provenance),
                        reason="CozyVTT takes the same image assets as any other table; the PDF's "
                               "pictures are not extracted",
                        severity="manual",
                    )
                )

        package = {
            "cozyVttImport": 1,
            "campaign": campaign,
            "system": profile.id,
            "title": adventure.title,
            "summary": adventure.summary,
            "source": adventure.source.to_dict() if adventure.source else None,
            "documents": documents,
            "characters": characters,
            "creatures": creatures,
            "tables": [
                {"name": t.name, "formula": t.formula,
                 "entries": [e.to_dict() for e in t.entries]}
                for t in adventure.tables
            ],
            "scenes": [
                {"name": s.name, "kind": s.kind, "summary": s.summary,
                 "npcs": [adventure.find_npc(n).name for n in s.npcs if adventure.find_npc(n)]}
                for s in adventure.scenes
            ],
        }
        (out_dir / "campaign-import.json").write_text(
            json.dumps(package, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        plan = {
            "campaign": campaign,
            "steps": [
                {"tool": "create_campaign", "args": {"name": campaign, "system": profile.id}},
                *[
                    {"tool": "create_document",
                     "args": {"campaign": campaign, "title": d["title"], "content": d["content"],
                              "gm_only": d["gmOnly"]}}
                    for d in documents
                ],
                *[
                    {"tool": "create_character",
                     "args": {"campaign": campaign, "name": c["name"], "kind": c["kind"]}}
                    for c in characters
                ],
            ],
        }
        (out_dir / "import-plan.json").write_text(
            json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

        lines = [
            f"# {adventure.title} — CozyVTT import",
            "",
            f"Campaign: `{campaign}`, system `{profile.id}`.",
            f"Documents: {len(documents)}. Characters: {len(characters)}. Items: {len(creatures)}.",
            "",
            "## What a PDF cannot give you",
            "",
        ]
        for gap in gaps:
            lines.append(f"- **{gap.what}** ({gap.severity}) — {gap.reason}")
        if not gaps:
            lines.append("- nothing recorded as missing")
        lines += ["", "## How to import", "",
                  f"1. Run `scripts/install-cozyvtt.sh` if the stack is not up; check `curl :8080/health`.",
                  f"2. `scripts/new-campaign-cozyvtt.sh {campaign}` to scaffold the campaign.",
                  f"3. Hand `{out_dir / 'import-plan.json'}` to the CozyVTT bridge, which runs the MCP",
                  "   calls in order.",
                  f"4. `scripts/doctor-cozyvtt.sh <profile> {campaign}` is the gate.",
                  ""]
        (out_dir / "MANIFEST.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

        return RenderResult(
            backend=self.name,
            path=out_dir,
            files=["campaign-import.json", "import-plan.json", "MANIFEST.md"],
            gaps=gaps,
            warnings=warnings,
            next_step=f"run scripts/new-campaign-cozyvtt.sh {campaign}, then hand import-plan.json to the bridge",
        )
