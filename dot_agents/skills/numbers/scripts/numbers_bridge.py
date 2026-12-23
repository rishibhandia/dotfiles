#!/usr/bin/env python3
"""Apple Numbers bridge — safe argv-based Python wrapper around Numbers.app AppleScript."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


class NumbersError(RuntimeError):
    pass


def ensure_macos() -> None:
    if platform.system() != "Darwin":
        raise NumbersError("Numbers automation is macOS only")
    if not Path("/Applications/Numbers.app").exists():
        raise NumbersError("Numbers.app not found in /Applications")


def run_osascript(script: str, argv: list[str] | None = None, timeout: int = 120) -> str:
    cmd = ["osascript", "-"] + (argv or [])
    try:
        result = subprocess.run(
            cmd,
            input=script,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise NumbersError("Numbers AppleScript timed out") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise NumbersError(detail or "Numbers AppleScript failed")
    return result.stdout.strip()


def check_input(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.exists():
        raise NumbersError(f"input does not exist: {path}")
    return path.resolve()


def check_output(raw: str, force: bool) -> Path:
    path = Path(raw).expanduser().resolve(strict=False)
    if path.exists() and not force:
        raise NumbersError(f"output already exists (pass --force): {path}")
    if not path.parent.is_dir():
        raise NumbersError(f"parent directory does not exist: {path.parent}")
    return path


def copy_for_edit(src: Path, dst: Path) -> None:
    if src == dst:
        return
    if dst.exists():
        if dst.is_dir():
            shutil.rmtree(dst)
        else:
            dst.unlink()
    if src.is_dir():
        shutil.copytree(src, dst)
    else:
        shutil.copy2(src, dst)


def cmd_list_templates(_args: argparse.Namespace) -> int:
    ensure_macos()
    script = """
on run argv
    tell application "Numbers"
        set namesList to name of every template
        set AppleScript's text item delimiters to linefeed
        return namesList as text
    end tell
end run
"""
    out = run_osascript(script)
    templates = [line for line in out.splitlines() if line.strip()]
    print(json.dumps({"count": len(templates), "templates": templates}, indent=2))
    return 0


def cmd_inspect(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    script = """
on run argv
    set inPath to item 1 of argv
    tell application "Numbers"
        set wasOpen to false
        set targetText to (POSIX file inPath) as text
        repeat with d in documents
            try
                if (file of d as text) is targetText then set wasOpen to true
            end try
        end repeat
        set theDoc to open POSIX file inPath
        set outLines to {}
        repeat with s in sheets of theDoc
            set sName to name of s
            repeat with t in tables of s
                set tName to name of t
                set rc to row count of t
                set cc to column count of t
                set hrc to header row count of t
                set hcc to header column count of t
                set frc to footer row count of t
                set hdrs to {}
                if rc >= 1 then
                    set maxC to cc
                    if maxC > 15 then set maxC to 15
                    repeat with c from 1 to maxC
                        set fv to ""
                        try
                            set rawVal to formatted value of cell c of row 1 of t
                            if rawVal is not missing value then set fv to rawVal as text
                        end try
                        set end of hdrs to fv
                    end repeat
                end if
                set AppleScript's text item delimiters to "||"
                set hdrStr to hdrs as text
                set end of outLines to (sName & tab & tName & tab & (rc as text) & tab & (cc as text) & tab & (hrc as text) & tab & (hcc as text) & tab & (frc as text) & tab & hdrStr)
            end repeat
        end repeat
        if not wasOpen then close theDoc saving no
        set AppleScript's text item delimiters to linefeed
        return outLines as text
    end tell
end run
"""
    raw = run_osascript(script, [str(src)])
    sheets_map: dict[str, list[dict[str, Any]]] = {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 8:
            continue
        s_name, t_name, rc, cc, hrc, hcc, frc, hdrs = parts[0], parts[1], parts[2], parts[3], parts[4], parts[5], parts[6], parts[7]
        sheets_map.setdefault(s_name, []).append(
            {
                "name": t_name,
                "rows": int(rc),
                "cols": int(cc),
                "header_rows": int(hrc),
                "header_cols": int(hcc),
                "footer_rows": int(frc),
                "header_preview": hdrs.split("||") if hdrs else [],
            }
        )
    sheets = [{"name": k, "tables": v} for k, v in sheets_map.items()]
    print(json.dumps({"path": str(src), "sheet_count": len(sheets), "sheets": sheets}, indent=2, ensure_ascii=False))
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    script = """
on run argv
    set inPath to item 1 of argv
    set sheetName to item 2 of argv
    set tableName to item 3 of argv
    set maxRows to (item 4 of argv) as integer
    set maxCols to (item 5 of argv) as integer
    set wantFormulas to (item 6 of argv) is "1"
    tell application "Numbers"
        set wasOpen to false
        set targetText to (POSIX file inPath) as text
        repeat with d in documents
            try
                if (file of d as text) is targetText then set wasOpen to true
            end try
        end repeat
        set theDoc to open POSIX file inPath
        if sheetName is "" then
            set targetSheet to first sheet of theDoc
        else
            set targetSheet to sheet sheetName of theDoc
        end if
        if tableName is "" then
            set targetTable to first table of targetSheet
        else
            set targetTable to table tableName of targetSheet
        end if
        set resolvedSheet to name of targetSheet
        set resolvedTable to name of targetTable
        set rc to row count of targetTable
        set cc to column count of targetTable
        if rc > maxRows then set rc to maxRows
        if cc > maxCols then set cc to maxCols
        set rowLines to {}
        repeat with r from 1 to rc
            set vals to {}
            repeat with c from 1 to cc
                set cellObj to cell c of row r of targetTable
                set cellStr to ""
                if wantFormulas then
                    try
                        set fVal to formula of cellObj
                        if fVal is not missing value then set cellStr to fVal as text
                    end try
                end if
                if cellStr is "" then
                    try
                        set fv to formatted value of cellObj
                        if fv is not missing value then set cellStr to fv as text
                    end try
                end if
                set end of vals to cellStr
            end repeat
            set AppleScript's text item delimiters to "<<<CELL>>>"
            set end of rowLines to (vals as text)
        end repeat
        if not wasOpen then close theDoc saving no
        set AppleScript's text item delimiters to "<<<ROW>>>"
        return resolvedSheet & "<<<META>>>" & resolvedTable & "<<<META>>>" & (rowLines as text)
    end tell
end run
"""
    raw = run_osascript(
        script,
        [
            str(src),
            args.sheet or "",
            args.table or "",
            str(args.max_rows),
            str(args.max_cols),
            "1" if args.formulas else "0",
        ],
    )
    resolved_sheet, resolved_table, body = raw.split("<<<META>>>", 2)
    rows = [r.split("<<<CELL>>>") for r in body.split("<<<ROW>>>") if r != ""]

    if args.format == "json":
        print(json.dumps({"sheet": resolved_sheet, "table": resolved_table, "rows": rows}, indent=2, ensure_ascii=False))
    else:
        if not rows:
            print("(empty)")
            return 0
        width = max(len(r) for r in rows)
        for idx, row in enumerate(rows):
            padded = [v.replace("\n", " ").replace("|", "\\|") for v in row] + [""] * (width - len(row))
            print("| " + " | ".join(padded) + " |")
            if idx == 0:
                print("| " + " | ".join(["---"] * width) + " |")
    return 0


def cmd_create(args: argparse.Namespace) -> int:
    ensure_macos()
    spec_path = Path(args.spec).expanduser()
    if not spec_path.is_file():
        raise NumbersError(f"spec file not found: {spec_path}")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    if not isinstance(spec, dict) or not spec.get("sheets"):
        raise NumbersError("spec JSON must contain a non-empty 'sheets' array")

    dst = check_output(args.output, args.force)
    template = str(spec.get("template", "Blank"))

    # Pass a compact TSV payload via argv for each sheet's table so Numbers populates cells cleanly.
    sheet_payloads: list[str] = []
    for s_spec in spec["sheets"]:
        s_name = str(s_spec.get("name", "Sheet 1"))
        t_name = str(s_spec.get("table", "Table 1"))
        headers = s_spec.get("headers") or []
        rows = s_spec.get("rows") or []
        all_rows = ([headers] if headers else []) + rows
        encoded_rows = []
        for row in all_rows:
            encoded_rows.append("<<<CELL>>>".join("" if v is None else str(v) for v in row))
        has_hdr = "1" if headers else "0"
        sheet_payloads.append(f"{s_name}<<<S>>>{t_name}<<<S>>>{has_hdr}<<<S>>>" + "<<<ROW>>>".join(encoded_rows))

    script = """
on run argv
    set outPath to item 1 of argv
    set tmplName to item 2 of argv
    set sheetCount to (count of argv) - 2
    tell application "Numbers"
        set theDoc to make new document with properties {document template:template tmplName}
        repeat with i from 1 to sheetCount
            set payload to item (i + 2) of argv
            set AppleScript's text item delimiters to "<<<S>>>"
            set parts to text items of payload
            set sName to item 1 of parts
            set tName to item 2 of parts
            set hasHdr to (item 3 of parts) is "1"
            set rowsBody to item 4 of parts
            if i is 1 then
                set targetSheet to first sheet of theDoc
                set name of targetSheet to sName
                set targetTable to first table of targetSheet
                set name of targetTable to tName
            else
                set targetSheet to make new sheet at end of sheets of theDoc with properties {name:sName}
                set targetTable to first table of targetSheet
                set name of targetTable to tName
            end if
            if rowsBody is not "" then
                set AppleScript's text item delimiters to "<<<ROW>>>"
                set rowList to text items of rowsBody
                set nRows to count of rowList
                set nCols to 1
                repeat with rStr in rowList
                    set AppleScript's text item delimiters to "<<<CELL>>>"
                    set cCount to count of (text items of rStr)
                    if cCount > nCols then set nCols to cCount
                end repeat
                set row count of targetTable to nRows
                set column count of targetTable to nCols
                if hasHdr then
                    set header row count of targetTable to 1
                else
                    set header row count of targetTable to 0
                end if
                set header column count of targetTable to 0
                repeat with rIdx from 1 to nRows
                    set AppleScript's text item delimiters to "<<<CELL>>>"
                    set cellList to text items of (item rIdx of rowList)
                    repeat with cIdx from 1 to (count of cellList)
                        set rawVal to item cIdx of cellList
                        if rawVal is not "" then
                            set value of cell cIdx of row rIdx of targetTable to rawVal
                        end if
                    end repeat
                end repeat
            end if
        end repeat
        save theDoc in POSIX file outPath
        close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(script, [str(dst), template, *sheet_payloads])
    print(json.dumps({"created": str(dst), "sheets": [s.get("name", "Sheet") for s in spec["sheets"]]}))
    return 0


def cmd_set_cells(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    dst = check_output(args.output, args.force)
    upd_path = Path(args.updates).expanduser()
    if not upd_path.is_file():
        raise NumbersError(f"updates JSON not found: {upd_path}")
    raw_map = json.loads(upd_path.read_text(encoding="utf-8"))
    if not isinstance(raw_map, dict):
        raise NumbersError("updates JSON must be an object mapping cell coordinates (e.g. 'B2') -> value/formula")

    copy_for_edit(src, dst)
    pairs = [f"{coord}<<<KV>>>{'' if val is None else str(val)}" for coord, val in raw_map.items()]
    script = """
on run argv
    set docPath to item 1 of argv
    set sheetName to item 2 of argv
    set tableName to item 3 of argv
    tell application "Numbers"
        set theDoc to open POSIX file docPath
        if sheetName is "" then
            set targetSheet to first sheet of theDoc
        else
            set targetSheet to sheet sheetName of theDoc
        end if
        if tableName is "" then
            set targetTable to first table of targetSheet
        else
            set targetTable to table tableName of targetSheet
        end if
        repeat with i from 4 to (count of argv)
            set AppleScript's text item delimiters to "<<<KV>>>"
            set kv to text items of (item i of argv)
            set coord to item 1 of kv
            set val to item 2 of kv
            set value of cell coord of targetTable to val
        end repeat
        save theDoc
        close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(script, [str(dst), args.sheet or "", args.table or "", *pairs])
    print(json.dumps({"output": str(dst), "updated_cells": len(pairs)}))
    return 0


def cmd_import_file(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    dst = check_output(args.output, args.force)
    script = """
on run argv
    set inPath to item 1 of argv
    set outPath to item 2 of argv
    tell application "Numbers"
        set theDoc to open POSIX file inPath
        save theDoc in POSIX file outPath
        close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(script, [str(src), str(dst)])
    print(json.dumps({"imported": str(src), "output": str(dst)}))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    dst = check_output(args.output, args.force)
    format_map = {
        "pdf": "PDF",
        "xlsx": "Microsoft Excel",
        "csv": "CSV",
        "numbers09": "Numbers 09",
    }
    quality_map = {"good": "Good", "better": "Better", "best": "Best"}
    export_fmt = format_map[args.format]
    props = f"with properties {{image quality:{quality_map[args.quality]}}}" if args.format == "pdf" else ""

    script = f"""
on run argv
    set inPath to item 1 of argv
    set outPath to item 2 of argv
    tell application "Numbers"
        set wasOpen to false
        set targetText to (POSIX file inPath) as text
        repeat with d in documents
            try
                if (file of d as text) is targetText then set wasOpen to true
            end try
        end repeat
        set theDoc to open POSIX file inPath
        export theDoc to POSIX file outPath as {export_fmt} {props}
        if not wasOpen then close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(script, [str(src), str(dst)])
    print(json.dumps({"exported": str(dst), "format": args.format}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Apple Numbers (.numbers) AppleScript bridge")
    sub = parser.add_subparsers(dest="command", required=True)

    p_tmpl = sub.add_parser("list-templates", help="List installed Numbers templates")
    p_tmpl.set_defaults(func=cmd_list_templates)

    p_ins = sub.add_parser("inspect", help="Inspect sheets and tables as JSON")
    p_ins.add_argument("input")
    p_ins.set_defaults(func=cmd_inspect)

    p_read = sub.add_parser("read", help="Read a bounded table slice")
    p_read.add_argument("input")
    p_read.add_argument("--sheet")
    p_read.add_argument("--table")
    p_read.add_argument("--formulas", action="store_true")
    p_read.add_argument("--max-rows", type=int, default=100)
    p_read.add_argument("--max-cols", type=int, default=30)
    p_read.add_argument("--format", choices=["markdown", "json"], default="markdown")
    p_read.set_defaults(func=cmd_read)

    p_crt = sub.add_parser("create", help="Create a new .numbers workbook from a JSON spec")
    p_crt.add_argument("spec")
    p_crt.add_argument("output")
    p_crt.add_argument("--force", action="store_true")
    p_crt.set_defaults(func=cmd_create)

    p_set = sub.add_parser("set-cells", help="Update cell values or formulas into a copy")
    p_set.add_argument("input")
    p_set.add_argument("updates")
    p_set.add_argument("output")
    p_set.add_argument("--sheet")
    p_set.add_argument("--table")
    p_set.add_argument("--force", action="store_true")
    p_set.set_defaults(func=cmd_set_cells)

    p_imp = sub.add_parser("import-file", help="Import a CSV or Excel file and save as .numbers")
    p_imp.add_argument("input")
    p_imp.add_argument("output")
    p_imp.add_argument("--force", action="store_true")
    p_imp.set_defaults(func=cmd_import_file)

    p_exp = sub.add_parser("export", help="Export a .numbers workbook to xlsx, csv, or pdf")
    p_exp.add_argument("input")
    p_exp.add_argument("output")
    p_exp.add_argument("--format", choices=["pdf", "xlsx", "csv", "numbers09"], default="xlsx")
    p_exp.add_argument("--quality", choices=["good", "better", "best"], default="best")
    p_exp.add_argument("--force", action="store_true")
    p_exp.set_defaults(func=cmd_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except NumbersError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
