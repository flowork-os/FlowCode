import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {
  buildCategoryCounts,
  isBinaryPath,
  isPrivateSegment,
  parseFlowCheckOutput,
  parseFlowDebugInfo,
  parseGitLogLines,
  parseRoadmapMarkdown,
  parseSha256Sums,
  safeResolveRepoPath,
} from './flowcodeUtils';

test('parseSha256Sums parses standard checksum entries and ignores blank lines', () => {
  const sample = `
2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3  bin/flow
d26e76ec1ab43c11efda3108434d8678d7666f84509f8af6f16d79df4cd4927b *bin/flowc
not-a-valid-line
`;
  const parsed = parseSha256Sums(sample);
  assert.equal(parsed.length, 2);
  assert.deepEqual(parsed[0], {
    file: 'bin/flow',
    expectedHash: '2f85256b37878a56ba9115fb6cec2878a0cf25b1e7d91d09d06f1333f4733fc3',
  });
  assert.equal(parsed[1].file, 'bin/flowc');
});

test('parseFlowCheckOutput extracts bytecode size', () => {
  assert.deepEqual(parseFlowCheckOutput('examples/phase3/01-enum-match.flow: ok (1858 bytes bytecode)\n'), {
    ok: true,
    bytecodeBytes: 1858,
  });
  assert.deepEqual(parseFlowCheckOutput('runtime error: syntax error'), {
    ok: false,
    bytecodeBytes: null,
  });
});

test('parseFlowDebugInfo extracts key-value pairs cleanly', () => {
  const stdout = `format_version: 1\nabi_version: 1\nopcodes: 6\nchecksum: ok\n`;
  assert.deepEqual(parseFlowDebugInfo(stdout), {
    format_version: '1',
    abi_version: '1',
    opcodes: '6',
    checksum: 'ok',
  });
});

test('isBinaryPath distinguishes ELF binaries from SHA256SUMS and source files', () => {
  assert.equal(isBinaryPath('bin/flow'), true);
  assert.equal(isBinaryPath('bin/flowc'), true);
  assert.equal(isBinaryPath('bin/SHA256SUMS'), false);
  assert.equal(isBinaryPath('examples/phase1/01-hello.flow'), false);
  assert.equal(isBinaryPath('examples/wasm/mod.wasm'), true);
});

test('isPrivateSegment blocks secrets and key files', () => {
  assert.equal(isPrivateSegment('.env'), true);
  assert.equal(isPrivateSegment('.env.local'), true);
  assert.equal(isPrivateSegment('id_ed25519'), true);
  assert.equal(isPrivateSegment('server.pem'), true);
  assert.equal(isPrivateSegment('README.md'), false);
});

test('safeResolveRepoPath rejects traversal and resolves valid files inside FlowCode/', () => {
  const repoRoot = path.resolve(process.cwd(), 'FlowCode');
  assert.equal(safeResolveRepoPath(repoRoot, '../server.ts'), null);
  assert.equal(safeResolveRepoPath(repoRoot, '../package.json'), null);
  assert.equal(safeResolveRepoPath(repoRoot, '.git/HEAD'), null);
  const readme = safeResolveRepoPath(repoRoot, 'README.md');
  assert.ok(readme && readme.endsWith('/FlowCode/README.md'));
});

test('buildCategoryCounts aggregates repository categories accurately', () => {
  const counts = buildCategoryCounts([
    { path: 'README.md', size: 100, category: 'root', ext: '.md', isBinary: false },
    { path: 'examples/phase1/01-hello.flow', size: 40, category: 'examples', ext: '.flow', isBinary: false },
    { path: 'compiler_fc/flowc.flow', size: 900, category: 'compiler_fc', ext: '.flow', isBinary: false },
    { path: 'doc/ROADMAP.md', size: 300, category: 'doc', ext: '.md', isBinary: false },
    { path: 'bin/flow', size: 17000, category: 'bin', ext: '', isBinary: true },
    { path: 'bin/SHA256SUMS', size: 700, category: 'bin', ext: '', isBinary: false },
    { path: 'scripts/verify.sh', size: 200, category: 'scripts', ext: '.sh', isBinary: false },
  ]);
  assert.deepEqual(counts, {
    total: 7,
    flowExamples: 1,
    compilerFc: 1,
    docs: 1,
    binaries: 1,
    scripts: 1,
  });
});

test('parseGitLogLines parses pipe-separated git log rows', () => {
  const log = `ab24d8a|feat(closures): add named fallback|2026-12-24|flowork\na87b8ee|fix(vm): map callback|2026-12-23|flowork\n`;
  const parsed = parseGitLogLines(log);
  assert.equal(parsed.length, 2);
  assert.deepEqual(parsed[0], {
    hash: 'ab24d8a',
    subject: 'feat(closures): add named fallback',
    date: '2026-12-24',
    author: 'flowork',
  });
});

test('parseRoadmapMarkdown parses tasks, execution batches, and inventory entries', () => {
  const sample = `
## Phase 5 — Hardening
- [ ] **Step 5.3 — Fuzzing:** publish fix.
## 28 Open Inventory Entries
### Mandatory Execution Order & File Mapping
| Batch | Entry IDs | Target Area | Implementation Prerequisite |
|---|---|---|---|
| **B4 — Language Core v2+** | \`025\` | Closures | Keep v1 backward-compatible |
- [ ] \`PARTIAL\` 025 — Complete closure support.
- [ ] \`DEFERRED\` 026 — Take references inside pattern matching.
`;
  const parsed = parseRoadmapMarkdown(sample);
  assert.equal(parsed.tasks.length, 1);
  assert.equal(parsed.tasks[0].title, 'Step 5.3 — Fuzzing');
  assert.equal(parsed.batches.length, 1);
  assert.equal(parsed.batches[0].batch, 'B4 — Language Core v2+');
  assert.equal(parsed.entries.length, 2);
  assert.equal(parsed.partialCount, 1);
  assert.equal(parsed.deferredCount, 1);
});
