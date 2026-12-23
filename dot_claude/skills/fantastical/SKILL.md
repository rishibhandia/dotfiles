---
name: fantastical
description: Calendar integration with Fantastical app on macOS. Use when creating calendar events, adding todos/reminders, or opening the calendar to specific dates. Triggers on requests like "add to calendar", "schedule meeting", "create reminder", "add todo". macOS only; requires Fantastical.
---

# Fantastical Calendar Integration

macOS-only skill for creating calendar events and todos via Fantastical.

## Resolve the bundled scripts

Set `FANTASTICAL_SKILL_DIR` to the directory containing this `SKILL.md` (use the exact path supplied by the current agent environment; do not assume a Claude- or Codex-specific home directory). Invoke scripts with `bash` because deployed skill scripts are non-executable (`0644`).

```bash
FANTASTICAL_SKILL_DIR="/absolute/path/to/fantastical"
```

## Creating Events

Use `scripts/add_event.sh` with natural language:

```bash
bash "$FANTASTICAL_SKILL_DIR/scripts/add_event.sh" "Meeting with John tomorrow at 3pm"
bash "$FANTASTICAL_SKILL_DIR/scripts/add_event.sh" "Lunch with Sarah Friday noon at Cafe Roma"
bash "$FANTASTICAL_SKILL_DIR/scripts/add_event.sh" "Team standup every weekday at 9am"
```

Fantastical's parser understands:
- Relative dates: "tomorrow", "next Tuesday", "in 2 weeks"
- Times: "3pm", "15:00", "noon", "morning"
- Durations: "for 30 minutes", "for 2 hours"
- Locations: "at [place]"
- Calendars: "calendar Work" or "/Work"
- Recurrence: "every day", "weekly", "monthly on the 15th"

## Creating Todos

Use `scripts/add_todo.sh`:

```bash
bash "$FANTASTICAL_SKILL_DIR/scripts/add_todo.sh" "Review PR by Friday"
bash "$FANTASTICAL_SKILL_DIR/scripts/add_todo.sh" "Call dentist tomorrow"
```

## Opening Calendar to Date

Use `scripts/show_date.sh` with `YYYY-MM-DD` format:

```bash
bash "$FANTASTICAL_SKILL_DIR/scripts/show_date.sh" 2026-01-20
```

## Limitations

- macOS only (requires Fantastical app)
- Write-only: can create events/todos but not read schedule
- Event creation uses `add immediately` — no confirmation dialog
