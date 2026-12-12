"""Create and verify Outlook HTML drafts via outlook-auth."""
import argparse
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from urllib.parse import quote


def cli():
    if os.name != "nt":
        return ["outlook-auth"]
    # npm's .cmd shim would pass Graph paths through cmd.exe.
    shim = shutil.which("outlook-auth.ps1") or shutil.which("outlook-auth.cmd")
    if not shim:
        raise ValueError("Install outlook-auth with npm link")
    base = Path(shim).parent
    node = base / "node.exe"
    return [str(node) if node.exists() else "node",
            str(base / "node_modules/outlook-cli-skill/cli/dist/index.js")]


def api(method, path, data=None):
    command = cli() + ["api", method, path]
    with tempfile.TemporaryDirectory() as folder:
        if data is not None:
            payload = Path(folder) / "body.json"
            payload.write_text(json.dumps(data), encoding="utf-8")
            command.extend(["-d", "@" + str(payload)])
        result = subprocess.run(command, stdout=subprocess.PIPE, check=True)
    return json.loads(result.stdout or b"{}")


def render(text):
    parts = []
    for paragraph in re.split(r"\n\s*\n", text.strip()):
        if paragraph.strip():
            escaped = html.escape(paragraph.strip(), quote=False)
            bold = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
            parts.append("<p>" + bold.replace("\n", "<br>") + "</p>")
    if not parts:
        raise ValueError("Empty body")
    return parts


def message(mid):
    if not mid or mid in (".", ".."):
        raise ValueError("Invalid message id")
    return "/messages/" + quote(mid, safe="=")


def body(content):
    return {"body": {"contentType": "HTML", "content": content}}


def recipients(addresses):
    return [{"emailAddress": {"address": addr}} for addr in addresses]


def insert(original, mine):
    opening = re.search(r"<body\b[^>]*>", original, re.I)
    if not opening:
        raise ValueError("Missing HTML body in reply draft")
    return original[:opening.end()] + mine + original[opening.end():]


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def flat(text):
    return re.sub(r"\s+", " ", text)


def check(mid, parts):
    stored = api("GET", message(mid) + "?$select=body,isDraft")
    if stored["isDraft"] is not True or stored["body"]["contentType"].lower() != "html":
        raise ValueError("Expected an HTML draft")
    content = stored["body"]["content"]
    # Keep only a digest and count so send can recheck without retaining mail.
    receipt = Path.home() / ".outlook-auth" / "verified" / digest(mid)
    if parts is None:
        if not receipt.exists():
            raise ValueError("Run check with --body-file on this machine first")
        expected, count = json.loads(receipt.read_text(encoding="ascii"))
        if expected != digest(content):
            raise ValueError("Draft changed since check")
        return count
    # Match our leading paragraphs in order, outside the quoted original.
    first = re.search(r"<p\b", content, re.I)
    pattern = r"\s*".join(re.escape(flat(p)) for p in parts)
    if not first or not re.match(pattern, flat(content[first.start():])):
        raise ValueError("Stored paragraphs differ from body file")
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps([digest(content), len(parts)]), encoding="ascii")
    return len(parts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    new = commands.add_parser("new")
    forward = commands.add_parser("forward")
    forward.add_argument("--message-id", required=True)
    for command in (new, forward):
        command.add_argument("--to", action="append", required=True)
        command.add_argument("--cc", action="append", default=[])
    new.add_argument("--subject", required=True)
    reply = commands.add_parser("reply")
    reply.add_argument("--message-id", required=True)
    reply.add_argument("--all", action="store_true")
    verify = commands.add_parser("check")
    send = commands.add_parser("send")
    for command in (verify, send):
        command.add_argument("--draft-id", required=True)
    for command in (new, reply, forward, verify, send):
        command.add_argument("--body-file", type=Path, required=command is not send)
    args = parser.parse_args()
    mid = getattr(args, "draft_id", "-")
    try:
        parts = render(args.body_file.read_text(encoding="utf-8-sig")) if args.body_file else None
        if args.action in ("new", "reply", "forward"):
            mine = '<div style="font-family:Calibri,sans-serif;font-size:11pt">\n'
            mine += "\n".join(parts) + "\n</div>\n"
            if args.action == "new":
                data = body("<html><body>" + mine + "</body></html>")
                data.update(subject=args.subject, toRecipients=recipients(args.to),
                            ccRecipients=recipients(args.cc))
                mid = api("POST", "/messages", data)["id"]
            else:
                action = "/createForward" if args.action == "forward" else (
                    "/createReplyAll" if args.all else "/createReply")
                mid = api("POST", message(args.message_id) + action, {})["id"]
                original = api("GET", message(mid) + "?$select=body")["body"]["content"]
                data = body(insert(original, mine))
                if args.action == "forward":
                    data.update(toRecipients=recipients(args.to), ccRecipients=recipients(args.cc))
                api("PATCH", message(mid), data)
        count = check(mid, parts)
        if args.action == "send":
            api("POST", message(mid) + "/send")
        print("DRAFT_OK", mid, count)
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        print("DRAFT_BAD", mid, error)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
