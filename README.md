# ChatGPT Export Viewer

A single Python script that converts your [ChatGPT data export](https://help.openai.com/en/articles/7260999-how-do-i-export-my-chatgpt-history-and-data) into a clean, searchable HTML file you can open in any browser.

![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue)
![No dependencies](https://img.shields.io/badge/dependencies-none-green)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)

## Features

- Reads **all** `conversations-*.json` files (handles large, multi-file exports)
- Sidebar with every conversation title, sorted newest-first
- **Full-text search** across titles and message content
- **Dark / light mode** toggle
- **Project grouping** — conversations from ChatGPT Projects are grouped in collapsible sidebar sections with a dropdown filter
- Lightweight Markdown rendering (code blocks, inline code, bold)
- Zero dependencies — uses only the Python standard library
- Produces a single self-contained HTML file

## Quick start

1. [Export your ChatGPT data](https://help.openai.com/en/articles/7260999-how-do-i-export-my-chatgpt-history-and-data) and unzip the download.

2. Run the script, pointing it at the unzipped folder:

   ```bash
   python3 convert_chatgpt.py ~/Downloads/chatgpt-export/
   ```

3. Open the generated `chatgpt_conversations.html` in your browser.

## Usage

```
python3 convert_chatgpt.py <export-folder> [-o output.html]
```

| Argument | Description |
|---|---|
| `export-folder` | Path to the unzipped ChatGPT export directory. The script will auto-detect the `conversations-*.json` files, even if they're in a subdirectory. |
| `-o`, `--output` | Output file path. Defaults to `chatgpt_conversations.html` in the current directory. |

### Examples

```bash
# Basic usage — output to current directory
python3 convert_chatgpt.py ~/Downloads/2024-03-01-chatgpt-export/

# Custom output location
python3 convert_chatgpt.py ~/Downloads/2024-03-01-chatgpt-export/ -o ~/Desktop/my_chats.html
```

## How it works

ChatGPT's export contains one or more `conversations-*.json` files. Each conversation uses a tree structure (to support branching when you edit/regenerate messages). The script walks each tree following the main branch, extracts user and assistant messages, and renders them into a single HTML file with embedded CSS and JavaScript — no server required.

## Requirements

- Python 3.8 or later
- No third-party packages needed

## License

[MIT](LICENSE)
