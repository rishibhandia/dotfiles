#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["python-docx>=1.1,<2"]
# ///
"""Clean-room, bounded, atomic CLI toolkit for Microsoft Word (.docx) files."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

MAX_BYTES = 256 * 1024 * 1024


class DocxError(RuntimeError):
    pass


def check_input(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_file():
        raise DocxError(f"not a regular file: {path}")
    if path.suffix.lower() != ".docx":
        raise DocxError(f"expected a .docx file: {path}")
    if path.stat().st_size > MAX_BYTES:
        raise DocxError(f"file exceeds {MAX_BYTES // (1024 * 1024)} MiB limit: {path}")
    return path.resolve()


def check_output(raw: str, inputs: list[Path], force: bool) -> Path:
    candidate = Path(raw).expanduser()
    if candidate.is_symlink():
        raise DocxError(f"refusing to write through symlink: {candidate}")
    path = candidate.resolve(strict=False)
    if path.suffix.lower() != ".docx":
        raise DocxError(f"output must end with .docx: {path}")
    if path in inputs and not force:
        raise DocxError("output matches input; write to a copy or pass --force")
    if path.exists() and not force:
        raise DocxError(f"output already exists (pass --force): {path}")
    if not path.parent.is_dir():
        raise DocxError(f"parent directory does not exist: {path.parent}")
    return path


def save_atomic(doc: Any, destination: Path) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".docx", dir=destination.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        doc.save(str(tmp_path))
        os.replace(tmp_path, destination)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def detect_review_markup(path: Path) -> dict[str, Any]:
    has_comments = False
    has_tracked_changes = False
    with zipfile.ZipFile(path, "r") as zf:
        names = set(zf.namelist())
        has_comments = "word/comments.xml" in names
        if "word/document.xml" in names:
            raw_xml = zf.read("word/document.xml")
            has_tracked_changes = b"<w:ins" in raw_xml or b"<w:del" in raw_xml
    return {"has_comments": has_comments, "has_tracked_changes": has_tracked_changes}


def cmd_inspect(args: argparse.Namespace) -> int:
    from docx import Document

    path = check_input(args.input)
    doc = Document(str(path))
    styles = Counter(p.style.name for p in doc.paragraphs if p.style is not None)
    headings = [
        {"style": p.style.name, "text": p.text.strip()}
        for p in doc.paragraphs
        if p.style is not None and p.style.name.startswith("Heading") and p.text.strip()
    ]
    tables = [
        {
            "index": idx,
            "rows": len(tbl.rows),
            "cols": len(tbl.columns),
            "header_preview": [cell.text.strip()[:60] for cell in tbl.rows[0].cells] if tbl.rows else [],
        }
        for idx, tbl in enumerate(doc.tables)
    ]
    props = doc.core_properties
    summary = {
        "path": str(path),
        "bytes": path.stat().st_size,
        "sections": len(doc.sections),
        "paragraphs": len(doc.paragraphs),
        "non_empty_paragraphs": sum(1 for p in doc.paragraphs if p.text.strip()),
        "tables": len(doc.tables),
        "inline_shapes": len(doc.inline_shapes),
        "properties": {
            "title": props.title or "",
            "author": props.author or "",
            "subject": props.subject or "",
        },
        "review_markup": detect_review_markup(path),
        "styles": dict(styles.most_common(20)),
        "headings": headings[:100],
        "table_summaries": tables[:50],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    from docx import Document

    path = check_input(args.input)
    doc = Document(str(path))
    lines: list[str] = []
    emitted = 0
    for p in doc.paragraphs:
        text = p.text.strip()
        if not text:
            continue
        if emitted >= args.max_paragraphs:
            lines.append(f"\n[... truncated at {args.max_paragraphs} paragraphs ...]")
            break
        style = p.style.name if p.style is not None else ""
        if style == "Title":
            lines.append(f"# {text}")
        elif style.startswith("Heading "):
            suffix = style.removeprefix("Heading ").strip()
            level = int(suffix) if suffix.isdigit() else 2
            lines.append(f"{'#' * min(max(level, 1), 6)} {text}")
        else:
            lines.append(text)
        emitted += 1

    if doc.tables:
        lines.append("\n## Tables")
        for idx, tbl in enumerate(doc.tables, start=1):
            lines.append(f"\n### Table {idx} ({len(tbl.rows)}x{len(tbl.columns)})")
            for r_idx, row in enumerate(tbl.rows[: args.max_table_rows]):
                cells = [c.text.replace("\n", " ").strip().replace("|", "\\|") for c in row.cells]
                lines.append("| " + " | ".join(cells) + " |")
                if r_idx == 0:
                    lines.append("| " + " | ".join(["---"] * len(cells)) + " |")
    print("\n\n".join(lines))
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    from docx import Document
    from docx.shared import Inches

    spec_path = Path(args.spec).expanduser()
    if not spec_path.is_file():
        raise DocxError(f"spec file not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict):
        raise DocxError("spec JSON must be an object")

    destination = check_output(args.output, [], args.force)
    doc = Document()

    if spec.get("author"):
        doc.core_properties.author = str(spec["author"])
    if spec.get("title"):
        doc.core_properties.title = str(spec["title"])
        doc.add_heading(str(spec["title"]), level=0)
    if spec.get("subtitle"):
        p = doc.add_paragraph(str(spec["subtitle"]))
        if p.runs:
            p.runs[0].italic = True

    for block in spec.get("blocks", []):
        kind = block.get("type")
        if kind == "heading":
            level = int(block.get("level", 1))
            doc.add_heading(str(block.get("text", "")), level=max(0, min(level, 9)))
        elif kind == "paragraph":
            doc.add_paragraph(str(block.get("text", "")))
        elif kind == "bullets":
            for item in block.get("items", []):
                doc.add_paragraph(str(item), style="List Bullet")
        elif kind == "numbered":
            for item in block.get("items", []):
                doc.add_paragraph(str(item), style="List Number")
        elif kind == "table":
            headers = [str(h) for h in block.get("headers", [])]
            rows = block.get("rows", [])
            cols = len(headers) or (len(rows[0]) if rows else 0)
            if cols == 0:
                continue
            table = doc.add_table(rows=(1 if headers else 0) + len(rows), cols=cols)
            table.style = "Table Grid"
            row_offset = 0
            if headers:
                for c_idx, val in enumerate(headers):
                    cell = table.cell(0, c_idx)
                    cell.text = val
                    for run in cell.paragraphs[0].runs:
                        run.bold = True
                row_offset = 1
            for r_idx, row in enumerate(rows):
                for c_idx in range(min(cols, len(row))):
                    val = row[c_idx]
                    table.cell(r_idx + row_offset, c_idx).text = "" if val is None else str(val)
        elif kind == "page_break":
            doc.add_page_break()
        elif kind == "image":
            img_path = Path(block["path"]).expanduser()
            if not img_path.is_file():
                raise DocxError(f"image not found: {img_path}")
            width = float(block.get("width_inches", 5.5))
            doc.add_picture(str(img_path), width=Inches(width))
            if block.get("caption"):
                cap = doc.add_paragraph(str(block["caption"]))
                if cap.runs:
                    cap.runs[0].italic = True
        else:
            raise DocxError(f"unsupported block type: {kind!r}")

    save_atomic(doc, destination)
    print(json.dumps({"created": str(destination), "paragraphs": len(doc.paragraphs), "tables": len(doc.tables)}))
    return 0


def _replace_in_paragraph(paragraph: Any, replacements: dict[str, str]) -> int:
    text = paragraph.text
    if not text:
        return 0
    replaced = 0
    updated = text
    for old, new in replacements.items():
        if old and old in updated:
            count = updated.count(old)
            updated = updated.replace(old, new)
            replaced += count
    if replaced == 0:
        return 0
    # Try run-level replacement first to preserve inline formatting when exact run match exists.
    run_hits = 0
    for run in paragraph.runs:
        for old, new in replacements.items():
            if old and old in run.text:
                run_hits += run.text.count(old)
                run.text = run.text.replace(old, new)
    if paragraph.text != updated:
        # Match spanned multiple runs; update first run and clear remainder to keep paragraph style.
        if paragraph.runs:
            paragraph.runs[0].text = updated
            for run in paragraph.runs[1:]:
                run.text = ""
        else:
            paragraph.text = updated
    return replaced


def _replace_in_container(container: Any, replacements: dict[str, str]) -> int:
    total = 0
    for p in container.paragraphs:
        total += _replace_in_paragraph(p, replacements)
    for tbl in container.tables:
        for row in tbl.rows:
            for cell in row.cells:
                total += _replace_in_container(cell, replacements)
    return total


def cmd_replace(args: argparse.Namespace) -> int:
    from docx import Document

    src = check_input(args.input)
    rep_path = Path(args.replacements).expanduser()
    if not rep_path.is_file():
        raise DocxError(f"replacements JSON not found: {rep_path}")
    raw_map = json.loads(rep_path.read_text(encoding="utf-8"))
    if not isinstance(raw_map, dict):
        raise DocxError("replacements JSON must be an object mapping old -> new strings")
    replacements = {str(k): str(v) for k, v in raw_map.items()}
    dst = check_output(args.output, [src], args.force)

    doc = Document(str(src))
    total = _replace_in_container(doc, replacements)
    for section in doc.sections:
        total += _replace_in_container(section.header, replacements)
        total += _replace_in_container(section.footer, replacements)

    save_atomic(doc, dst)
    print(json.dumps({"output": str(dst), "replacements_applied": total}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Clean-room Word (.docx) toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect document structure as JSON")
    p_ins.add_argument("input")
    p_ins.set_defaults(func=cmd_inspect)

    p_ext = sub.add_parser("extract", help="Extract structured text and tables")
    p_ext.add_argument("input")
    p_ext.add_argument("--max-paragraphs", type=int, default=400)
    p_ext.add_argument("--max-table-rows", type=int, default=100)
    p_ext.set_defaults(func=cmd_extract)

    p_crt = sub.add_parser("create", help="Create a .docx from a JSON specification")
    p_crt.add_argument("spec")
    p_crt.add_argument("output")
    p_crt.add_argument("--force", action="store_true")
    p_crt.set_defaults(func=cmd_create)

    p_rep = sub.add_parser("replace", help="Apply string replacements into a new .docx")
    p_rep.add_argument("input")
    p_rep.add_argument("replacements")
    p_rep.add_argument("output")
    p_rep.add_argument("--force", action="store_true")
    p_rep.set_defaults(func=cmd_replace)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except DocxError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
