#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["openpyxl>=3.1,<4"]
# ///
"""Clean-room, bounded, atomic CLI toolkit for Microsoft Excel (.xlsx) workbooks."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

MAX_BYTES = 256 * 1024 * 1024
EXCEL_ERRORS = {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}


class XlsxError(RuntimeError):
    pass


def check_input(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.is_file():
        raise XlsxError(f"not a regular file: {path}")
    if path.suffix.lower() not in {".xlsx", ".xlsm"}:
        raise XlsxError(f"expected a .xlsx/.xlsm file: {path}")
    if path.stat().st_size > MAX_BYTES:
        raise XlsxError(f"file exceeds {MAX_BYTES // (1024 * 1024)} MiB limit: {path}")
    return path.resolve()


def check_output(raw: str, inputs: list[Path], force: bool) -> Path:
    candidate = Path(raw).expanduser()
    if candidate.is_symlink():
        raise XlsxError(f"refusing to write through symlink: {candidate}")
    path = candidate.resolve(strict=False)
    if path.suffix.lower() != ".xlsx":
        raise XlsxError(f"output must end with .xlsx: {path}")
    if path in inputs and not force:
        raise XlsxError("output matches input; write to a copy or pass --force")
    if path.exists() and not force:
        raise XlsxError(f"output already exists (pass --force): {path}")
    if not path.parent.is_dir():
        raise XlsxError(f"parent directory does not exist: {path.parent}")
    return path


def save_atomic(wb: Any, destination: Path) -> None:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".xlsx", dir=destination.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        wb.save(str(tmp_path))
        os.replace(tmp_path, destination)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


def _json_safe(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def cmd_inspect(args: argparse.Namespace) -> int:
    from openpyxl import load_workbook

    path = check_input(args.input)
    wb_f = load_workbook(str(path), data_only=False)
    wb_v = load_workbook(str(path), data_only=True)
    sheets = []
    for name in wb_f.sheetnames:
        ws_f = wb_f[name]
        ws_v = wb_v[name]
        formula_count = 0
        uncached_count = 0
        for row in ws_f.iter_rows(values_only=False):
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formula_count += 1
                    if ws_v[cell.coordinate].value is None:
                        uncached_count += 1
        header_preview = []
        if ws_v.max_row >= 1:
            header_preview = [
                _json_safe(ws_v.cell(1, c).value) for c in range(1, min(ws_v.max_column, 20) + 1)
            ]
        sheets.append(
            {
                "name": name,
                "dimension": ws_f.calculate_dimension(),
                "rows": ws_f.max_row,
                "cols": ws_f.max_column,
                "merged_ranges": len(ws_f.merged_cells.ranges),
                "formula_cells": formula_count,
                "uncached_formulas": uncached_count,
                "header_preview": header_preview,
            }
        )
    print(
        json.dumps(
            {
                "path": str(path),
                "bytes": path.stat().st_size,
                "sheet_count": len(sheets),
                "defined_names": sorted(wb_f.defined_names.keys())[:50],
                "sheets": sheets,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    from openpyxl import load_workbook

    path = check_input(args.input)
    wb = load_workbook(str(path), data_only=not args.formulas)
    sheet_name = args.sheet or wb.sheetnames[0]
    if sheet_name not in wb.sheetnames:
        raise XlsxError(f"sheet not found: {sheet_name!r} (available: {wb.sheetnames})")
    ws = wb[sheet_name]

    rows_out: list[list[Any]] = []
    if args.range:
        block = ws[args.range]
        if not isinstance(block, tuple):
            block = ((block,),)
        elif block and not isinstance(block[0], tuple):
            block = (block,)
        for row in block[: args.max_rows]:
            rows_out.append([_json_safe(cell.value) for cell in row])
    else:
        for idx, row in enumerate(ws.iter_rows(values_only=True)):
            if idx >= args.max_rows:
                break
            rows_out.append([_json_safe(v) for v in row[: args.max_cols]])

    if args.format == "json":
        print(json.dumps({"sheet": sheet_name, "rows": rows_out}, indent=2, ensure_ascii=False))
    else:
        if not rows_out:
            print("(empty)")
            return 0
        width = max(len(r) for r in rows_out)
        for idx, row in enumerate(rows_out):
            padded = [("" if v is None else str(v)).replace("|", "\\|") for v in row] + [""] * (width - len(row))
            print("| " + " | ".join(padded) + " |")
            if idx == 0:
                print("| " + " | ".join(["---"] * width) + " |")
    return 0


def cmd_audit(args: argparse.Namespace) -> int:
    from openpyxl import load_workbook

    path = check_input(args.input)
    wb_f = load_workbook(str(path), data_only=False)
    wb_v = load_workbook(str(path), data_only=True)
    errors: list[dict[str, Any]] = []
    uncached: list[dict[str, Any]] = []
    formula_total = 0

    for name in wb_f.sheetnames:
        ws_f = wb_f[name]
        ws_v = wb_v[name]
        for row in ws_f.iter_rows(values_only=False):
            for cell in row:
                cached = ws_v[cell.coordinate].value
                if isinstance(cached, str) and cached in EXCEL_ERRORS:
                    errors.append(
                        {"sheet": name, "cell": cell.coordinate, "error": cached, "formula": _json_safe(cell.value)}
                    )
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    formula_total += 1
                    if cached is None:
                        uncached.append({"sheet": name, "cell": cell.coordinate, "formula": cell.value})

    report = {
        "path": str(path),
        "status": "errors_found" if errors else ("needs_recalc" if uncached else "clean"),
        "formula_count": formula_total,
        "error_count": len(errors),
        "uncached_formula_count": len(uncached),
        "errors": errors[:100],
        "uncached_sample": uncached[:50],
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if (errors and args.strict) else 0


def cmd_create(args: argparse.Namespace) -> int:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    spec_path = Path(args.spec).expanduser()
    if not spec_path.is_file():
        raise XlsxError(f"spec file not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not spec.get("sheets"):
        raise XlsxError("spec JSON must contain a non-empty 'sheets' array")

    destination = check_output(args.output, [], args.force)
    wb = Workbook()
    wb.remove(wb.active)

    header_font = Font(bold=True)
    header_fill = PatternFill(fill_type="solid", start_color="EDF2F7", end_color="EDF2F7")

    for sheet_spec in spec["sheets"]:
        ws = wb.create_sheet(title=str(sheet_spec.get("name", "Sheet")))
        headers = sheet_spec.get("headers") or []
        if headers:
            ws.append(headers)
            for c_idx in range(1, len(headers) + 1):
                cell = ws.cell(1, c_idx)
                cell.font = header_font
                cell.fill = header_fill

        for row in sheet_spec.get("rows", []):
            ws.append(row)

        if sheet_spec.get("freeze_panes"):
            ws.freeze_panes = str(sheet_spec["freeze_panes"])

        num_formats = sheet_spec.get("number_formats", {})
        if isinstance(num_formats, dict):
            start_row = 2 if headers else 1
            for col_key, fmt in num_formats.items():
                for r_idx in range(start_row, ws.max_row + 1):
                    ws[f"{col_key}{r_idx}"].number_format = str(fmt)

        explicit_widths = sheet_spec.get("column_widths", {})
        for col_idx in range(1, ws.max_column + 1):
            col_letter = get_column_letter(col_idx)
            if col_letter in explicit_widths:
                ws.column_dimensions[col_letter].width = float(explicit_widths[col_letter])
            else:
                max_len = 8
                for r_idx in range(1, min(ws.max_row, 200) + 1):
                    val = ws.cell(r_idx, col_idx).value
                    if val is not None:
                        max_len = max(max_len, min(len(str(val)), 48))
                ws.column_dimensions[col_letter].width = max_len + 3

    save_atomic(wb, destination)
    print(json.dumps({"created": str(destination), "sheets": wb.sheetnames}))
    return 0


def cmd_recalc(args: argparse.Namespace) -> int:
    src = check_input(args.input)
    dst = check_output(args.output, [src], args.force)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise XlsxError("LibreOffice (soffice) is not installed; cannot recalculate formulas")

    with tempfile.TemporaryDirectory(prefix="xlsx-recalc-") as tmpdir:
        tmp = Path(tmpdir)
        profile_dir = tmp / "lo-profile"
        result = subprocess.run(
            [
                soffice,
                f"-env:UserInstallation=file://{profile_dir}",
                "--headless",
                "--convert-to",
                "xlsx",
                "--outdir",
                str(tmp),
                str(src),
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            raise XlsxError(f"soffice failed: {(result.stderr or result.stdout).strip()}")
        converted = tmp / f"{src.stem}.xlsx"
        if not converted.is_file():
            raise XlsxError("soffice succeeded but expected output .xlsx was not created")
        fd, stage_name = tempfile.mkstemp(prefix=f".{dst.name}.", suffix=".xlsx", dir=dst.parent)
        os.close(fd)
        stage_path = Path(stage_name)
        try:
            shutil.copyfile(converted, stage_path)
            os.replace(stage_path, dst)
        except Exception:
            stage_path.unlink(missing_ok=True)
            raise

    print(json.dumps({"recalculated": str(dst)}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Clean-room Excel (.xlsx) toolkit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect sheets, dimensions, and formulas")
    p_ins.add_argument("input")
    p_ins.set_defaults(func=cmd_inspect)

    p_read = sub.add_parser("read", help="Read a bounded range from a sheet")
    p_read.add_argument("input")
    p_read.add_argument("--sheet")
    p_read.add_argument("--range")
    p_read.add_argument("--formulas", action="store_true")
    p_read.add_argument("--max-rows", type=int, default=100)
    p_read.add_argument("--max-cols", type=int, default=30)
    p_read.add_argument("--format", choices=["markdown", "json"], default="markdown")
    p_read.set_defaults(func=cmd_read)

    p_aud = sub.add_parser("audit", help="Scan for Excel formula errors and uncached formulas")
    p_aud.add_argument("input")
    p_aud.add_argument("--strict", action="store_true")
    p_aud.set_defaults(func=cmd_audit)

    p_crt = sub.add_parser("create", help="Create a .xlsx workbook from JSON spec")
    p_crt.add_argument("spec")
    p_crt.add_argument("output")
    p_crt.add_argument("--force", action="store_true")
    p_crt.set_defaults(func=cmd_create)

    p_rec = sub.add_parser("recalc", help="Recalculate formula caches via LibreOffice")
    p_rec.add_argument("input")
    p_rec.add_argument("output")
    p_rec.add_argument("--force", action="store_true")
    p_rec.set_defaults(func=cmd_recalc)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except XlsxError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
