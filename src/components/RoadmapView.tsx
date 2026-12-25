import { useMemo, useState } from 'react';
import { CheckCircle2, Play, Search, XCircle } from 'lucide-react';
import type { RoadmapResponse } from '../types';

interface RoadmapViewProps {
  data: RoadmapResponse | null;
  error: string | null;
}

interface FfiCheckResult {
  command?: string;
  exitCode: number;
  durationMs: number;
  stdout: string;
  stderr: string;
}

export function RoadmapView({ data, error }: RoadmapViewProps) {
  const [statusFilter, setStatusFilter] = useState<'ALL' | 'PARTIAL' | 'DEFERRED'>('ALL');
  const [query, setQuery] = useState('');
  const [ffiRunning, setFfiRunning] = useState(false);
  const [ffiResult, setFfiResult] = useState<FfiCheckResult | null>(null);

  const filteredEntries = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return data.entries.filter((entry) => {
      const matchStatus = statusFilter === 'ALL' || entry.status === statusFilter;
      const matchQuery = !q || entry.id.includes(q) || entry.description.toLowerCase().includes(q);
      return matchStatus && matchQuery;
    });
  }, [data, statusFilter, query]);

  async function runFfiCheck() {
    setFfiRunning(true);
    try {
      const res = await fetch('/api/check-ffi', { method: 'POST' });
      const json = await res.json();
      setFfiResult(json);
    } catch {
      setFfiResult({ exitCode: 1, durationMs: 0, stdout: '', stderr: 'Network error running FFI ASan check.' });
    } finally {
      setFfiRunning(false);
    }
  }

  if (error) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Roadmap &amp; Environment</h1>
        <div className="border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 rounded-md">{error}</div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Roadmap &amp; Environment</h1>
        <div className="p-6 border border-slate-200 bg-white rounded-lg text-xs text-slate-500">
          Loading <span className="font-mono">FlowCode/doc/ROADMAP.md</span> and probing toolchain environment...
        </div>
      </div>
    );
  }

  const readyRequired = data.environment.filter((t) => t.required && t.installed).length;
  const totalRequired = data.environment.filter((t) => t.required).length;

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Roadmap &amp; Environment</h1>
          <p className="text-sm text-slate-600 mt-1">
            Parsed live from <span className="font-mono text-slate-800">{data.roadmapPath}</span> with container preparation checks.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void runFfiCheck()}
          disabled={ffiRunning}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border border-slate-900 bg-slate-900 text-white hover:bg-slate-800 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
        >
          <Play className="w-3.5 h-3.5" />
          {ffiRunning ? 'Running FFI ASan...' : 'Run FFI ASan Test'}
        </button>
      </div>

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4" aria-label="Roadmap summary">
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Required Tools Ready</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {readyRequired}/{totalRequired}
          </div>
          <div className="mt-1 text-xs text-slate-500">Ready for roadmap work</div>
        </div>
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Open Phase Steps</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">{data.tasks.length}</div>
          <div className="mt-1 text-xs text-slate-500">Phase 5 &amp; Phase 8</div>
        </div>
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Partial Entries</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-orange-700">{data.partialCount}</div>
          <div className="mt-1 text-xs text-slate-500">Start next (#025)</div>
        </div>
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Deferred Entries</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">{data.deferredCount}</div>
          <div className="mt-1 text-xs text-slate-500">Batches B6–B8</div>
        </div>
      </section>

      {ffiResult && (
        <section className="border border-slate-200 bg-white rounded-lg overflow-hidden">
          <div className="px-5 py-2.5 border-b border-slate-200 flex items-center justify-between text-xs font-mono">
            <span className="text-slate-800 truncate">{ffiResult.command || 'FFI ASan Test'}</span>
            <span className="text-slate-500 tabular-nums shrink-0">
              Exit {ffiResult.exitCode} · {ffiResult.durationMs} ms
            </span>
          </div>
          <pre className="p-4 bg-slate-950 text-slate-100 text-xs overflow-x-auto leading-relaxed">
            {ffiResult.stdout || ffiResult.stderr || '(no output)'}
          </pre>
        </section>
      )}

      <section className="border border-slate-200 bg-white rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200">
          <h2 className="text-sm font-semibold text-slate-900">Container Environment &amp; Dependencies</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <th className="py-2.5 px-5 font-medium">Component</th>
                <th className="py-2.5 px-4 font-medium">Purpose</th>
                <th className="py-2.5 px-4 font-medium">Status</th>
                <th className="py-2.5 px-5 font-medium">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.environment.map((tool) => (
                <tr key={tool.name}>
                  <td className="py-2.5 px-5 font-mono font-medium text-slate-900 whitespace-nowrap">{tool.name}</td>
                  <td className="py-2.5 px-4 text-slate-600">{tool.purpose}</td>
                  <td className="py-2.5 px-4 whitespace-nowrap">
                    {tool.installed ? (
                      <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        Ready
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 text-slate-500 font-medium">
                        <XCircle className="w-3.5 h-3.5" />
                        {tool.required ? 'Missing' : 'Optional'}
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 px-5 font-mono text-slate-500 whitespace-nowrap">{tool.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-slate-900">Execution Batches (Mandatory Order)</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data.batches.map((b) => (
            <article key={b.batch} className="p-4 border border-slate-200 bg-white rounded-lg space-y-1.5">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-slate-900">{b.batch}</h3>
                <span className="text-xs font-mono text-slate-500">{b.entryIds}</span>
              </div>
              <p className="text-xs text-slate-700">{b.targetArea}</p>
              <p className="text-xs text-slate-500">Prerequisite: {b.prerequisite}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="space-y-4">
        <h2 className="text-lg font-semibold text-slate-900">Open Phase Steps</h2>
        <div className="border border-slate-200 bg-white rounded-lg divide-y divide-slate-100">
          {data.tasks.map((task) => (
            <div key={task.title} className="px-5 py-3.5 space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-medium text-slate-900">{task.title}</span>
                <span className="text-xs text-slate-500">{task.section.split('—')[0].trim()}</span>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">{task.detail}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-slate-900">Open Inventory Entries ({filteredEntries.length})</h2>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-0.5 p-0.5 bg-slate-100 rounded-md">
              {(['ALL', 'PARTIAL', 'DEFERRED'] as const).map((status) => (
                <button
                  key={status}
                  type="button"
                  onClick={() => setStatusFilter(status)}
                  className={`px-2.5 py-1 text-xs font-medium rounded transition-colors cursor-pointer ${
                    statusFilter === status ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {status}
                </button>
              ))}
            </div>
            <label className="relative block">
              <span className="sr-only">Filter entries</span>
              <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Filter by ID or text..."
                className="pl-8 pr-3 py-1.5 text-xs bg-white border border-slate-200 rounded-md focus:outline-none focus:ring-2 focus:ring-orange-700/20 focus:border-orange-700"
              />
            </label>
          </div>
        </div>
        <div className="border border-slate-200 bg-white rounded-lg divide-y divide-slate-100">
          {filteredEntries.map((entry) => (
            <div key={entry.id} className="px-5 py-3 flex items-start gap-3 text-xs">
              <span
                className={`font-mono font-semibold shrink-0 w-16 ${
                  entry.status === 'PARTIAL' ? 'text-orange-700' : 'text-slate-500'
                }`}
              >
                {entry.status}
              </span>
              <span className="font-mono text-slate-900 font-medium shrink-0">#{entry.id}</span>
              <span className="text-slate-600 leading-relaxed">{entry.description}</span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
