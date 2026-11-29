#!/bin/bash
# Antigravity CLI (agy) statusline
# Format: user@host dir [git_branch ●●●] [ctx:N%] [Model] [q:5h N% wk N%]

input=$(cat)
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"

# jq is installed by the Brewfile; if it isn't there yet, degrade gracefully
# instead of erroring on every statusline refresh.
if ! command -v jq &>/dev/null; then
    printf '%s@%s' "$(whoami)" "$(hostname -s 2>/dev/null || hostname)"
    exit 0
fi

parsed=$(printf '%s' "$input" | jq -r '
  def fmt_dur($s):
    if ($s == null) or ($s <= 0) then ""
    elif $s >= 86400 then "\(($s / 86400) | floor)d\((($s % 86400) / 3600) | floor)h"
    elif $s >= 3600 then "\(($s / 3600) | floor)h\((($s % 3600) / 60) | floor)m"
    else "\((($s + 59) / 60) | floor)m"
    end;
  def short_key($k):
    ($k | ascii_downcase) as $lk |
    if ($lk | contains("5h")) or ($lk | contains("five")) then "5h"
    elif ($lk | contains("week")) or ($lk | contains("7d")) then "wk"
    elif ($lk | contains("day")) or ($lk | contains("24h")) then "1d"
    else ($k | sub("^(gemini|3p|claude|anthropic)-"; ""))
    end;
  def bucket_rank($k):
    ($k | ascii_downcase) as $lk |
    if ($lk | contains("5h")) or ($lk | contains("five")) then 0
    elif ($lk | contains("day")) or ($lk | contains("24h")) then 1
    elif ($lk | contains("week")) or ($lk | contains("7d")) then 2
    else 3
    end;

  ((.workspace.current_dir // .cwd // "") | gsub("[\r\n]"; " ")) as $cwd |
  ((.model.display_name // .model.id // "") | gsub("[\r\n]"; " ")) as $model |
  (
    if .context_window.used_percentage != null then
      (.context_window.used_percentage | round | tostring)
    elif ((.context_window.context_window_size // 0) > 0) and (.context_window.current_usage != null) then
      ((((.context_window.current_usage.input_tokens // 0)
        + (.context_window.current_usage.cache_creation_input_tokens // 0)
        + (.context_window.current_usage.cache_read_input_tokens // 0))
        * 100 / .context_window.context_window_size) | floor | tostring)
    else ""
    end
  ) as $ctx |
  ($model | ascii_downcase) as $ml |
  ([(.quota // {}) | to_entries[]
    | select((.value | type) == "object")
    | select((.value.disabled // false) | not)
    | select(.value.remaining_fraction != null)
  ]) as $all |
  (
    if ($ml | contains("gemini")) then
      ($all | map(select(.key | ascii_downcase | contains("gemini")))) as $g |
      if ($g | length) > 0 then $g
      else ($all | map(select((.key | ascii_downcase | test("3p|claude|anthropic|gpt|partner")) | not)))
      end
    elif ($ml != "") then
      ($all | map(select(.key | ascii_downcase | test("3p|claude|anthropic|gpt|partner")))) as $tp |
      if ($tp | length) > 0 then $tp
      else ($all | map(select((.key | ascii_downcase | contains("gemini")) | not)))
      end
    else $all
    end
  ) as $matched |
  ($matched
    | sort_by(bucket_rank(.key), .key)
    | map(
        ((1 - (.value.remaining_fraction | if . < 0 then 0 elif . > 1 then 1 else . end)) * 100 | round) as $used |
        fmt_dur(.value.reset_in_seconds) as $rst |
        "\(short_key(.key))|\($used)|\($rst)"
      )
    | join(";")
  ) as $quotas |
  $cwd, $ctx, $model, $quotas
' 2>/dev/null) || parsed=""

{
    IFS= read -r cwd || cwd=""
    IFS= read -r ctx_pct || ctx_pct=""
    IFS= read -r model || model=""
    IFS= read -r quotas || quotas=""
} <<<"$parsed"

if [ -z "$cwd" ]; then
    printf '%s@%s' "$(whoami)" "$(hostname -s 2>/dev/null || hostname)"
    exit 0
fi

color_for_pct() {
    local p=$1
    if [ "$p" -lt 50 ]; then
        printf '\033[32m'
    elif [ "$p" -lt 80 ]; then
        printf '\033[33m'
    else
        printf '\033[31m'
    fi
}

# --- Context usage (color-coded) ---
context_info=""
case "$ctx_pct" in
    ''|*[!0-9]*) ;;
    *)
        ctx_color=$(color_for_pct "$ctx_pct")
        context_info=$(printf ' %s[ctx:%d%%]' "$ctx_color" "$ctx_pct")
        ;;
esac

# --- Model ---
model_info=""
if [ -n "$model" ]; then
    model_info=$(printf ' \033[36m[%s]' "$model")
fi

# --- Quota usage (active model family, e.g. 5h + weekly) ---
quota_info=""
if [ -n "$quotas" ]; then
    max_used=0
    parts=""
    IFS=';' read -ra entries <<<"$quotas"
    for entry in "${entries[@]}"; do
        IFS='|' read -r q_label q_used q_reset <<<"$entry"
        case "$q_used" in ''|*[!0-9]*) continue ;; esac
        if [ "$q_used" -gt "$max_used" ]; then
            max_used=$q_used
        fi
        q_color=$(color_for_pct "$q_used")
        if [ "$q_used" -ge 50 ] && [ -n "$q_reset" ]; then
            item=$(printf '%s%s %d%%(%s)' "$q_color" "$q_label" "$q_used" "$q_reset")
        else
            item=$(printf '%s%s %d%%' "$q_color" "$q_label" "$q_used")
        fi
        if [ -n "$parts" ]; then
            parts="$parts $item"
        else
            parts="$item"
        fi
    done
    if [ -n "$parts" ]; then
        bracket_color=$(color_for_pct "$max_used")
        quota_info=$(printf ' %s[q:%s%s]' "$bracket_color" "$parts" "$bracket_color")
    fi
fi

# --- User / host / dir ---
username=$(whoami)
hostname=$(hostname -s 2>/dev/null || hostname)
dir_display=$(basename "$cwd")

# --- Git info ---
git_info=""
if git -C "$cwd" rev-parse --git-dir >/dev/null 2>&1; then
    branch=$(git -C "$cwd" branch --show-current 2>/dev/null || echo "detached")
    [ -z "$branch" ] && branch="detached"
    git_status=$(git -C "$cwd" --no-optional-locks status --porcelain 2>/dev/null)
    staged="" unstaged="" untracked=""
    printf '%s\n' "$git_status" | grep -q '^[MADRCU]' && staged=$(printf '\033[32m●')
    printf '%s\n' "$git_status" | grep -q '^.[MD]' && unstaged=$(printf '\033[33m●')
    printf '%s\n' "$git_status" | grep -q '^??' && untracked=$(printf '\033[31m●')
    git_info=$(printf ' [\033[32m%s%s%s%s\033[34m]' "$branch" "$staged" "$unstaged" "$untracked")
fi

printf '\033[37m%s@%s %s%s%s%s%s\033[0m' \
    "$username" "$hostname" "$dir_display" \
    "$git_info" "$context_info" "$model_info" "$quota_info"
