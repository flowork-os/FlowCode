import { useEffect, useMemo, useState } from 'react';
import { Code2, FileCode2, Play, Search } from 'lucide-react';
import type { RepoFileEntry, RunExampleResult } from '../types';

interface ExamplesViewProps {
  files: RepoFileEntry[];
}

type RunMode = 'run' | 'check' | 'disasm' | 'info' | 'fmt';
const MODES: { id: RunMode; label: string }[] = [
  { id: 'run', label: 'run' },
  { id: 'check', label: 'check' },
  { id: 'disasm', label: 'disasm' },
  { id: 'info', label: 'info' },
  { id: 'fmt', label: 'fmt' },
];

const DEFAULT_SCRATCH = `use io

@greet name:string
    "Halo, $name!" -> io.show

@main
    "FlowCode" -> greet
`;

export function ExamplesView({ files }: ExamplesViewProps) {
  const examples = useMemo(
    () => files.filter((f) => f.category === 'examples' && f.ext === '.flow'),
    [files],
  );
  const [tab, setTab] = useState<'examples' | 'scratch'>('examples');
  const [query, setQuery] = useState('');
  const [selectedPath, setSelectedPath] = useState('examples/phase3/01-enum-match.flow');
  const [source, setSource] = useState('');
  const [scratchCode, setScratchCode] = useState(DEFAULT_SCRATCH);
  const [loadingSource, setLoadingSource] = useState(false);
  const [mode, setMode] = useState<RunMode>('run');
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState<RunExampleResult | null>(null);
  const [runError, setRunError] = useState<string | null>(null);

  const filteredExamples = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return examples;
    return examples.filter((e) => e.path.toLowerCase().includes(q));
  }, [examples, query]);

  const activePath = filteredExamples.some((e) => e.path === selectedPath)
    ? selectedPath
    : filteredExamples[0]?.path || selectedPath;

  useEffect(() => {
    if (tab !== 'examples' || !activePath) return;
    let cancelled = false;
    setLoadingSource(true);
    setRunResult(null);
    setRunError(null);
    fetch(`/api/file?path=${encodeURIComponent(activePath)}`)
      .then((r) => r.json())
      .then((data) => {
        if (!cancelled) {
          setSource(data.error ? `Unable to load: ${data.error}` : data.content || '');
        }
      })
      .catch(() => {
        if (!cancelled) setSource('Failed to load example source.');
      })
      .finally(() => {
        if (!cancelled) setLoadingSource(false);
      });
    return () => {
      cancelled = true;
    };
  }, [activePath, tab]);

  async function handleRun() {
    setRunning(true);
    setRunError(null);
    try {
      const endpoint = tab === 'scratch' ? '/api/run-scratch' : '/api/run-example';
      const body = tab === 'scratch' ? { code: scratchCode, mode } : { path: activePath, mode };
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const data = await res.json();
      if (!res.ok) {
        setRunError(data.error || 'Execution failed');
        return;
      }
      setRunResult(data);
    } catch {
      setRunError('Network error while executing FlowCode command.');
    } finally {
      setRunning(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Examples &amp; Playground</h1>
          <p className="text-sm text-slate-600 mt-1">
            Run, type-check, format, or disassemble <span className="font-mono text-slate-800">.flow</span> programs using the native{' '}
            <span className="font-mono text-slate-800">bin/flow*</span> toolchain.
          </p>
        </div>

        <div className="flex items-center gap-1 p-1 bg-slate-100 rounded-md w-fit shrink-0" role="tablist" aria-label="Editor mode">
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'examples'}
            onClick={() => {
              setTab('examples');
              setRunResult(null);
              setRunError(null);
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded transition-colors cursor-pointer whitespace-nowrap ${
              tab === 'examples' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <FileCode2 className="w-3.5 h-3.5" />
            Repo Examples ({examples.length})
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === 'scratch'}
            onClick={() => {
              setTab('scratch');
              setRunResult(null);
              setRunError(null);
            }}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded transition-colors cursor-pointer whitespace-nowrap ${
              tab === 'scratch' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Code2 className="w-3.5 h-3.5" />
            Scratch Playground
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {tab === 'examples' && (
          <div className="lg:col-span-4 border border-slate-200 bg-white rounded-lg overflow-hidden">
            <div className="p-3 border-b border-slate-200">
              <label className="relative block">
                <span className="sr-only">Filter examples</span>
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter .flow examples..."
                  className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-700/20 focus:border-orange-700"
                />
              </label>
            </div>
            <div className="max-h-[540px] overflow-y-auto divide-y divide-slate-100">
              {filteredExamples.length === 0 ? (
                <div className="p-4 text-xs text-slate-500">No matching examples.</div>
              ) : (
                filteredExamples.map((ex) => {
                  const isSelected = ex.path === activePath;
                  const shortPath = ex.path.replace(/^examples\//, '');
                  return (
                    <button
                      key={ex.path}
                      type="button"
                      onClick={() => setSelectedPath(ex.path)}
                      className={`w-full text-left px-4 py-2 text-xs font-mono transition-colors cursor-pointer truncate ${
                        isSelected ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {shortPath}
                    </button>
                  );
                })
              )}
            </div>
          </div>
        )}

        <div className={`${tab === 'examples' ? 'lg:col-span-8' : 'lg:col-span-12'} space-y-4`}>
          <div className="border border-slate-200 bg-white rounded-lg overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 border-b border-slate-200">
              <div className="text-xs font-mono text-slate-800 truncate min-w-0">
                {tab === 'scratch' ? 'scratch.flow (editable)' : activePath}
              </div>
              <div className="flex flex-wrap items-center gap-2 shrink-0">
                <div className="flex items-center gap-0.5 p-0.5 bg-slate-100 rounded-md" role="group" aria-label="Execution mode">
                  {MODES.map((m) => (
                    <button
                      key={m.id}
                      type="button"
                      aria-pressed={mode === m.id}
                      onClick={() => setMode(m.id)}
                      className={`px-2.5 py-1 text-xs font-mono rounded transition-colors whitespace-nowrap cursor-pointer ${
                        mode === m.id ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                      }`}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={() => void handleRun()}
                  disabled={running}
                  className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium rounded-md bg-orange-700 text-white hover:bg-orange-800 disabled:opacity-50 transition-colors whitespace-nowrap cursor-pointer"
                >
                  <Play className="w-3.5 h-3.5" />
                  {running ? 'Running...' : 'Execute'}
                </button>
              </div>
            </div>

            {tab === 'scratch' ? (
              <label className="block">
                <span className="sr-only">FlowCode source editor</span>
                <textarea
                  value={scratchCode}
                  onChange={(e) => setScratchCode(e.target.value)}
                  spellCheck={false}
                  rows={14}
                  className="w-full p-4 bg-slate-900 text-slate-100 text-xs font-mono leading-relaxed focus:outline-none resize-y"
                />
              </label>
            ) : (
              <pre className="p-4 bg-slate-900 text-slate-100 text-xs overflow-x-auto leading-relaxed max-h-[340px]">
                {loadingSource ? 'Loading source...' : source}
              </pre>
            )}
          </div>

          {runError && (
            <div className="border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 rounded-lg">
              {runError}
            </div>
          )}

          {runResult && (
            <div className="border border-slate-200 bg-white rounded-lg overflow-hidden">
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5 border-b border-slate-200 text-xs font-mono">
                <span className="text-slate-800 truncate">{runResult.command}</span>
                <span className="text-slate-500 tabular-nums whitespace-nowrap">
                  Exit {runResult.exitCode} · {runResult.durationMs} ms
                </span>
              </div>
              {runResult.meta && Object.keys(runResult.meta).length > 0 && (
                <div className="px-4 py-2 border-b border-slate-100 bg-slate-50 flex flex-wrap gap-x-5 gap-y-1 text-xs font-mono tabular-nums text-slate-600">
                  {Object.entries(runResult.meta).map(([k, v]) => (
                    <span key={k}>
                      <span className="text-slate-400">{k}:</span> {v}
                    </span>
                  ))}
                </div>
              )}
              <pre className="p-4 bg-slate-950 text-slate-100 text-xs overflow-x-auto leading-relaxed max-h-[300px]">
                {runResult.stdout || '(no stdout)'}
              </pre>
              {runResult.stderr.trim() && (
                <pre className="p-4 border-t border-slate-200 bg-red-50 text-red-800 text-xs overflow-x-auto leading-relaxed max-h-[180px]">
                  {runResult.stderr}
                </pre>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
