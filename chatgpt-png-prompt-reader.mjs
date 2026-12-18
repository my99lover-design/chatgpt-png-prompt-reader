#!/usr/bin/env node
// chatgpt-png-prompt-reader — read the prompt hidden inside ChatGPT PNG files.
//
// Zero dependencies: Node.js 18+ (built-in fs / path / zlib only).
//
// ChatGPT can store the original prompt (and some metadata) as PNG text chunks
// (`tEXt`, `zTXt`, `iTXt`) inside every PNG it produces or exports. This script
// reads those chunks from local PNG files or folders and prints the prompt —
// either as readable text or as JSON.
//
//   node chatgpt-png-prompt-reader.mjs image.png
//   node chatgpt-png-prompt-reader.mjs ./chatgpt-images --recursive
//   node chatgpt-png-prompt-reader.mjs ./chatgpt-images -r --json > prompts.json
//   node chatgpt-png-prompt-reader.mjs image.png --metadata

import { readFileSync, readdirSync, statSync } from 'node:fs';
import path from 'node:path';
import { inflateSync } from 'node:zlib';

const PNG_SIGNATURE = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
const TEXT_CHUNKS = new Set(['tEXt', 'zTXt', 'iTXt']);

const PROMPT_KEYS = [
  'Prompt', 'prompt', 'ChatGPT Prompt', 'GPT Image Metadata',
  'Description', 'description', 'Comment', 'parameters',
];
const JSON_PROMPT_KEYS = new Set(['GPT Image Metadata', 'parameters']);

function readChunks(data) {
  if (data.length < 8 || !data.subarray(0, 8).equals(PNG_SIGNATURE)) {
    throw new Error('not a PNG file');
  }
  const chunks = [];
  let offset = 8;
  while (offset + 8 <= data.length) {
    const length = data.readUInt32BE(offset);
    const type = data.subarray(offset + 4, offset + 8).toString('latin1');
    const start = offset + 8;
    const end = start + length;
    if (end + 4 > data.length) throw new Error(`truncated chunk: ${type}`);
    chunks.push({ type, payload: data.subarray(start, end) });
    offset = end + 4;
    if (type === 'IEND') break;
  }
  return chunks;
}

function splitNul(buf) {
  const idx = buf.indexOf(0);
  if (idx < 0) return [buf, Buffer.alloc(0)];
  return [buf.subarray(0, idx), buf.subarray(idx + 1)];
}

function decodeTextChunk(type, payload) {
  try {
    if (type === 'tEXt') {
      const [key, value] = splitNul(payload);
      return { key: key.toString('latin1'), value: value.toString('latin1') };
    }
    if (type === 'zTXt') {
      const [key, rest] = splitNul(payload);
      if (rest.length < 1) return null;
      // rest[0] is the compression method; 0 (zlib) is the only one defined.
      return { key: key.toString('latin1'), value: inflateSync(rest.subarray(1)).toString('latin1') };
    }
    if (type === 'iTXt') {
      const [key, rest] = splitNul(payload);
      if (rest.length < 2) return null;
      const compFlag = rest[0];
      // rest[1] is the compression method (must be 0).
      let tail = rest.subarray(2);
      let _language;
      [_language, tail] = splitNul(tail);
      let _translated;
      [_translated, tail] = splitNul(tail);
      const text = compFlag === 1 ? inflateSync(tail) : tail;
      return { key: key.toString('latin1'), value: text.toString('utf8') };
    }
  } catch {
    return null;
  }
  return null;
}

function extractJsonPrompt(value) {
  try {
    const obj = JSON.parse(value);
    if (obj && typeof obj === 'object') {
      let prompt = obj.prompt || obj.Prompt;
      if (!prompt && obj.parameters && typeof obj.parameters === 'object') prompt = obj.parameters.prompt;
      if (typeof prompt === 'string' && prompt.trim()) return prompt.trim();
    }
  } catch { /* not JSON — try the loose pattern below */ }
  const m = /"prompt"\s*:\s*"((?:[^"\\]|\\.)*)"/i.exec(value);
  if (m) {
    try { return JSON.parse(`"${m[1]}"`); } catch { return m[1]; }
  }
  return '';
}

function extractPrompt(metadata) {
  for (const wanted of PROMPT_KEYS) {
    for (const item of metadata) {
      if (item.key.toLowerCase() !== wanted.toLowerCase()) continue;
      const value = item.value.trim();
      if (!value) continue;
      if (JSON_PROMPT_KEYS.has(wanted)) {
        const extracted = extractJsonPrompt(value);
        if (extracted) return { prompt: extracted, source: `${item.kind}:${item.key}` };
        continue;
      }
      if (value.length >= 2) return { prompt: value, source: `${item.kind}:${item.key}` };
    }
  }
  return { prompt: '', source: '' };
}

function readPng(file) {
  const data = readFileSync(file);
  let width = null;
  let height = null;
  let chunks = 0;
  const metadata = [];
  for (const { type, payload } of readChunks(data)) {
    chunks += 1;
    if (type === 'IHDR' && payload.length >= 8) {
      width = payload.readUInt32BE(0);
      height = payload.readUInt32BE(4);
    } else if (TEXT_CHUNKS.has(type)) {
      const decoded = decodeTextChunk(type, payload);
      if (decoded) metadata.push({ key: decoded.key, value: decoded.value, kind: type });
    }
  }
  const { prompt, source } = extractPrompt(metadata);
  return {
    file,
    width,
    height,
    chunks,
    prompt,
    promptSource: source,
    metadata,
  };
}

function collectPngFiles(paths, recursive) {
  const found = [];
  const seen = new Set();
  const add = (p) => {
    const abs = path.resolve(p);
    if (seen.has(abs)) return;
    seen.add(abs);
    found.push(p);
  };
  for (const raw of paths) {
    let stat;
    try { stat = statSync(raw); } catch { throw new Error(`No such file or folder: ${raw}`); }
    if (stat.isDirectory()) {
      for (const name of readdirSync(raw).sort()) {
        const full = path.join(raw, name);
        const child = statSync(full);
        if (child.isFile() && /\.png$/i.test(name)) add(full);
        else if (child.isDirectory() && recursive) {
          for (const nested of collectPngFiles([full], true)) add(nested);
        }
      }
    } else {
      add(raw);
    }
  }
  return found;
}

function printResult(result, showMetadata) {
  const dims = result.width && result.height ? ` (${result.width}x${result.height})` : '';
  console.log(`${result.file}${dims}`);
  if (result.prompt) {
    console.log(`  prompt [${result.promptSource}]:`);
    for (const line of result.prompt.split(/\r?\n/)) console.log(`    ${line}`);
  } else {
    console.log('  (no prompt metadata found)');
  }
  if (showMetadata && result.metadata.length) {
    console.log('  metadata:');
    for (const item of result.metadata) {
      let value = item.value.replace(/\n/g, ' ');
      if (value.length > 300) value = `${value.slice(0, 300)}…`;
      console.log(`    - ${item.key} (${item.kind}): ${value}`);
    }
  }
  console.log('');
}

function main() {
  const argv = process.argv.slice(2);
  const paths = [];
  let recursive = false;
  let asJson = false;
  let showMetadata = false;
  for (const arg of argv) {
    if (arg === '-h' || arg === '--help') {
      console.log('Usage: node chatgpt-png-prompt-reader.mjs <png-or-folder...> [-r] [--json] [--metadata]');
      return 0;
    }
    if (arg === '--version') { console.log('1.0.0'); return 0; }
    if (arg === '-r' || arg === '--recursive') recursive = true;
    else if (arg === '--json') asJson = true;
    else if (arg === '--metadata') showMetadata = true;
    else if (arg.startsWith('-')) { console.error(`error: unknown option ${arg}`); return 2; }
    else paths.push(arg);
  }
  if (!paths.length) {
    console.error('error: give at least one PNG file or folder (try --help)');
    return 2;
  }

  let files;
  try { files = collectPngFiles(paths, recursive); } catch (err) {
    console.error(`error: ${err.message}`);
    return 2;
  }
  if (!files.length) {
    console.error('No PNG files found.');
    return 1;
  }

  const results = [];
  const errors = [];
  for (const file of files) {
    try { results.push(readPng(file)); } catch (err) { errors.push({ file, error: err.message }); }
  }

  if (asJson) {
    console.log(JSON.stringify(results, null, 2));
  } else {
    for (const result of results) printResult(result, showMetadata);
    const withPrompt = results.filter((r) => r.prompt).length;
    console.log(`${results.length} PNG file(s) · ${withPrompt} prompt(s) found`);
  }
  for (const item of errors) console.error(`error: ${item.file}: ${item.error}`);
  return 0;
}

process.exitCode = main();
