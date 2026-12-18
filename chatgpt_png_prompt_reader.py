#!/usr/bin/env python3
"""chatgpt-png-prompt-reader — read the prompt hidden inside ChatGPT PNG files.

Zero dependencies: Python 3.8+ standard library only.

ChatGPT can store the original prompt (and some metadata) as PNG text chunks
(`tEXt`, `zTXt`, `iTXt`) inside every PNG it produces or exports. This script
reads those chunks from local PNG files or folders and prints the prompt —
either as readable text or as JSON.

Examples:
    python3 chatgpt_png_prompt_reader.py image.png
    python3 chatgpt_png_prompt_reader.py ./chatgpt-images --recursive
    python3 chatgpt_png_prompt_reader.py ./chatgpt-images --recursive --json > prompts.json
    python3 chatgpt_png_prompt_reader.py image.png --metadata
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
import zlib
from pathlib import Path

__version__ = "1.0.0"

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
TEXT_CHUNKS = ("tEXt", "zTXt", "iTXt")

# Key names ChatGPT (and exporters that follow its convention) commonly use.
# Matched case-insensitively, in this order — same order as the web viewer.
PROMPT_KEYS = [
    "Prompt",
    "prompt",
    "ChatGPT Prompt",
    "GPT Image Metadata",
    "Description",
    "description",
    "Comment",
    "parameters",
]
# These keys hold JSON (or JSON-ish text), so the prompt is taken from the
# `prompt` field inside instead of the raw value.
JSON_PROMPT_KEYS = {"GPT Image Metadata", "parameters"}


class PngError(ValueError):
    """Raised when a file is not a readable PNG."""


def _read_chunks(data: bytes):
    """Yield (chunk_type, payload) for each chunk in a PNG byte string."""
    if len(data) < 8 or data[:8] != PNG_SIGNATURE:
        raise PngError("not a PNG file")
    offset = 8
    total = len(data)
    while offset + 8 <= total:
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        chunk_type = data[offset + 4 : offset + 8].decode("latin-1")
        start = offset + 8
        end = start + length
        if end + 4 > total:
            raise PngError("truncated chunk: %s" % chunk_type)
        yield chunk_type, data[start:end]
        offset = end + 4
        if chunk_type == "IEND":
            break


def _split_nul(buf: bytes):
    """Split a buffer on the first NUL byte -> (before, after)."""
    idx = buf.find(b"\x00")
    if idx < 0:
        return buf, b""
    return buf[:idx], buf[idx + 1 :]


def _decode_text_chunk(chunk_type: str, payload: bytes):
    """Decode one text chunk -> (keyword, text) or None when malformed."""
    try:
        if chunk_type == "tEXt":
            key_b, val_b = _split_nul(payload)
            return key_b.decode("latin-1"), val_b.decode("latin-1")
        if chunk_type == "zTXt":
            key_b, rest = _split_nul(payload)
            if len(rest) < 1:
                return None
            # rest[0] is the compression method; 0 (zlib) is the only one defined.
            val_b = zlib.decompress(rest[1:])
            return key_b.decode("latin-1"), val_b.decode("latin-1")
        if chunk_type == "iTXt":
            key_b, rest = _split_nul(payload)
            if len(rest) < 2:
                return None
            comp_flag = rest[0]
            # rest[1] is the compression method (must be 0).
            rest = rest[2:]
            _language, rest = _split_nul(rest)
            _translated, text_b = _split_nul(rest)
            if comp_flag == 1:
                text_b = zlib.decompress(text_b)
            return key_b.decode("latin-1"), text_b.decode("utf-8", errors="replace")
    except (zlib.error, ValueError, IndexError):
        return None
    return None


def _extract_json_prompt(value: str) -> str:
    """Pull `prompt` out of a JSON / JSON-ish metadata blob."""
    try:
        obj = json.loads(value)
        if isinstance(obj, dict):
            prompt = obj.get("prompt") or obj.get("Prompt")
            if not prompt and isinstance(obj.get("parameters"), dict):
                prompt = obj["parameters"].get("prompt")
            if isinstance(prompt, str) and prompt.strip():
                return prompt.strip()
    except (ValueError, TypeError):
        pass
    match = re.search(r'"prompt"\s*:\s*"((?:[^"\\]|\\.)*)"', value, re.IGNORECASE)
    if match:
        try:
            return json.loads('"' + match.group(1) + '"')
        except ValueError:
            return match.group(1)
    return ""


def extract_prompt(metadata):
    """Find the prompt among decoded text chunks -> (prompt, source)."""
    for wanted in PROMPT_KEYS:
        for item in metadata:
            if item["key"].lower() != wanted.lower():
                continue
            value = item["value"].strip()
            if not value:
                continue
            if wanted in JSON_PROMPT_KEYS:
                extracted = _extract_json_prompt(value)
                if extracted:
                    return extracted, "%s:%s" % (item["kind"], item["key"])
                continue
            if len(value) >= 2:
                return value, "%s:%s" % (item["kind"], item["key"])
    return "", ""


def read_png(path) -> dict:
    """Read a PNG file and return its text metadata and prompt."""
    path = Path(path)
    data = path.read_bytes()
    width = height = None
    chunk_count = 0
    metadata = []
    for chunk_type, payload in _read_chunks(data):
        chunk_count += 1
        if chunk_type == "IHDR" and len(payload) >= 8:
            width, height = struct.unpack(">II", payload[:8])
        elif chunk_type in TEXT_CHUNKS:
            decoded = _decode_text_chunk(chunk_type, payload)
            if decoded is not None:
                key, value = decoded
                metadata.append({"key": key, "value": value, "kind": chunk_type})
    prompt, source = extract_prompt(metadata)
    return {
        "file": str(path),
        "width": width,
        "height": height,
        "chunks": chunk_count,
        "prompt": prompt,
        "promptSource": source,
        "metadata": metadata,
    }


def collect_png_files(paths, recursive: bool = False):
    """Expand files/folders into a sorted list of PNG paths."""
    found = []
    seen = set()
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            pattern = "**/*.png" if recursive else "*.png"
            candidates = sorted(
                q for q in p.glob(pattern) if q.is_file()
            ) + sorted(
                q for q in p.glob(pattern.replace("*.png", "*.PNG")) if q.is_file()
            )
        elif p.is_file():
            candidates = [p]
        else:
            raise FileNotFoundError("No such file or folder: %s" % raw)
        for q in candidates:
            key = str(q.resolve())
            if key in seen:
                continue
            seen.add(key)
            found.append(q)
    return found


def _print_result(result: dict, show_metadata: bool) -> None:
    dims = ""
    if result["width"] and result["height"]:
        dims = " (%dx%d)" % (result["width"], result["height"])
    print("%s%s" % (result["file"], dims))
    if result["prompt"]:
        print("  prompt [%s]:" % result["promptSource"])
        for line in result["prompt"].splitlines() or [""]:
            print("    " + line)
    else:
        print("  (no prompt metadata found)")
    if show_metadata and result["metadata"]:
        print("  metadata:")
        for item in result["metadata"]:
            value = item["value"].replace("\n", " ")
            if len(value) > 300:
                value = value[:300] + "…"
            print("    - %s (%s): %s" % (item["key"], item["kind"], value))
    print()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Read the prompt and text metadata ChatGPT embeds in PNG files."
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="PNG files or folders (folders are scanned for *.png)",
    )
    parser.add_argument(
        "-r",
        "--recursive",
        action="store_true",
        help="scan folders recursively",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="print results as a JSON array",
    )
    parser.add_argument(
        "--metadata",
        action="store_true",
        help="also show every text metadata chunk",
    )
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    try:
        files = collect_png_files(args.paths, recursive=args.recursive)
    except FileNotFoundError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2

    if not files:
        print("No PNG files found.", file=sys.stderr)
        return 1

    results = []
    errors = []
    for path in files:
        try:
            results.append(read_png(path))
        except (PngError, OSError) as exc:
            errors.append({"file": str(path), "error": str(exc)})

    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        for result in results:
            _print_result(result, args.metadata)
        with_prompt = sum(1 for r in results if r["prompt"])
        print("%d PNG file(s) · %d prompt(s) found" % (len(results), with_prompt))

    for item in errors:
        print("error: %s: %s" % (item["file"], item["error"]), file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
