import { CheckCircle2, FolderGit2, Layers, Terminal, XCircle } from 'lucide-react';
import type { NavSection, RepoInfoResponse, SuiteDefinition, SuiteResult } from '../types';

interface OverviewViewProps {
  info: RepoInfoResponse | null;
  infoError: string | null;
  suites: SuiteDefinition[];
  results: Record<string, SuiteResult>;
  runningSuite: string | null;
  onRunSuite: (id: string) => void;
  onNavigate: (section: NavSection) => void;
}

function formatMB(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function OverviewView({
  info,
  infoError,
  suites,
  results,
  runningSuite,
  onRunSuite,
  onNavigate,
}: OverviewViewProps) {
  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">FlowCode Workbench</h1>
          <p className="text-sm text-slate-600 mt-1 max-w-2xl">
            Isolated inside <span className="font-mono text-slate-800">FlowCode/</span> (separate from AI Studio) and wired
            directly to <span className="font-mono text-slate-800">FlowCode/bin/</span>.
          </p>
        </div>
        {info && (
          <div className="text-xs text-slate-500 font-mono tabular-nums shrink-0">
            {info.repo.commitHash} · {info.repo.commitDate} · {info.toolchain.host}
          </div>
        )}
      </div>

      {infoError && (
        <div className="border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 rounded-md">
          {infoError}
        </div>
      )}

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4" aria-label="Repository summary">
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Static ELF64 Binaries</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {info ? `${info.toolchain.binariesVerified}/${info.toolchain.binariesTotal}` : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500 font-mono tabular-nums whitespace-nowrap">
            {info ? `${formatMB(info.toolchain.totalBinaryBytes)} · Verified` : 'Verifying...'}
          </div>
        </div>

        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">FlowCode Examples</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {info ? info.counts.flowExamples : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Runnable <span className="font-mono">.flow</span> programs
          </div>
        </div>

        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Self-Hosted Compiler</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {info ? info.counts.compilerFc : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            Modules in <span className="font-mono">compiler_fc/</span>
          </div>
        </div>

        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Repository Files</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {info ? info.counts.total : '—'}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {info ? `${info.counts.docs} specs & docs in doc/` : 'Scanning...'}
          </div>
        </div>
      </section>

      {info && (
        <section className="p-5 border border-slate-200 bg-white rounded-lg flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="text-xs font-medium text-slate-500">Latest Cloned Commit</div>
            <div className="mt-1 text-sm font-semibold text-slate-900 md:truncate">{info.repo.commitSubject}</div>
            <div className="mt-1 text-xs font-mono text-slate-500 md:truncate">{info.toolchain.version}</div>
          </div>
          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => onNavigate('toolchain')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap cursor-pointer"
            >
              <Layers className="w-3.5 h-3.5" />
              Inspect Toolchain
            </button>
            <button
              type="button"
              onClick={() => onNavigate('examples')}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border border-slate-900 bg-slate-900 text-white hover:bg-slate-800 transition-colors whitespace-nowrap cursor-pointer"
            >
              <Terminal className="w-3.5 h-3.5" />
              Open Playground
            </button>
          </div>
        </section>
      )}

      <section className="space-y-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-900">Native Verification Suites</h2>
            <p className="text-xs text-slate-500 mt-0.5">
              Compiles and runs real repository examples through <span className="font-mono">./bin/flow check</span> and{' '}
              <span className="font-mono">./bin/flow run</span>.
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4">
          {suites.map((suite) => {
            const res = results[suite.id];
            const isRunning = runningSuite === suite.id;
            const maxMs = res ? Math.max(...res.items.map((i) => i.totalMs), 1) : 1;

            return (
              <article key={suite.id} className="border border-slate-200 bg-white rounded-lg overflow-hidden">
                <div className="flex flex-wrap items-start justify-between gap-4 px-5 py-4 border-b border-slate-100">
                  <div className="min-w-0">
                    <h3 className="text-sm font-semibold text-slate-900">{suite.title}</h3>
                    <p className="text-xs text-slate-500 mt-1">{suite.summary}</p>
                    <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500 mt-2 font-mono">
                      <span>{suite.files.length} programs</span>
                      <span aria-hidden="true">·</span>
                      <span>{suite.command}</span>
                      {res && (
                        <>
                          <span aria-hidden="true">·</span>
                          <span className="tabular-nums text-slate-900 font-medium">
                            {res.passed}/{res.total} passed
                          </span>
                          <span aria-hidden="true">·</span>
                          <span className="tabular-nums">{res.durationMs} ms total</span>
                        </>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onRunSuite(suite.id)}
                    disabled={runningSuite !== null}
                    className="px-3 py-1.5 text-xs font-medium rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    {isRunning ? 'Running...' : res ? 'Run Again' : 'Run Suite'}
                  </button>
                </div>

                {isRunning && !res && (
                  <div className="px-5 py-6 text-xs text-slate-500 font-mono">
                    Executing {suite.files.length} programs with ./bin/flow...
                  </div>
                )}

                {res && (
                  <div className="px-5 py-4 space-y-2.5">
                    {res.items.map((item) => {
                      const ok = item.exitCode === 0 && item.checkOk;
                      const widthPct = Math.max((item.totalMs / maxMs) * 100, 2);
                      const shortName = item.path.replace(/^examples\//, '');
                      return (
                        <div key={item.path} className="grid grid-cols-12 items-center gap-3 text-xs">
                          <div className="col-span-6 sm:col-span-5 flex items-center gap-2 min-w-0">
                            {ok ? (
                              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                            ) : (
                              <XCircle className="w-3.5 h-3.5 text-red-600 shrink-0" />
                            )}
                            <span className="font-mono text-slate-700 truncate" title={item.path}>
                              {shortName}
                            </span>
                          </div>
                          <div className="hidden sm:block sm:col-span-4 bg-slate-100 h-2 rounded-sm overflow-hidden">
                            <div
                              className={`h-full rounded-sm transition-all duration-300 ${
                                ok ? 'bg-slate-800' : 'bg-red-600'
                              }`}
                              style={{ width: `${widthPct}%` }}
                            />
                          </div>
                          <div className="col-span-3 sm:col-span-2 text-right font-mono tabular-nums text-slate-500 whitespace-nowrap">
                            {item.bytecodeBytes !== null ? `${item.bytecodeBytes} B` : '—'}
                          </div>
                          <div className="col-span-3 sm:col-span-1 text-right font-mono tabular-nums text-slate-900 whitespace-nowrap">
                            {item.totalMs} ms
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
        <button
          type="button"
          onClick={() => onNavigate('toolchain')}
          className="text-left p-5 border border-slate-200 bg-white rounded-lg hover:border-slate-300 transition-colors cursor-pointer"
        >
          <Layers className="w-4 h-4 text-slate-700" />
          <div className="mt-3 text-sm font-semibold text-slate-900">
            All {info?.toolchain.binariesTotal ?? 9} Native Binaries
          </div>
          <p className="mt-1 text-xs text-slate-500 leading-relaxed">
            Inspect SHA-256 verification status, ELF64 sizes, and detailed suite timings.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('examples')}
          className="text-left p-5 border border-slate-200 bg-white rounded-lg hover:border-slate-300 transition-colors cursor-pointer"
        >
          <Terminal className="w-4 h-4 text-slate-700" />
          <div className="mt-3 text-sm font-semibold text-slate-900">Run &amp; Disassemble Examples</div>
          <p className="mt-1 text-xs text-slate-500 leading-relaxed">
            Execute, check, format, or disassemble any .flow program or edit live scratch code.
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate('explorer')}
          className="text-left p-5 border border-slate-200 bg-white rounded-lg hover:border-slate-300 transition-colors cursor-pointer"
        >
          <FolderGit2 className="w-4 h-4 text-slate-700" />
          <div className="mt-3 text-sm font-semibold text-slate-900">Browse Repository</div>
          <p className="mt-1 text-xs text-slate-500 leading-relaxed">
            Read README.md, ARCHITECT.md, compiler_fc/, doc/, scripts/, and examples/.
          </p>
        </button>
      </section>
    </div>
  );
}
