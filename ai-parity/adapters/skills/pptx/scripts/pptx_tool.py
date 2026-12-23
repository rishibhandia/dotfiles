#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx>=1.0,<2"]
# ///
"""Clean-room, bounded, atomic CLI toolkit for Microsoft PowerPoint (.pptx) decks."""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

MAX_BYTES = 256 * 1024 * 1024
EMU_PER_INCH = 914400.0


class PptxError(RuntimeError):
    pass


def check_input(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_file():
        raise PptxError(f"not a regular file: {path}")
    if path.suffix.lower() != ".pptx":
        raise PptxError(f"expected a .pptx file: {path}")
    if path.stat().st_size > MAX_BYTES:
        raise PptxError(f"file exceeds {MAX_BYTES // (1024 * 1024)} MiB limit: {path}")
    return path.resolve()


def check_output(raw: str, inputs: list[Path], force: bool) -> Path:
    candidate = Path(raw).expanduser()
    if candidate.is_symlink():
        raise PptxError(f"refusing to write through symlink: {candidate}")
    path = candidate.resolve(strict=False)
    if path.suffix.lower() != ".pptx":
        raise PptxError(f"output must end with .pptx: {path}")
    if path in inputs and not force:
        raise PptxError("output matches input; write to a copy or pass --force")
    if path.exists() and not force:
        raise PptxError(f"output already exists (pass --force): {path}")
    if not path.parent.is_dir():
        raise PptxError(f"parent directory does not exist: {path.parent}")
    return path


def save_atomic(prs: Any, destination: Path) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".pptx", dir=destination.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        prs.save(str(tmp_path))
        os.replace(tmp_path, destination)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _in(emu: int | None) -> float:
    return round((emu or 0) / EMU_PER_INCH, 3)


def _rgb(hex_color: str):
    from pptx.dml.color import RGBColor

    cleaned = hex_color.strip().lstrip("#")
    if len(cleaned) != 6:
        raise PptxError(f"invalid RGB hex color: {hex_color!r}")
    return RGBColor(int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _font_sizes_pt(shape: Any) -> list[float]:
    if not getattr(shape, "has_text_frame", False):
        return []
    sizes: list[float] = []
    for p in shape.text_frame.paragraphs:
        if p.font.size is not None:
            sizes.append(round(p.font.size.pt, 1))
        for r in p.runs:
            if r.font.size is not None:
                sizes.append(round(r.font.size.pt, 1))
    return sorted(set(sizes))


def cmd_inspect(args: argparse.Namespace) -> int:
    from pptx import Presentation

    path = check_input(args.input)
    prs = Presentation(str(path))
    slides_out = []
    for idx, slide in enumerate(prs.slides, start=1):
        shapes_out = []
        for shape in slide.shapes:
            entry: dict[str, Any] = {
                "name": shape.name,
                "type": str(shape.shape_type),
                "left_in": _in(shape.left),
                "top_in": _in(shape.top),
                "width_in": _in(shape.width),
                "height_in": _in(shape.height),
            }
            if shape.has_text_frame:
                entry["text"] = shape.text_frame.text.strip()[:300]
                entry["font_sizes_pt"] = _font_sizes_pt(shape)
            if shape.has_table:
                entry["table"] = {"rows": len(shape.table.rows), "cols": len(shape.table.columns)}
            shapes_out.append(entry)
        notes = ""
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        slides_out.append(
            {
                "slide": idx,
                "layout": slide.slide_layout.name if slide.slide_layout else "",
                "shape_count": len(shapes_out),
                "notes": notes,
                "shapes": shapes_out,
            }
        )
    print(
        json.dumps(
            {
                "path": str(path),
                "width_in": _in(prs.slide_width),
                "height_in": _in(prs.slide_height),
                "slide_count": len(slides_out),
                "slides": slides_out,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def cmd_extract(args: argparse.Namespace) -> int:
    from pptx import Presentation

    path = check_input(args.input)
    prs = Presentation(str(path))
    blocks: list[str] = []
    for idx, slide in enumerate(prs.slides, start=1):
        lines = [f"## Slide {idx}"]
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                lines.append(shape.text_frame.text.strip())
            if shape.has_table:
                for row in shape.table.rows:
                    lines.append("| " + " | ".join(c.text.replace("\n", " ").strip() for c in row.cells) + " |")
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"Notes: {notes}")
        blocks.append("\n".join(lines))
    print("\n\n".join(blocks))
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    from pptx import Presentation

    path = check_input(args.input)
    prs = Presentation(str(path))
    w_in = _in(prs.slide_width)
    h_in = _in(prs.slide_height)
    findings: list[dict[str, Any]] = []

    for idx, slide in enumerate(prs.slides, start=1):
        boxes: list[tuple[str, float, float, float, float]] = []
        for shape in slide.shapes:
            l, t, w, h = _in(shape.left), _in(shape.top), _in(shape.width), _in(shape.height)
            r, b = round(l + w, 3), round(t + h, 3)
            if l < -0.05 or t < -0.05 or r > w_in + 0.05 or b > h_in + 0.05:
                findings.append({"slide": idx, "kind": "out_of_bounds", "shape": shape.name, "bounds": [l, t, r, b]})
            if shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if not text and shape.is_placeholder:
                    findings.append({"slide": idx, "kind": "empty_placeholder", "shape": shape.name})
                small = [pt for pt in _font_sizes_pt(shape) if pt < 10.0]
                if small:
                    findings.append({"slide": idx, "kind": "small_text", "shape": shape.name, "sizes_pt": small})
                if text:
                    boxes.append((shape.name, l, t, r, b))
            elif shape.has_table or str(shape.shape_type).endswith("PICTURE (13)"):
                boxes.append((shape.name, l, t, r, b))

        for i in range(len(boxes)):
            n1, l1, t1, r1, b1 = boxes[i]
            for j in range(i + 1, len(boxes)):
                n2, l2, t2, r2, b2 = boxes[j]
                ix = max(0.0, min(r1, r2) - max(l1, l2))
                iy = max(0.0, min(b1, b2) - max(t1, t2))
                if ix > 0.1 and iy > 0.1:
                    findings.append(
                        {"slide": idx, "kind": "overlap", "shapes": [n1, n2], "overlap_in": [round(ix, 2), round(iy, 2)]}
                    )

    print(json.dumps({"path": str(path), "finding_count": len(findings), "findings": findings}, indent=2))
    return 1 if (findings and args.strict) else 0


def _set_bg(slide: Any, hex_color: str) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = _rgb(hex_color)


def _add_textbox(slide: Any, left: float, top: float, width: float, height: float, text: str, pt: float, color: str, bold: bool = False):
    from pptx.util import Inches, Pt

    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    run = p.add_run()
    run.text = text
    run.font.size = Pt(pt)
    run.font.bold = bold
    run.font.color.rgb = _rgb(color)
    return box


def _add_bullets(slide: Any, left: float, top: float, width: float, height: float, items: list[str], pt: float, color: str):
    from pptx.util import Inches, Pt

    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(8)
        run = p.add_run()
        run.text = f"• {item}"
        run.font.size = Pt(pt)
        run.font.color.rgb = _rgb(color)
    return box


def cmd_create(args: argparse.Namespace) -> int:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    spec_path = Path(args.spec).expanduser()
    if not spec_path.is_file():
        raise PptxError(f"spec file not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not spec.get("slides"):
        raise PptxError("spec JSON must contain a non-empty 'slides' array")

    destination = check_output(args.output, [], args.force)
    prs = Presentation()
    prs.slide_width = Inches(float(spec.get("width_in", 13.333)))
    prs.slide_height = Inches(float(spec.get("height_in", 7.5)))
    blank = prs.slide_layouts[6]

    theme = {
        "bg": "#FFFFFF",
        "primary": "#1B365D",
        "accent": "#C84B31",
        "text": "#222222",
        **(spec.get("theme") or {}),
    }

    for slide_spec in spec["slides"]:
        slide = prs.slides.add_slide(blank)
        _set_bg(slide, theme["bg"])
        layout = slide_spec.get("layout", "bullets")

        if layout == "title":
            _add_textbox(slide, 0.9, 2.2, 11.5, 1.6, str(slide_spec.get("title", "")), 42, theme["primary"], bold=True)
            if slide_spec.get("subtitle"):
                _add_textbox(slide, 0.9, 3.9, 11.5, 1.0, str(slide_spec["subtitle"]), 22, theme["text"])
        else:
            if slide_spec.get("title"):
                _add_textbox(slide, 0.7, 0.45, 11.9, 0.85, str(slide_spec["title"]), 28, theme["primary"], bold=True)
            if layout == "bullets":
                _add_bullets(slide, 0.7, 1.5, 11.9, 5.4, [str(x) for x in slide_spec.get("bullets", [])], 20, theme["text"])
            elif layout == "two_column":
                _add_bullets(slide, 0.7, 1.5, 5.7, 5.4, [str(x) for x in slide_spec.get("left", [])], 18, theme["text"])
                _add_bullets(slide, 6.9, 1.5, 5.7, 5.4, [str(x) for x in slide_spec.get("right", [])], 18, theme["text"])
            elif layout == "table":
                tbl_spec = slide_spec.get("table") or {}
                headers = [str(h) for h in tbl_spec.get("headers", [])]
                rows = tbl_spec.get("rows", [])
                cols = len(headers) or (len(rows[0]) if rows else 0)
                if cols:
                    total_rows = (1 if headers else 0) + len(rows)
                    table = slide.shapes.add_table(
                        total_rows, cols, Inches(0.7), Inches(1.5), Inches(11.9), Inches(min(5.2, 0.55 * total_rows))
                    ).table
                    offset = 0
                    if headers:
                        for c, val in enumerate(headers):
                            cell = table.cell(0, c)
                            cell.text = val
                            for p in cell.text_frame.paragraphs:
                                for r in p.runs:
                                    r.font.bold = True
                                    r.font.size = Pt(14)
                        offset = 1
                    for r_idx, row in enumerate(rows):
                        for c_idx in range(min(cols, len(row))):
                            cell = table.cell(r_idx + offset, c_idx)
                            cell.text = "" if row[c_idx] is None else str(row[c_idx])
                            for p in cell.text_frame.paragraphs:
                                for r in p.runs:
                                    r.font.size = Pt(14)
            elif layout == "image":
                img_spec = slide_spec.get("image") or {}
                img_path = Path(img_spec["path"]).expanduser()
                if not img_path.is_file():
                    raise PptxError(f"image not found: {img_path}")
                slide.shapes.add_picture(str(img_path), Inches(1.2), Inches(1.45), height=Inches(4.9))
                if img_spec.get("caption"):
                    _add_textbox(slide, 0.7, 6.55, 11.9, 0.55, str(img_spec["caption"]), 14, theme["text"])
            else:
                raise PptxError(f"unsupported slide layout: {layout!r}")

        if slide_spec.get("notes"):
            slide.notes_slide.notes_text_frame.text = str(slide_spec["notes"])

    save_atomic(prs, destination)
    print(json.dumps({"created": str(destination), "slides": len(prs.slides)}))
    return 0


def _replace_text_frame(tf: Any, replacements: dict[str, str]) -> int:
    total = 0
    for p in tf.paragraphs:
        full = p.text
        updated = full
        hits = 0
        for old, new in replacements.items():
            if old and old in updated:
                hits += updated.count(old)
                updated = updated.replace(old, new)
        if not hits:
            continue
        for run in p.runs:
            for old, new in replacements.items():
                if old and old in run.text:
                    run.text = run.text.replace(old, new)
        if p.text != updated:
            if p.runs:
                p.runs[0].text = updated
                for run in p.runs[1:]:
                    run.text = ""
            else:
                p.text = updated
        total += hits
    return total


def cmd_replace(args: argparse.Namespace) -> int:
    from pptx import Presentation

    src = check_input(args.input)
    rep_path = Path(args.replacements).expanduser()
    if not rep_path.is_file():
        raise PptxError(f"replacements JSON not found: {rep_path}")
    raw_map = json.loads(rep_path.read_text(encoding="utf-8"))
    if not isinstance(raw_map, dict):
        raise PptxError("replacements JSON must be an object mapping old -> new strings")
    replacements = {str(k): str(v) for k, v in raw_map.items()}
    dst = check_output(args.output, [src], args.force)

    prs = Presentation(str(src))
    total = 0
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                total += _replace_text_frame(shape.text_frame, replacements)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        total += _replace_text_frame(cell.text_frame, replacements)
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            total += _replace_text_frame(slide.notes_slide.notes_text_frame, replacements)

    save_atomic(prs, dst)
    print(json.dumps({"output": str(dst), "replacements_applied": total}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Clean-room PowerPoint (.pptx) toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect slides, geometry, and notes as JSON")
    p_ins.add_argument("input")
    p_ins.set_defaults(func=cmd_inspect)

    p_ext = sub.add_parser("extract", help="Extract slide text and speaker notes")
    p_ext.add_argument("input")
    p_ext.set_defaults(func=cmd_extract)

    p_aud = sub.add_parser("audit", help="Audit slide bounds, overlaps, and small text")
    p_aud.add_argument("input")
    p_aud.add_argument("--strict", action="store_true")
    p_aud.set_defaults(func=cmd_audit)

    p_crt = sub.add_parser("create", help="Create a .pptx deck from a JSON spec")
    p_crt.add_argument("spec")
    p_crt.add_argument("output")
    p_crt.add_argument("--force", action="store_true")
    p_crt.set_defaults(func=cmd_create)

    p_rep = sub.add_parser("replace", help="Apply string replacements into a new .pptx")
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
    except PptxError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
