#!/usr/bin/env python3
"""
ChatGPT Export → HTML Converter

Parses all conversations-*.json files from a ChatGPT data export and produces
a single searchable HTML viewer with a sidebar, dark/light mode, project
grouping, and full-text search.

Usage:
    python3 convert_chatgpt.py <export-folder> [-o output.html]

The export folder should be the unzipped ChatGPT export directory (or the
subdirectory inside it that contains the conversations-*.json files).
"""

import argparse
import glob
import html
import json
import os
import re
import sys
from datetime import datetime


# ── CLI ────────────────────────────────────────────────────────────────────
def parse_args():
    parser = argparse.ArgumentParser(
        description="Convert a ChatGPT data export into a searchable HTML file.",
    )
    parser.add_argument(
        "export_dir",
        help="Path to the unzipped ChatGPT export folder "
             "(the one containing conversations-*.json files).",
    )
    parser.add_argument(
        "-o", "--output",
        default="chatgpt_conversations.html",
        help="Output HTML file path (default: chatgpt_conversations.html "
             "in the current directory).",
    )
    return parser.parse_args()


# ── helpers ────────────────────────────────────────────────────────────────
def find_conversation_files(directory: str) -> list[str]:
    """Find all conversations-*.json files, searching one level deep."""
    pattern = os.path.join(directory, "conversations-*.json")
    files = sorted(glob.glob(pattern))
    if not files:
        # The export zip often has a single long-named subdirectory
        for entry in os.listdir(directory):
            sub = os.path.join(directory, entry)
            if os.path.isdir(sub):
                pattern = os.path.join(sub, "conversations-*.json")
                files = sorted(glob.glob(pattern))
                if files:
                    break
    return files


def extract_messages(mapping: dict) -> list[dict]:
    """Walk the mapping tree and return user/assistant messages in order."""
    all_ids = set(mapping.keys())
    child_ids = set()
    for node in mapping.values():
        child_ids.update(node.get("children", []))

    roots = all_ids - child_ids
    root = roots.pop() if roots else next(iter(mapping))

    # Follow first-child path (the "main" conversation branch)
    messages = []
    current = root
    while current:
        node = mapping.get(current, {})
        msg = node.get("message")
        if msg:
            role = msg.get("author", {}).get("role", "")
            if role in ("user", "assistant"):
                parts = msg.get("content", {}).get("parts", [])
                text_parts = []
                for p in parts:
                    if isinstance(p, str):
                        text_parts.append(p)
                    elif isinstance(p, dict):
                        if "text" in p:
                            text_parts.append(p["text"])
                        elif p.get("content_type") == "text":
                            text_parts.append(p.get("text", ""))
                text = "\n".join(text_parts).strip()
                if text:
                    messages.append({
                        "role": role,
                        "text": text,
                        "ts": msg.get("create_time"),
                    })
        kids = node.get("children", [])
        current = kids[0] if kids else None

    return messages


def get_project_name(conv: dict) -> str:
    """Try to extract a project / folder name from conversation metadata.

    ChatGPT exports may store project info in several places depending on the
    export version.  We check them all and return the first match.
    """
    # Top-level fields
    for key in ("project_name", "folder_name"):
        if conv.get(key):
            return str(conv[key])

    # conversation_origin dict
    origin = conv.get("conversation_origin")
    if isinstance(origin, dict):
        for key in ("project", "name", "project_name"):
            if origin.get(key):
                return str(origin[key])
        if origin.get("type") == "project":
            return conv.get("title", "Project")

    # metadata dict
    meta = conv.get("metadata")
    if isinstance(meta, dict):
        for key in ("project_name", "project", "folder_name", "folder"):
            if meta.get(key):
                return str(meta[key])

    # Custom GPTs (gizmo)
    if conv.get("gizmo_id"):
        return "Custom GPT"

    # Non-default template
    template = conv.get("conversation_template_id")
    if template and template != "default":
        return f"Template: {template}"

    return ""


def escape_html(text: str) -> str:
    """HTML-escape and apply lightweight Markdown rendering."""
    t = html.escape(text)
    # Fenced code blocks
    t = re.sub(
        r"```(\w*)\n(.*?)```",
        lambda m: (
            f'<pre><code class="lang-{m.group(1)}">'
            f"{m.group(2)}</code></pre>"
        ),
        t,
        flags=re.DOTALL,
    )
    # Inline code
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    # Bold
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    # Newlines → <br> (but not inside <pre>)
    parts = re.split(r"(<pre>.*?</pre>)", t, flags=re.DOTALL)
    return "".join(
        p if p.startswith("<pre>") else p.replace("\n", "<br>\n")
        for p in parts
    )


# ── HTML template pieces ──────────────────────────────────────────────────
CSS = """\
:root {
  --bg: #ffffff; --bg2: #f7f7f8; --fg: #1a1a1a; --fg2: #666;
  --border: #e0e0e0; --accent: #10a37f; --accent2: #0d8c6d;
  --user-bg: #f0f4f9; --asst-bg: #ffffff;
  --sidebar-bg: #fafafa; --sidebar-hover: #efefef;
  --code-bg: #f4f4f4; --shadow: rgba(0,0,0,0.06);
  --project-bg: #e8f5e9; --project-fg: #2e7d32;
}
[data-theme="dark"] {
  --bg: #1e1e1e; --bg2: #2a2a2a; --fg: #e0e0e0; --fg2: #999;
  --border: #3a3a3a; --accent: #19c37d; --accent2: #15a86a;
  --user-bg: #2a2f35; --asst-bg: #1e1e1e;
  --sidebar-bg: #252525; --sidebar-hover: #333;
  --code-bg: #2d2d2d; --shadow: rgba(0,0,0,0.3);
  --project-bg: #1b3a1e; --project-fg: #66bb6a;
}
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto,
               Helvetica, Arial, sans-serif;
  background: var(--bg); color: var(--fg);
  display: flex; height: 100vh; overflow: hidden;
  transition: background 0.3s, color 0.3s;
}
#sidebar {
  width: 320px; min-width: 280px; background: var(--sidebar-bg);
  border-right: 1px solid var(--border);
  display: flex; flex-direction: column; height: 100vh;
  transition: background 0.3s;
}
#sidebar-header { padding: 16px; border-bottom: 1px solid var(--border); }
#sidebar-header h1 {
  font-size: 16px; font-weight: 600; margin-bottom: 12px; color: var(--fg);
}
.controls { display: flex; gap: 8px; align-items: center; }
#search {
  flex: 1; padding: 8px 12px; border: 1px solid var(--border);
  border-radius: 8px; background: var(--bg); color: var(--fg);
  font-size: 14px; outline: none; transition: border 0.2s;
}
#search:focus { border-color: var(--accent); }
#theme-toggle {
  background: var(--bg2); border: 1px solid var(--border);
  border-radius: 8px; padding: 7px 10px; cursor: pointer;
  font-size: 16px; line-height: 1; transition: background 0.2s;
}
#theme-toggle:hover { background: var(--sidebar-hover); }
#filter-row { display: flex; gap: 6px; margin-top: 8px; flex-wrap: wrap; }
#project-filter {
  flex: 1; padding: 6px 10px; border: 1px solid var(--border);
  border-radius: 6px; background: var(--bg); color: var(--fg);
  font-size: 13px; outline: none;
}
#sidebar-list { flex: 1; overflow-y: auto; padding: 8px; }
.sidebar-group { margin-bottom: 4px; }
.sidebar-group-header {
  padding: 8px 12px; font-size: 13px; font-weight: 600;
  color: var(--project-fg); cursor: pointer;
  border-radius: 6px; display: flex; align-items: center; gap: 6px;
  user-select: none;
}
.sidebar-group-header:hover { background: var(--sidebar-hover); }
.group-arrow {
  font-size: 10px; transition: transform 0.2s; display: inline-block;
}
.sidebar-group-header.collapsed .group-arrow { transform: rotate(-90deg); }
.sidebar-group-header.collapsed + .sidebar-group-items { display: none; }
.group-count {
  margin-left: auto; font-size: 11px; color: var(--fg2); font-weight: 400;
}
.sidebar-item {
  padding: 10px 12px; border-radius: 8px; cursor: pointer;
  margin-bottom: 2px; transition: background 0.15s;
}
.sidebar-item:hover { background: var(--sidebar-hover); }
.sidebar-item.active { background: var(--accent); color: #fff; }
.sidebar-item.active .sidebar-date { color: rgba(255,255,255,0.7); }
.sidebar-item.active .sidebar-project {
  background: rgba(255,255,255,0.2); color: #fff;
}
.sidebar-title {
  font-size: 14px; font-weight: 500; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis;
}
.sidebar-meta { display: flex; align-items: center; gap: 6px; margin-top: 3px; }
.sidebar-date { font-size: 12px; color: var(--fg2); }
.sidebar-project {
  font-size: 10px; padding: 1px 6px; border-radius: 4px;
  background: var(--project-bg); color: var(--project-fg);
  font-weight: 600; white-space: nowrap;
}
.count-badge {
  font-size: 12px; color: var(--fg2); padding: 8px 16px;
  border-top: 1px solid var(--border);
}
#main { flex: 1; overflow-y: auto; padding: 0; }
#placeholder {
  display: flex; align-items: center; justify-content: center;
  height: 100%; color: var(--fg2); font-size: 18px;
}
.conversation { max-width: 820px; margin: 0 auto; padding: 32px 24px; }
.conv-title { font-size: 22px; font-weight: 600; margin-bottom: 4px; }
.conv-date { font-size: 13px; color: var(--fg2); margin-bottom: 24px; }
.conv-project-badge {
  display: inline-block; font-size: 12px; padding: 3px 10px;
  border-radius: 6px; background: var(--project-bg); color: var(--project-fg);
  font-weight: 600; margin-bottom: 12px;
}
.message {
  margin-bottom: 20px; padding: 16px 20px; border-radius: 12px;
  box-shadow: 0 1px 3px var(--shadow);
}
.msg-user { background: var(--user-bg); }
.msg-assistant { background: var(--asst-bg); border: 1px solid var(--border); }
.msg-role {
  font-size: 12px; font-weight: 700; text-transform: uppercase;
  letter-spacing: 0.5px; margin-bottom: 8px; color: var(--accent);
}
.msg-user .msg-role { color: #5b6abf; }
.msg-text { font-size: 15px; line-height: 1.65; word-wrap: break-word; }
.msg-text code {
  background: var(--code-bg); padding: 2px 5px; border-radius: 4px;
  font-family: "SF Mono", Menlo, monospace; font-size: 13px;
}
.msg-text pre {
  background: var(--code-bg); padding: 14px 16px; border-radius: 8px;
  overflow-x: auto; margin: 10px 0;
}
.msg-text pre code {
  background: transparent; padding: 0; font-size: 13px; line-height: 1.5;
}
.msg-text strong { font-weight: 600; }
"""

JS = """\
const items = document.querySelectorAll('.sidebar-item');
const convs  = document.querySelectorAll('.conversation');
const groups = document.querySelectorAll('.sidebar-group');
const placeholder = document.getElementById('placeholder');
const searchBox = document.getElementById('search');
const projectFilter = document.getElementById('project-filter');

const projectSet = new Set();
items.forEach(item => {
  const p = item.dataset.project;
  if (p) projectSet.add(p);
});
[...projectSet].sort().forEach(p => {
  const opt = document.createElement('option');
  opt.value = p;
  opt.textContent = p;
  projectFilter.appendChild(opt);
});

function showConversation(idx) {
  placeholder.style.display = 'none';
  convs.forEach(c => c.style.display = 'none');
  const target = document.getElementById('conv-' + idx);
  if (target) target.style.display = 'block';
  items.forEach(i => i.classList.remove('active'));
  document.querySelector(`.sidebar-item[data-idx="${idx}"]`)?.classList.add('active');
  document.getElementById('main').scrollTop = 0;
}

function filterSidebar() {
  const q = searchBox.value.toLowerCase();
  const proj = projectFilter.value;
  items.forEach(item => {
    const title = item.querySelector('.sidebar-title').textContent.toLowerCase();
    const idx = item.dataset.idx;
    const itemProj = item.dataset.project || '';
    const conv = document.getElementById('conv-' + idx);
    const text = conv ? conv.textContent.toLowerCase() : '';
    const matchesSearch = !q || title.includes(q) || text.includes(q);
    const matchesProject = !proj || itemProj === proj;
    item.style.display = (matchesSearch && matchesProject) ? '' : 'none';
  });
  groups.forEach(group => {
    const visibleItems = group.querySelectorAll('.sidebar-item:not([style*="display: none"])');
    group.style.display = visibleItems.length > 0 ? '' : 'none';
  });
}

function toggleGroup(header) {
  header.classList.toggle('collapsed');
}

function toggleTheme() {
  const root = document.documentElement;
  const isDark = root.getAttribute('data-theme') === 'dark';
  root.setAttribute('data-theme', isDark ? '' : 'dark');
  document.getElementById('theme-toggle').textContent =
    isDark ? String.fromCodePoint(0x1F319) : String.fromCodePoint(0x2600);
}

if (items.length > 0) showConversation(items[0].dataset.idx);
"""


# ── main ───────────────────────────────────────────────────────────────────
def main():
    args = parse_args()
    export_dir = os.path.expanduser(args.export_dir)
    output_path = os.path.expanduser(args.output)

    if not os.path.isdir(export_dir):
        print(f"ERROR: '{export_dir}' is not a directory.", file=sys.stderr)
        sys.exit(1)

    files = find_conversation_files(export_dir)
    if not files:
        print(
            f"ERROR: No conversations-*.json files found in '{export_dir}' "
            f"or its subdirectories.",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Found {len(files)} conversation file(s):")
    for f in files:
        size_mb = os.path.getsize(f) / (1024 * 1024)
        print(f"  {os.path.basename(f)} ({size_mb:.1f} MB)")

    # Load all conversations from every file
    all_conversations = []
    for filepath in files:
        print(f"Reading {os.path.basename(filepath)} ...")
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            all_conversations.extend(data)
        elif isinstance(data, dict):
            all_conversations.append(data)

    print(f"\nTotal conversations loaded: {len(all_conversations)}")

    # Sort newest first
    all_conversations.sort(key=lambda c: c.get("create_time") or 0, reverse=True)

    # Group by project
    projects: dict[str, list] = {}
    ungrouped: list = []
    for conv in all_conversations:
        project = get_project_name(conv)
        if project:
            projects.setdefault(project, []).append(conv)
        else:
            ungrouped.append(conv)

    print(f"Projects detected: {len(projects)}")
    for name, convs in sorted(projects.items()):
        print(f"  '{name}': {len(convs)} conversations")
    print(f"Ungrouped conversations: {len(ungrouped)}")

    # ── Build HTML fragments ───────────────────────────────────────────────
    sidebar_parts: list[str] = []
    conv_parts: list[str] = []
    idx = 0

    def render_conversation(conv, idx_val, project_label=""):
        title = conv.get("title") or f"Conversation {idx_val + 1}"
        safe_title = html.escape(title)
        create_time = conv.get("create_time")
        date_str = ""
        if create_time:
            try:
                date_str = datetime.fromtimestamp(create_time).strftime("%Y-%m-%d")
            except Exception:
                pass

        messages = extract_messages(conv.get("mapping", {}))

        # Sidebar entry
        badge = ""
        if project_label:
            badge = (
                f'<span class="sidebar-project">'
                f"{html.escape(project_label)}</span>"
            )

        sidebar = (
            f'<div class="sidebar-item" data-idx="{idx_val}" '
            f'data-project="{html.escape(project_label)}" '
            f'onclick="showConversation({idx_val})">'
            f'<div class="sidebar-title">{safe_title}</div>'
            f'<div class="sidebar-meta">{badge}'
            f'<span class="sidebar-date">{date_str}</span></div>'
            f"</div>"
        )

        # Message content
        msg_html = []
        for m in messages:
            label = "You" if m["role"] == "user" else "ChatGPT"
            cls = "msg-user" if m["role"] == "user" else "msg-assistant"
            msg_html.append(
                f'<div class="message {cls}">'
                f'<div class="msg-role">{label}</div>'
                f'<div class="msg-text">{escape_html(m["text"])}</div>'
                f"</div>"
            )

        proj_hdr = ""
        if project_label:
            proj_hdr = (
                f'<div class="conv-project-badge">'
                f"{html.escape(project_label)}</div>"
            )

        conv_html = (
            f'<div class="conversation" id="conv-{idx_val}" style="display:none;">'
            f"{proj_hdr}"
            f'<h2 class="conv-title">{safe_title}</h2>'
            f'<div class="conv-date">{date_str}</div>'
            f"{''.join(msg_html)}"
            f"</div>"
        )
        return sidebar, conv_html

    # Project groups
    for project_name in sorted(projects.keys()):
        sidebar_parts.append(
            f'<div class="sidebar-group" '
            f'data-project="{html.escape(project_name)}">'
            f'<div class="sidebar-group-header" onclick="toggleGroup(this)">'
            f'<span class="group-arrow">&#9660;</span> '
            f"{html.escape(project_name)}"
            f'<span class="group-count">{len(projects[project_name])}</span>'
            f"</div>"
            f'<div class="sidebar-group-items">'
        )
        for conv in projects[project_name]:
            s, c = render_conversation(conv, idx, project_name)
            sidebar_parts.append(s)
            conv_parts.append(c)
            idx += 1
        sidebar_parts.append("</div></div>")

    # Ungrouped
    if ungrouped:
        if projects:
            sidebar_parts.append(
                '<div class="sidebar-group" data-project="">'
                '<div class="sidebar-group-header" onclick="toggleGroup(this)">'
                '<span class="group-arrow">&#9660;</span> General'
                f'<span class="group-count">{len(ungrouped)}</span>'
                "</div>"
                '<div class="sidebar-group-items">'
            )
        for conv in ungrouped:
            s, c = render_conversation(conv, idx, "")
            sidebar_parts.append(s)
            conv_parts.append(c)
            idx += 1
        if projects:
            sidebar_parts.append("</div></div>")

    total = idx

    # ── Assemble final HTML ────────────────────────────────────────────────
    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>ChatGPT Conversations</title>
<style>
{CSS}
</style>
</head>
<body>
<div id="sidebar">
  <div id="sidebar-header">
    <h1>ChatGPT Conversations</h1>
    <div class="controls">
      <input type="text" id="search" placeholder="Search conversations..."
             oninput="filterSidebar()">
      <button id="theme-toggle" onclick="toggleTheme()"
              title="Toggle dark/light mode">&#127769;</button>
    </div>
    <div id="filter-row">
      <select id="project-filter" onchange="filterSidebar()">
        <option value="">All Projects</option>
      </select>
    </div>
  </div>
  <div id="sidebar-list">
    {"".join(sidebar_parts)}
  </div>
  <div class="count-badge">{total} conversations</div>
</div>
<div id="main">
  <div id="placeholder">&#8592; Select a conversation</div>
  {"".join(conv_parts)}
</div>
<script>
{JS}
</script>
</body>
</html>"""

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(doc)

    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    print(f"\n{'=' * 60}")
    print(f"Saved to {output_path} ({size_mb:.1f} MB)")
    print(f"Total conversations: {total}")
    if projects:
        print(f"Projects: {', '.join(sorted(projects.keys()))}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
