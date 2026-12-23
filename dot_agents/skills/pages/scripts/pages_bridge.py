#!/usr/bin/env python3
"""Apple Pages bridge — safe argv-based Python wrapper around Pages.app AppleScript."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


class PagesError(RuntimeError):
    pass


def ensure_macos() -> None:
    if platform.system() != "Darwin":
        raise PagesError("Pages automation is macOS only")
    if not Path("/Applications/Pages.app").exists():
        raise PagesError("Pages.app not found in /Applications")


def run_osascript(script: str, argv: list[str] | None = None, timeout: int = 90) -> str:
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
        raise PagesError("Pages AppleScript timed out") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip()
        raise PagesError(detail or "Pages AppleScript failed")
    return result.stdout.strip()


def check_input(raw: str) -> Path:
    path = Path(raw).expanduser()
    if not path.exists():
        raise PagesError(f"input does not exist: {path}")
    return path.resolve()


def check_output(raw: str, force: bool) -> Path:
    path = Path(raw).expanduser().resolve(strict=False)
    if path.exists() and not force:
        raise PagesError(f"output already exists (pass --force): {path}")
    if not path.parent.is_dir():
        raise PagesError(f"parent directory does not exist: {path.parent}")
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
    tell application "Pages"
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
    tell application "Pages"
        set wasOpen to false
        set targetText to (POSIX file inPath) as text
        repeat with d in documents
            try
                if (file of d as text) is targetText then set wasOpen to true
            end try
        end repeat
        set theDoc to open POSIX file inPath
        set tmplName to ""
        try
            set tmplName to name of document template of theDoc
        end try
        set hasBody to document body of theDoc
        set pageCount to count of pages of theDoc
        set sectionCount to count of sections of theDoc
        set tableCount to count of tables of theDoc
        set imageCount to count of images of theDoc
        set textItemCount to count of text items of theDoc
        set bodyStr to ""
        if hasBody then
            try
                set bodyStr to body text of theDoc as text
            end try
        end if
        if not wasOpen then close theDoc saving no
        set sep to "<<<PAGES_SEP>>>"
        return tmplName & sep & (hasBody as text) & sep & (pageCount as text) & sep & (sectionCount as text) & sep & (tableCount as text) & sep & (imageCount as text) & sep & (textItemCount as text) & sep & bodyStr
    end tell
end run
"""
    raw = run_osascript(script, [str(src)])
    parts = raw.split("<<<PAGES_SEP>>>", 7)
    if len(parts) != 8:
        raise PagesError("unexpected inspect output from Pages")
    tmpl, has_body, pages, sections, tables, images, text_items, body = parts
    summary = {
        "path": str(src),
        "template": tmpl,
        "document_body": has_body.lower() == "true",
        "pages": int(pages),
        "sections": int(sections),
        "tables": int(tables),
        "images": int(images),
        "text_items": int(text_items),
        "word_count": len(body.split()),
        "char_count": len(body),
        "body_preview": body[:600],
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    script = """
on run argv
    set inPath to item 1 of argv
    tell application "Pages"
        set wasOpen to false
        set targetText to (POSIX file inPath) as text
        repeat with d in documents
            try
                if (file of d as text) is targetText then set wasOpen to true
            end try
        end repeat
        set theDoc to open POSIX file inPath
        set bodyStr to ""
        if document body of theDoc then
            try
                set bodyStr to body text of theDoc as text
            end try
        end if
        set itemTexts to {}
        repeat with ti in text items of theDoc
            try
                set end of itemTexts to (object text of ti as text)
            end try
        end repeat
        set tblDump to {}
        repeat with t in tables of theDoc
            set tName to name of t
            set rCount to row count of t
            set cCount to column count of t
            set rowLines to {}
            repeat with r from 1 to rCount
                set cellVals to {}
                repeat with c from 1 to cCount
                    set fv to ""
                    try
                        set rawVal to formatted value of cell c of row r of t
                        if rawVal is not missing value then set fv to rawVal as text
                    end try
                    set end of cellVals to fv
                end repeat
                set AppleScript's text item delimiters to tab
                set end of rowLines to (cellVals as text)
            end repeat
            set AppleScript's text item delimiters to linefeed
            set end of tblDump to ("TABLE:" & tName & linefeed & (rowLines as text))
        end repeat
        if not wasOpen then close theDoc saving no
        set AppleScript's text item delimiters to "<<<ITEM_SEP>>>"
        set itemsJoined to itemTexts as text
        set AppleScript's text item delimiters to "<<<TBL_SEP>>>"
        set tblsJoined to tblDump as text
        return bodyStr & "<<<SEC_SEP>>>" & itemsJoined & "<<<SEC_SEP>>>" & tblsJoined
    end tell
end run
"""
    raw = run_osascript(script, [str(src)])
    body, items_raw, tbls_raw = raw.split("<<<SEC_SEP>>>", 2)
    text_items = [x for x in items_raw.split("<<<ITEM_SEP>>>") if x.strip()]
    tables: list[dict[str, Any]] = []
    for block in tbls_raw.split("<<<TBL_SEP>>>"):
        if not block.strip():
            continue
        lines = block.splitlines()
        name = lines[0].removeprefix("TABLE:") if lines else "Table"
        rows = [line.split("\t") for line in lines[1:]]
        tables.append({"name": name, "rows": rows})

    if args.json:
        print(json.dumps({"path": str(src), "body": body, "text_items": text_items, "tables": tables}, indent=2, ensure_ascii=False))
    else:
        if body.strip():
            print(body)
        for idx, ti in enumerate(text_items, start=1):
            print(f"\n[Text Box {idx}]\n{ti}")
        for tbl in tables:
            print(f"\n[Table: {tbl['name']}]")
            for row in tbl["rows"]:
                print(" | ".join(row))
    return 0


def _read_text_arg(text: str | None, file_path: str | None) -> str:
    if file_path:
        p = Path(file_path).expanduser()
        if not p.is_file():
            raise PagesError(f"body file not found: {p}")
        return p.read_text(encoding="utf-8")
    return text or ""


def cmd_create(args: argparse.Namespace) -> int:
    ensure_macos()
    dst = check_output(args.output, args.force)
    body = _read_text_arg(args.body, args.body_file)
    script = """
on run argv
    set outPath to item 1 of argv
    set tmplName to item 2 of argv
    set bodyStr to item 3 of argv
    tell application "Pages"
        set theDoc to make new document with properties {document template:template tmplName}
        if bodyStr is not "" and (document body of theDoc) then
            set body text of theDoc to bodyStr
        end if
        save theDoc in POSIX file outPath
        close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(script, [str(dst), args.template, body])
    print(json.dumps({"created": str(dst), "template": args.template}))
    return 0


def cmd_set_body(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    dst = check_output(args.output, args.force)
    body = _read_text_arg(args.body, args.body_file)
    copy_for_edit(src, dst)
    script = """
on run argv
    set docPath to item 1 of argv
    set bodyStr to item 2 of argv
    set modeStr to item 3 of argv
    tell application "Pages"
        set theDoc to open POSIX file docPath
        if not (document body of theDoc) then
            close theDoc saving no
            error "Document uses page-layout mode (no document body text)"
        end if
        if modeStr is "append" then
            set body text of theDoc to ((body text of theDoc as text) & bodyStr)
        else
            set body text of theDoc to bodyStr
        end if
        save theDoc
        close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(script, [str(dst), body, args.mode])
    print(json.dumps({"output": str(dst), "mode": args.mode}))
    return 0


def cmd_replace(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    dst = check_output(args.output, args.force)
    rep_path = Path(args.replacements).expanduser()
    if not rep_path.is_file():
        raise PagesError(f"replacements JSON not found: {rep_path}")
    raw_map = json.loads(rep_path.read_text(encoding="utf-8"))
    if not isinstance(raw_map, dict):
        raise PagesError("replacements JSON must be an object mapping old -> new strings")

    copy_for_edit(src, dst)
    # Read current body text, perform exact replacements in Python, and write back.
    read_script = """
on run argv
    set docPath to item 1 of argv
    tell application "Pages"
        set theDoc to open POSIX file docPath
        set bodyStr to body text of theDoc as text
        close theDoc saving no
        return bodyStr
    end tell
end run
"""
    body = run_osascript(read_script, [str(dst)])
    total = 0
    for old, new in raw_map.items():
        old_s, new_s = str(old), str(new)
        if old_s and old_s in body:
            total += body.count(old_s)
            body = body.replace(old_s, new_s)

    write_script = """
on run argv
    set docPath to item 1 of argv
    set bodyStr to item 2 of argv
    tell application "Pages"
        set theDoc to open POSIX file docPath
        set body text of theDoc to bodyStr
        save theDoc
        close theDoc saving no
    end tell
    return "OK"
end run
"""
    run_osascript(write_script, [str(dst), body])
    print(json.dumps({"output": str(dst), "replacements_applied": total}))
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    ensure_macos()
    src = check_input(args.input)
    dst = check_output(args.output, args.force)
    format_map = {
        "pdf": "PDF",
        "docx": "Microsoft Word",
        "epub": "EPUB",
        "rtf": "formatted text",
        "txt": "unformatted text",
        "pages09": "Pages 09",
    }
    quality_map = {"good": "Good", "better": "Better", "best": "Best"}
    export_fmt = format_map[args.format]
    props = f"with properties {{image quality:{quality_map[args.quality]}}}" if args.format == "pdf" else ""

    script = f"""
on run argv
    set inPath to item 1 of argv
    set outPath to item 2 of argv
    tell application "Pages"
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
    parser = argparse.ArgumentParser(description="Apple Pages (.pages) AppleScript bridge")
    sub = parser.add_subparsers(dest="command", required=True)

    p_tmpl = sub.add_parser("list-templates", help="List installed Pages templates")
    p_tmpl.set_defaults(func=cmd_list_templates)

    p_ins = sub.add_parser("inspect", help="Inspect a .pages document as JSON")
    p_ins.add_argument("input")
    p_ins.set_defaults(func=cmd_inspect)

    p_read = sub.add_parser("read", help="Read body text, text items, and tables")
    p_read.add_argument("input")
    p_read.add_argument("--json", action="store_true")
    p_read.set_defaults(func=cmd_read)

    p_crt = sub.add_parser("create", help="Create a new .pages document")
    p_crt.add_argument("output")
    p_crt.add_argument("--template", default="Blank")
    p_crt.add_argument("--body")
    p_crt.add_argument("--body-file")
    p_crt.add_argument("--force", action="store_true")
    p_crt.set_defaults(func=cmd_create)

    p_set = sub.add_parser("set-body", help="Replace document body text into a copy")
    p_set.add_argument("input")
    p_set.add_argument("output")
    p_set.add_argument("--body")
    p_set.add_argument("--body-file")
    p_set.add_argument("--force", action="store_true")
    p_set.set_defaults(func=cmd_set_body, mode="replace")

    p_app = sub.add_parser("append", help="Append text to document body into a copy")
    p_app.add_argument("input")
    p_app.add_argument("output")
    p_app.add_argument("--text", dest="body")
    p_app.add_argument("--body-file")
    p_app.add_argument("--force", action="store_true")
    p_app.set_defaults(func=cmd_set_body, mode="append")

    p_rep = sub.add_parser("replace", help="Apply JSON string replacements into a copy")
    p_rep.add_argument("input")
    p_rep.add_argument("replacements")
    p_rep.add_argument("output")
    p_rep.add_argument("--force", action="store_true")
    p_rep.set_defaults(func=cmd_replace)

    p_exp = sub.add_parser("export", help="Export a .pages document to another format")
    p_exp.add_argument("input")
    p_exp.add_argument("output")
    p_exp.add_argument("--format", choices=["pdf", "docx", "epub", "rtf", "txt", "pages09"], default="pdf")
    p_exp.add_argument("--quality", choices=["good", "better", "best"], default="best")
    p_exp.add_argument("--force", action="store_true")
    p_exp.set_defaults(func=cmd_export)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except PagesError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
