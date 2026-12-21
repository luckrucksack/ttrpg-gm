"""adventurekit.runner — the stages, in order, with their artifacts on disk.

Every stage writes its output under one build directory and records what it did
in `run.json`. That buys three things the old pipeline did not have:

* **Resumable.** A failure in enrichment costs the enrichment pass, not the
  extraction. `--from` starts at a named stage and reuses everything before it.
* **Idempotent.** Ids are derived from the printed names, so running the same
  source twice produces the same documents rather than a second copy of them.
* **Auditable.** `run.json` says which source hash each stage consumed, so a
  stale artifact is visible instead of silently reused.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import enrich as enrich_stage
from . import extract as extract_stage
from . import ir, llm, source as source_stage, systems
from .render import base as render_base

STAGES = ("source", "extract", "enrich", "render")


@dataclass
class StageRecord:
    status: str
    at: str
    artifact: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        out = {"status": self.status, "at": self.at}
        if self.artifact:
            out["artifact"] = self.artifact
        if self.detail:
            out["detail"] = self.detail
        return out


class Runner:
    """One build of one source."""

    def __init__(self, build_dir: Path, *, slug: str | None = None, progress=None):
        self.dir = Path(build_dir)
        self.progress = progress or (lambda _msg: None)
        self.slug = slug or self.dir.name
        self.state: dict[str, Any] = {"slug": self.slug, "stages": {}}
        #: Things that went wrong without stopping the run. They go into run.json
        #: and out to whoever asked, because a notice nobody reads is a swallow.
        self.notices: list[str] = []
        self._load()

    # --- state -----------------------------------------------------------

    @property
    def state_path(self) -> Path:
        return self.dir / "run.json"

    def _load(self) -> None:
        if self.state_path.exists():
            try:
                self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as err:
                # A run record that cannot be read is not the same as no run record:
                # the difference is whether anyone is told. Keep the evidence, say
                # so, and carry on, because every artifact on disk is still reused
                # by its own source hash and nothing is lost by continuing.
                corrupt = self.state_path.with_name(
                    f"{self.state_path.name}.corrupt-{time.strftime('%Y%m%dT%H%M%S')}"
                )
                self.state_path.rename(corrupt)
                self.notices.append(
                    f"{self.state_path.name} was unreadable ({err}); kept as {corrupt.name}"
                )
                self.state = {"slug": self.slug, "stages": {}}
        self.state.setdefault("slug", self.slug)
        self.state.setdefault("stages", {})

    def _save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(
            json.dumps(self.state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    def record(self, stage: str, status: str, artifact: Path | None = None, **detail) -> None:
        self.state["stages"][stage] = StageRecord(
            status=status,
            at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            artifact=str(artifact) if artifact else None,
            detail=detail,
        ).to_dict()
        self._save()

    def stage_state(self, stage: str) -> str:
        return (self.state["stages"].get(stage) or {}).get("status", "absent")

    # --- stage 1a --------------------------------------------------------

    def source(self, path: Path, *, force: bool = False) -> source_stage.Source:
        out = self.dir / "source"
        meta = out / "source.json"
        if meta.exists() and not force:
            existing = json.loads(meta.read_text(encoding="utf-8"))
            if existing.get("sha256") == source_stage.sha256_file(Path(path).expanduser()):
                self.progress(f"source: reusing {existing['pages']} page(s)")
                reused_ocr = source_stage.OcrRepair.from_dict(existing.get("ocr"))
                if reused_ocr is not None:
                    self.progress(f"  {reused_ocr.summary()}")
                self.record("source", "reused", out, pages=existing["pages"])
                return source_stage.Source(
                    path=Path(existing["path"]),
                    kind=existing["kind"],
                    sha256=existing["sha256"],
                    pages=tuple(source_stage.load_pages(out / "pages.json")),
                    markdown=(out / "source.md").read_text(encoding="utf-8"),
                    title=existing.get("title"),
                    ocr=source_stage.OcrRepair.from_dict(existing.get("ocr")),
                )
        self.progress(f"source: reading {path}")
        doc = source_stage.read(Path(path))
        if doc.ocr is not None:
            self.progress(f"  {doc.ocr.summary()}")
        source_stage.write(doc, out)
        self.record("source", "done", out, pages=len(doc.pages), chars=doc.char_count,
                    sha256=doc.sha256, kind=doc.kind)
        return doc

    # --- stage 1b --------------------------------------------------------

    def extract(
        self,
        doc: source_stage.Source,
        system: str,
        completer: llm.Completer | None = None,
        *,
        force: bool = False,
    ) -> ir.Adventure:
        out = self.dir / "extract"
        ir_path = out / "ir.json"
        if ir_path.exists() and not force:
            stored = json.loads((out / "chunks.json").read_text(encoding="utf-8"))
            holes = (self.state["stages"].get("extract") or {}).get("detail", {}).get("failed") or []
            # The title is an input like any other: it comes from the source, and a
            # cached IR carrying an older one would keep it forever. A run that read a
            # book as "Untitled adventure" would stay untitled however the book was
            # later named.
            title_changed = stored.get("title_hint") != doc.title
            if stored.get("source_sha256") == doc.sha256 and not title_changed and not holes:
                adventure = ir.load(ir_path)
                self.progress(f"extract: reusing {ir_path.name} ({len(stored['labels'])} chunks)")
                self.record("extract", "reused", ir_path, chunks=stored["count"],
                            counts=adventure.counts())
                return adventure
            if title_changed:
                self.progress(
                    f"extract: the source's title is now {doc.title!r}; merging again from "
                    "the chunks already extracted"
                )
            if holes:
                # An extraction with holes in it is not a finished extraction, and
                # reusing it would make the holes permanent.
                self.progress(
                    f"extract: {len(holes)} chunk(s) produced nothing last time; extracting again"
                )
        self.progress(f"extract: {doc.char_count} characters in chunks")
        report = extract_stage.run(
            doc.pages,
            out,
            system,
            completer or llm.openrouter,
            title_hint=doc.title,
            source_sha=doc.sha256,
            force=force,
            progress=self.progress,
        )
        adventure = report.adventure
        adventure.source = doc.info()
        adventure.slug = adventure.slug or ir.slugify(adventure.title)
        ir.save(adventure, ir_path)
        self.record(
            "extract",
            "partial" if report.failed else "done",
            ir_path,
            chunks=report.chunks,
            reused=report.reused,
            failed=report.failed,
            problems=report.problems,
            counts=adventure.counts(),
        )
        if report.failed:
            self.notices.append(
                f"extract: {len(report.failed)} of {report.chunks} chunk(s) produced nothing: "
                + ", ".join(report.failed)
            )
        return adventure

    # --- stage 2 ---------------------------------------------------------

    def enrich(
        self,
        adventure: ir.Adventure,
        completer: llm.Completer | None = None,
        *,
        cards_path: Path | None = None,
        force: bool = False,
    ) -> enrich_stage.Enrichment:
        out = self.dir / "enrich"
        artifact = out / "enrich.json"
        if artifact.exists() and not force:
            enrichment = enrich_stage.Enrichment.from_dict(
                json.loads(artifact.read_text(encoding="utf-8"))
            )
            if enrichment.failed_cards:
                # The same rule as the extraction: a stage that knows it is short
                # is not reusable as though it were whole.
                self.progress(
                    f"enrich: {len(enrichment.failed_cards)} card(s) failed last time; scoring again"
                )
            else:
                self.progress("enrich: reusing enrich.json")
                if cards_path is not None and enrichment.cards:
                    enrich_stage.merge_card_file(cards_path, enrichment.cards, adventure.title)
                self.record("enrich", "reused", artifact, cards=len(enrichment.cards),
                            problems=enrichment.problems)
                return enrichment
        self.progress(f"enrich: {len(adventure.npcs)} named NPC(s)")
        enrichment = enrich_stage.run(
            adventure, out, completer or llm.openrouter,
            cards_path=cards_path, progress=self.progress,
        )
        self.record(
            "enrich", "partial" if enrichment.failed_cards else "done", artifact,
            cards=len(enrichment.cards), problems=enrichment.problems,
            failed_cards=enrichment.failed_cards,
            cards_written=(json.loads((out / "cards-merge.json").read_text(encoding="utf-8"))["written"]
                           if (out / "cards-merge.json").exists() else []),
        )
        if enrichment.failed_cards:
            self.notices.append(
                f"enrich: {len(enrichment.failed_cards)} card(s) refused or never returned: "
                + ", ".join(enrichment.failed_cards)
            )
        return enrichment

    # --- stage 3 ---------------------------------------------------------

    def render(
        self,
        adventure: ir.Adventure,
        enrichment: enrich_stage.Enrichment | None,
        backend: str,
        *,
        options: dict[str, Any] | None = None,
    ) -> render_base.RenderResult:
        out = self.dir / "render" / backend
        renderer = render_base.get(backend)
        self.progress(f"render: {backend}")
        result = renderer.render(adventure, enrichment, out, options=options)
        self.record(
            "render", "partial" if not result.complete else "done", out, backend=backend,
            files=result.files, gaps=len(result.gaps), warnings=result.warnings,
            complete=result.complete,
        )
        if not result.complete:
            self.notices.append(
                f"render/{backend}: incomplete — " + "; ".join(result.warnings)
            )
        self.write_gap_manifest(adventure, enrichment, [result])
        return result

    def write_gap_manifest(
        self,
        adventure: ir.Adventure,
        enrichment: enrich_stage.Enrichment | None,
        results: list[render_base.RenderResult],
    ) -> Path:
        """One readable list of everything the source could not supply."""
        lines = [
            f"# {adventure.title} — what the source could not give us",
            "",
            f"Source: {adventure.source.path if adventure.source else 'unknown'}"
            + (f" ({adventure.source.pages} pages)" if adventure.source else ""),
            "",
            "Every entry below is a job for a person. Nothing here was filled in with a guess.",
            "",
        ]
        gaps = list(adventure.gaps)
        for result in results:
            gaps.extend(result.gaps)
        seen = set()
        for gap in gaps:
            key = (gap.what, gap.reason)
            if key in seen:
                continue
            seen.add(key)
            lines.append(f"- {gap.what} ({gap.severity}): {gap.reason}")
        if not gaps:
            lines.append("- nothing recorded as missing")
        problems: list[str] = []
        if enrichment:
            problems = list(enrichment.problems)
        if problems:
            lines += ["", "## Pipeline notes", ""]
            for problem in problems:
                lines.append(f"- {problem}")
        warnings: list[str] = []
        for result in results:
            warnings.extend(result.warnings)
        if warnings:
            lines += ["", "## Worth a look", ""]
            for warning in warnings:
                lines.append(f"- {warning}")
        path = self.dir / "GAPS.md"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        (self.dir / "gaps.json").write_text(
            json.dumps([g.to_dict() for g in gaps], indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return path

    # --- the whole thing -------------------------------------------------

    def convert(
        self,
        path: Path,
        *,
        system: str = "generic",
        backends: tuple[str, ...] = ("foundry",),
        cards_path: Path | None = None,
        options: dict[str, Any] | None = None,
        completer: llm.Completer | None = None,
        force: bool = False,
        only: str | None = None,
    ) -> dict[str, Any]:
        """Source to render, stage by stage, honouring `only` as a start point."""
        started = STAGES.index(only) if only in STAGES else 0
        doc = None
        adventure = None
        enrichment = None
        results = []

        if started <= 0:
            doc = self.source(path, force=force)
        if started <= 1:
            if doc is None:
                doc = self.source(path)
            adventure = self.extract(doc, system, completer, force=force)
        if started <= 2:
            if adventure is None:
                adventure = ir.load(self.dir / "extract" / "ir.json")
            enrichment = self.enrich(adventure, completer, cards_path=cards_path, force=force)
        if started <= 3:
            if adventure is None:
                adventure = ir.load(self.dir / "extract" / "ir.json")
            if enrichment is None and (self.dir / "enrich" / "enrich.json").exists():
                enrichment = enrich_stage.Enrichment.from_dict(
                    json.loads((self.dir / "enrich" / "enrich.json").read_text(encoding="utf-8"))
                )
            for backend in backends:
                results.append(self.render(adventure, enrichment, backend, options=options))

        incomplete = sorted(
            stage for stage in STAGES if self.stage_state(stage) == "partial"
        )
        self.state["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        self.state["notices"] = self.notices
        self._save()
        return {
            "adventure": adventure,
            "enrichment": enrichment,
            "results": results,
            "build": self.dir,
            #: False when a stage did less than the whole job. Every caller that
            #: can fail has to look at this: an adventure with a hole in it is not
            #: a finished conversion, and saying so is the entire point of the
            #: field.
            "ok": not incomplete,
            "incomplete": incomplete,
            "notices": self.notices,
        }

    def status(self) -> dict[str, Any]:
        rows = []
        for stage in STAGES:
            record = self.state["stages"].get(stage)
            rows.append({
                "stage": stage,
                "status": (record or {}).get("status", "absent"),
                "at": (record or {}).get("at"),
                "artifact": (record or {}).get("artifact"),
            })
        return {"slug": self.state.get("slug"), "dir": str(self.dir), "stages": rows,
                "finished": self.state.get("finished"),
                "notices": self.state.get("notices") or [],
                "ok": not any(row["status"] == "partial" for row in rows)}
