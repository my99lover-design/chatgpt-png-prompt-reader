# chatgpt-png-prompt-reader

> ⏳ **EDGE30 · D-1 — 30% off ends Dec 22, 2026 15:45 KST.** Library Exporter for ChatGPT Pro: $9 → **$6.30** with code `EDGE30` (auto-applied at checkout) · 30-day money-back guarantee.
> **→ Direct checkout ($6.30): https://lovelife465.gumroad.com/l/chatgpt-library-exporter?wanted=true**

**Read the prompt hidden inside ChatGPT PNG files — from your terminal. Zero dependencies, 100% local.**

> **No install? Try the free web viewer (runs in your browser, nothing is uploaded):**
> **https://chatgpt-png-viewer.my99lover.workers.dev**
>
> **Need your *whole* ChatGPT image library exported at once?**
> **Library Exporter for ChatGPT** is a Chrome extension that downloads your entire ChatGPT image library as one ZIP with the original prompt embedded in every PNG (+ `manifest.csv` / `manifest.json`). **Free for your 20 most recent images, Pro is a one-time $9.**
> → Chrome Web Store: https://chromewebstore.google.com/detail/ioejedilpcakaaccoeljnofackhembap
> → Gumroad (Pro $9 → **$6.30** with EDGE30): https://lovelife465.gumroad.com/l/chatgpt-library-exporter?wanted=true

---

ChatGPT can save the original prompt (and a little metadata) inside the PNG it produces, as PNG **text chunks** (`tEXt`, `zTXt`, `iTXt`). When you download or re-export those images — or open an old folder of them — the prompt is still sitting in the file. This script reads those chunks and prints the prompt, either for one file or for a whole folder, as plain text or JSON.

- **Zero dependencies** — Python 3.8+ standard library (or Node.js 18+ for the `.mjs` version)
- **100% local** — no network, no upload, no telemetry
- **Reads `tEXt`, `zTXt` and `iTXt`** (uncompressed and zlib-compressed, UTF-8 aware)
- **Understands ChatGPT's metadata keys** — `prompt`, `Prompt`, `ChatGPT Prompt`, `GPT Image Metadata`, `Description`, `Comment`, `parameters` (incl. JSON `prompt` fields)
- **Folder + JSON output** — easy to pipe into other scripts, CSV, or a spreadsheet

## Usage

```bash
# One image
python3 chatgpt_png_prompt_reader.py image.png

# A folder of images (top level)
python3 chatgpt_png_prompt_reader.py ./chatgpt-images

# A folder, recursively — all prompts as JSON
python3 chatgpt_png_prompt_reader.py ./chatgpt-images --recursive --json > prompts.json

# Show every text metadata chunk as well
python3 chatgpt_png_prompt_reader.py image.png --metadata
```

Node.js 18+ works the same way with the included ESM script:

```bash
node chatgpt-png-prompt-reader.mjs image.png
node chatgpt-png-prompt-reader.mjs ./chatgpt-images -r --json
```

### Options

| Option | Description |
| --- | --- |
| `-r`, `--recursive` | Scan folders recursively |
| `--json` | Print a JSON array of results (`file`, `width`, `height`, `chunks`, `prompt`, `promptSource`, `metadata`) |
| `--metadata` | Also print every text metadata chunk found in the file |
| `--version` | Print the version |

### Sample output

```
./chatgpt-images/cozy-nook.png (1024x1024)
  prompt [iTXt:prompt]:
    A cozy reading nook beside a rainy window, warm lamp light, watercolor style, soft shadows

./chatgpt-images/lighthouse.png (1024x1024)
  prompt [iTXt:GPT Image Metadata]:
    watercolor lighthouse at dusk

2 PNG file(s) · 2 prompt(s) found
```

JSON (`--json`):

```json
[
  {
    "file": "chatgpt-images/cozy-nook.png",
    "width": 1024,
    "height": 1024,
    "chunks": 5,
    "prompt": "A cozy reading nook beside a rainy window, warm lamp light, watercolor style, soft shadows",
    "promptSource": "iTXt:prompt",
    "metadata": [
      { "key": "prompt", "value": "A cozy reading nook beside a rainy window, warm lamp light, watercolor style, soft shadows", "kind": "iTXt" },
      { "key": "Software", "value": "ChatGPT Image Generator", "kind": "tEXt" }
    ]
  }
]
```

## How it works

A PNG is a sequence of chunks: `[length][type][data][CRC]`. Text metadata lives in three chunk types defined by the PNG spec:

| Chunk | Encoding | Notes |
| --- | --- | --- |
| `tEXt` | Latin-1 | `keyword\0text` |
| `zTXt` | Latin-1, zlib | `keyword\0[method][compressed text]` |
| `iTXt` | UTF-8, optional zlib | `keyword\0[flag][method][language\0][translated keyword\0]text` |

The script only reads chunk headers and text chunks — pixel (`IDAT`) data is never decompressed or modified. Prompt keys are checked in a fixed order (`Prompt`, `prompt`, `ChatGPT Prompt`, `GPT Image Metadata`, `Description`, `comment`, `parameters`); for the JSON-style keys (`GPT Image Metadata`, `parameters`) the `prompt` field is extracted from the JSON.

## Limitations (honest list)

- **If the metadata is gone, it is gone.** Screenshots, re-saving in an image editor, converting to JPEG/WebP, or "Save image as…" from a browser can strip PNG text chunks. Use the original PNG downloaded from ChatGPT.
- Only PNG files are scanned; JPEG/WebP have no equivalent chunk.
- Only the text chunks are read — EXIF, XMP and iCCP are ignored.
- Some images legitimately have no prompt (older chats, edited images); those print `(no prompt metadata found)`.
- The script warns nothing about CRC mismatches — corrupt chunks are skipped.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Related tools

- **Free web viewer** — drop a PNG in the browser, see the prompt: https://chatgpt-png-viewer.my99lover.workers.dev
- **Library Exporter for ChatGPT** (Chrome extension) — bulk export your entire ChatGPT image library to one ZIP with prompts embedded in every PNG; free for 20 images, Pro $9 one-time: https://chromewebstore.google.com/detail/ioejedilpcakaaccoeljnofackhembap
- **2026 AI Basic Act self-check** (free Korean-language web tool for Korean businesses): https://ai-basic-act-check.my99lover.workers.dev

## License

MIT — see [LICENSE](LICENSE).
