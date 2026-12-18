#!/usr/bin/env python3
"""Tests for chatgpt_png_prompt_reader (stdlib unittest, no dependencies)."""
import json
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import chatgpt_png_prompt_reader as reader  # noqa: E402


def chunk(chunk_type: bytes, payload: bytes) -> bytes:
    body = chunk_type + payload
    return struct.pack(">I", len(payload)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def make_png(*extra_chunks: bytes) -> bytes:
    """Build a minimal 1x1 RGB PNG with the given extra chunks before IDAT."""
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\xff\x00\x00")
    return (
        reader.PNG_SIGNATURE
        + chunk(b"IHDR", ihdr)
        + b"".join(extra_chunks)
        + chunk(b"IDAT", idat)
        + chunk(b"IEND", b"")
    )


def itxt(keyword: str, text: str, compressed: bool = False) -> bytes:
    raw = text.encode("utf-8")
    if compressed:
        raw = zlib.compress(raw)
    payload = keyword.encode("latin-1") + b"\x00" + bytes([1 if compressed else 0, 0]) + b"\x00\x00" + raw
    return chunk(b"iTXt", payload)


def text(keyword: str, text_value: str) -> bytes:
    return chunk(b"tEXt", keyword.encode("latin-1") + b"\x00" + text_value.encode("latin-1"))


def ztxt(keyword: str, text_value: str) -> bytes:
    payload = keyword.encode("latin-1") + b"\x00\x00" + zlib.compress(text_value.encode("latin-1"))
    return chunk(b"zTXt", payload)


class ReaderTest(unittest.TestCase):
    def test_reads_itxt_prompt(self):
        png = make_png(
            itxt("prompt", "A cozy reading nook beside a rainy window"),
            text("Software", "ChatGPT Image Generator"),
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.png"
            path.write_bytes(png)
            result = reader.read_png(path)
        self.assertEqual(result["prompt"], "A cozy reading nook beside a rainy window")
        self.assertEqual(result["promptSource"], "iTXt:prompt")
        self.assertEqual((result["width"], result["height"]), (1, 1))
        keys = {m["key"]: m["value"] for m in result["metadata"]}
        self.assertEqual(keys["Software"], "ChatGPT Image Generator")

    def test_reads_compressed_itxt(self):
        png = make_png(itxt("Prompt", "압축된 프롬프트 ✓", compressed=True))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "b.png"
            path.write_bytes(png)
            result = reader.read_png(path)
        self.assertEqual(result["prompt"], "압축된 프롬프트 ✓")
        self.assertEqual(result["promptSource"], "iTXt:Prompt")

    def test_reads_text_and_ztxt(self):
        png_t = make_png(text("Description", "watercolor lighthouse at dusk"))
        png_z = make_png(ztxt("Prompt", "zlib compressed prompt text"))
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp) / "t.png"
            t.write_bytes(png_t)
            z = Path(tmp) / "z.png"
            z.write_bytes(png_z)
            self.assertEqual(reader.read_png(t)["prompt"], "watercolor lighthouse at dusk")
            self.assertEqual(reader.read_png(z)["prompt"], "zlib compressed prompt text")

    def test_json_metadata_prompt_field(self):
        meta = json.dumps({"prompt": "isometric pixel castle", "model": "gpt-image-1"})
        png = make_png(itxt("GPT Image Metadata", meta))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.png"
            path.write_bytes(png)
            result = reader.read_png(path)
        self.assertEqual(result["prompt"], "isometric pixel castle")
        self.assertEqual(result["promptSource"], "iTXt:GPT Image Metadata")

    def test_no_prompt_metadata(self):
        png = make_png(text("Software", "Adobe Photoshop"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.png"
            path.write_bytes(png)
            result = reader.read_png(path)
        self.assertEqual(result["prompt"], "")
        self.assertEqual(result["promptSource"], "")

    def test_rejects_non_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "not.png"
            path.write_bytes(b"hello world")
            with self.assertRaises(reader.PngError):
                reader.read_png(path)

    def test_cli_json_and_recursive(self):
        png = make_png(itxt("prompt", "a prompt from the CLI test"))
        with tempfile.TemporaryDirectory() as tmp:
            sub = Path(tmp) / "nested"
            sub.mkdir()
            (sub / "one.png").write_bytes(png)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "chatgpt_png_prompt_reader.py"), tmp, "-r", "--json"],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(proc.stdout)
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]["prompt"], "a prompt from the CLI test")

    def test_cli_text_output(self):
        png = make_png(itxt("prompt", "hello prompt"), text("Software", "ChatGPT"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.png"
            path.write_bytes(png)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "chatgpt_png_prompt_reader.py"), str(path), "--metadata"],
                capture_output=True,
                text=True,
                check=True,
            )
        self.assertIn("hello prompt", proc.stdout)
        self.assertIn("iTXt:prompt", proc.stdout)
        self.assertIn("Software (tEXt): ChatGPT", proc.stdout)


if __name__ == "__main__":
    unittest.main()
