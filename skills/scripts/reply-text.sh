#!/usr/bin/env bash
# Reply to an Outlook message with a plain-text body, keeping line breaks and the quoted original.
# /reply {"comment": ...} drops newlines when the original is HTML, so build an HTML draft instead.
# Usage: reply-text.sh <message-id> <body.txt> [--all] [--no-send]
# Prints the draft id; sends unless --no-send.
set -euo pipefail
id=$1; file=$2; shift 2
action=createReply; send=1
for a in "$@"; do
  case $a in --all) action=createReplyAll ;; --no-send) send=0 ;; *) echo "unknown flag $a" >&2; exit 2 ;; esac
done
api() { MSYS_NO_PATHCONV=1 outlook-auth api "$@"; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
draft=$(api POST "/messages/$id/$action" -d '{}')
did=$(jq -r '.id' <<<"$draft")
[ -n "$did" ] && [ "$did" != null ] || { echo "createReply failed: $draft" >&2; exit 1; }
quoted=$(api GET "/messages/$did?\$select=body" | jq -r '.body.content')
# Escape HTML, one <p> per blank-line paragraph, <br> inside.
html=$(jq -Rrs 'gsub("&";"&amp;") | gsub("<";"&lt;") | gsub(">";"&gt;") | gsub("\r";"")
  | sub("\n+$";"") | split("\n\n") | map("<p>" + gsub("\n";"<br>") + "</p>") | join("")' "$file")
jq -n --arg c "<div>$html</div><br>$quoted" '{body:{contentType:"HTML",content:$c}}' > "$tmp/body.json"
api PATCH "/messages/$did" --stdin < "$tmp/body.json" >/dev/null
echo "$did"
[ $send = 1 ] && api POST "/messages/$did/send" >/dev/null && echo sent
exit 0
