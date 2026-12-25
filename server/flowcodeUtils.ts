import fs from 'node:fs';
import path from 'node:path';

export const IGNORED_DIRS = new Set(['.git', 'dist', 'target', 'node_modules', '__pycache__', '.playwright-cli']);
export const PRIVATE_EXTENSIONS = new Set(['.der', '.key', '.p12', '.pfx', '.pem']);
export const BINARY_EXTENSIONS = new Set(['.wasm', '.flowc', '.o', '.a', '.so', '.bin', '.elf', '.png', '.jpg', '.jpeg', '.gif', '.pdf']);

export interface RepoFileEntry {
  path: string;
  size: number;
  category: string;
  ext: string;
  isBinary: boolean;
}

export interface Sha256Entry {
  file: string;
  expectedHash: string;
}

export interface RoadmapTask {
  section: string;
  checked: boolean;
  title: string;
  detail: string;
}

export interface RoadmapBatch {
  batch: string;
  entryIds: string;
  targetArea: string;
  prerequisite: string;
}

export interface RoadmapEntry {
  status: 'PARTIAL' | 'DEFERRED';
  id: string;
  description: string;
}

export interface ParsedRoadmap {
  tasks: RoadmapTask[];
  batches: RoadmapBatch[];
  entries: RoadmapEntry[];
  partialCount: number;
  deferredCount: number;
}

export interface GitCommit {
  hash: string;
  subject: string;
  date: string;
  author: string;
}

export function isPrivateSegment(segment: string): boolean {
  const name = segment.toLowerCase();
  return (
    name.startsWith('.env') ||
    name === 'uploader.env' ||
    name === '.ssh' ||
    name === '.aws' ||
    name === 'id_rsa' ||
    name === 'id_ed25519' ||
    name === 'credentials.json' ||
    PRIVATE_EXTENSIONS.has(path.extname(name))
  );
}

export function isBinaryPath(relPath: string): boolean {
  const normalized = relPath.replace(/\\/g, '/');
  if (normalized.startsWith('bin/') && normalized !== 'bin/SHA256SUMS') {
    return true;
  }
  const ext = path.extname(normalized).toLowerCase();
  return BINARY_EXTENSIONS.has(ext);
}

export function safeResolveRepoPath(rootDir: string, relativePath: string): string | null {
  if (!relativePath || typeof relativePath !== 'string') return null;
  const cleaned = relativePath.replace(/^\/+/, '');
  if (!cleaned || cleaned.includes('\0')) return null;
  const segments = cleaned.split(/[\\/]+/);
  if (
    segments.some(
      (segment) =>
        !segment ||
        segment === '..' ||
        segment === '.' ||
        IGNORED_DIRS.has(segment) ||
        isPrivateSegment(segment),
    )
  ) {
    return null;
  }
  const rootReal = fs.realpathSync(rootDir);
  const resolved = path.resolve(rootReal, cleaned);
  if (!resolved.startsWith(rootReal + path.sep)) {
    return null;
  }
  if (!fs.existsSync(resolved)) return null;
  try {
    const canonical = fs.realpathSync(resolved);
    return canonical.startsWith(rootReal + path.sep) ? canonical : null;
  } catch {
    return null;
  }
}

export function collectRepoFiles(rootDir: string, dir = rootDir, entries: RepoFileEntry[] = []): RepoFileEntry[] {
  let items: fs.Dirent[];
  try {
    items = fs.readdirSync(dir, { withFileTypes: true });
  } catch {
    return entries;
  }
  for (const item of items) {
    if (IGNORED_DIRS.has(item.name) || isPrivateSegment(item.name)) continue;
    // Skip symbolic links to prevent infinite recursion (e.g., FlowCode -> FlowCode)
    if (item.isSymbolicLink()) continue;
    const full = path.join(dir, item.name);
    if (item.isDirectory()) {
      collectRepoFiles(rootDir, full, entries);
    } else if (item.isFile()) {
      const rel = path.relative(rootDir, full).replace(/\\/g, '/');
      const top = rel.includes('/') ? rel.split('/')[0] : 'root';
      let size = 0;
      try {
        size = fs.statSync(full).size;
      } catch {
        size = 0;
      }
      entries.push({
        path: rel,
        size,
        category: top,
        ext: path.extname(item.name).toLowerCase(),
        isBinary: isBinaryPath(rel),
      });
    }
  }
  return entries.sort((a, b) => a.path.localeCompare(b.path));
}

export function parseSha256Sums(content: string): Sha256Entry[] {
  const results: Sha256Entry[] = [];
  for (const line of content.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const match = trimmed.match(/^([0-9a-fA-F]{64})\s+\*?(.+)$/);
    if (match) {
      results.push({
        expectedHash: match[1].toLowerCase(),
        file: match[2].trim(),
      });
    }
  }
  return results;
}

export function parseFlowCheckOutput(stdout: string): { ok: boolean; bytecodeBytes: number | null } {
  const match = stdout.match(/:\s*ok\s*\((\d+)\s+bytes\s+bytecode\)/i);
  if (match) {
    return { ok: true, bytecodeBytes: Number.parseInt(match[1], 10) };
  }
  return { ok: /\bok\b/i.test(stdout), bytecodeBytes: null };
}

export function parseFlowDebugInfo(stdout: string): Record<string, string> {
  const info: Record<string, string> = {};
  for (const line of stdout.split(/\r?\n/)) {
    const idx = line.indexOf(':');
    if (idx <= 0) continue;
    const key = line.slice(0, idx).trim();
    const val = line.slice(idx + 1).trim();
    if (key && val) {
      info[key] = val;
    }
  }
  return info;
}

export function buildCategoryCounts(files: RepoFileEntry[]): Record<string, number> {
  return {
    total: files.length,
    flowExamples: files.filter((f) => f.category === 'examples' && f.ext === '.flow').length,
    compilerFc: files.filter((f) => f.category === 'compiler_fc').length,
    docs: files.filter((f) => f.category === 'doc').length,
    binaries: files.filter((f) => f.category === 'bin' && f.isBinary).length,
    scripts: files.filter((f) => f.category === 'scripts').length,
  };
}

export function parseGitLogLines(stdout: string): GitCommit[] {
  const commits: GitCommit[] = [];
  for (const line of stdout.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed) continue;
    const [hash = '', subject = '', date = '', author = ''] = trimmed.split('|');
    if (hash && subject) {
      commits.push({ hash, subject, date, author });
    }
  }
  return commits;
}

function stripMdCode(text: string): string {
  return text.replace(/`([^`]+)`/g, '$1').replace(/\*\*([^*]+)\*\*/g, '$1').replace(/\*([^*]+)\*/g, '$1').trim();
}

export function parseRoadmapMarkdown(content: string): ParsedRoadmap {
  const tasks: RoadmapTask[] = [];
  const batches: RoadmapBatch[] = [];
  const entries: RoadmapEntry[] = [];
  let currentSection = '';
  let inBatchTable = false;

  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (line.startsWith('## ')) {
      currentSection = stripMdCode(line.slice(3));
      inBatchTable = false;
      continue;
    }
    if (line.startsWith('### Mandatory Execution Order')) {
      inBatchTable = true;
      continue;
    }
    if (inBatchTable && line.startsWith('|') && !line.startsWith('|---') && !line.startsWith('| Batch')) {
      const cols = line
        .split('|')
        .slice(1, -1)
        .map((c) => stripMdCode(c));
      if (cols.length >= 4) {
        batches.push({
          batch: cols[0],
          entryIds: cols[1],
          targetArea: cols[2],
          prerequisite: cols[3],
        });
      }
      continue;
    }

    const entryMatch = line.match(/^-\s*\[([ xX])\]\s*`(PARTIAL|DEFERRED)`\s*(\d+)\s*[—–-]\s*(.+)$/);
    if (entryMatch) {
      entries.push({
        status: entryMatch[2] as 'PARTIAL' | 'DEFERRED',
        id: entryMatch[3],
        description: stripMdCode(entryMatch[4]),
      });
      continue;
    }

    const taskMatch = line.match(/^-\s*\[([ xX])\]\s*\*\*([^*]+)\*\*:?\s*(.*)$/);
    if (taskMatch) {
      tasks.push({
        section: currentSection,
        checked: taskMatch[1].toLowerCase() === 'x',
        title: stripMdCode(taskMatch[2]).replace(/:$/, ''),
        detail: stripMdCode(taskMatch[3]),
      });
    }
  }

  return {
    tasks,
    batches,
    entries,
    partialCount: entries.filter((e) => e.status === 'PARTIAL').length,
    deferredCount: entries.filter((e) => e.status === 'DEFERRED').length,
  };
}
