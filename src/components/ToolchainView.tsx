import { CheckCircle2, Play, ShieldCheck, XCircle } from 'lucide-react';
import type { RepoInfoResponse, SuiteDefinition, SuiteResult } from '../types';

interface ToolchainViewProps {
  info: RepoInfoResponse | null;
  suites: SuiteDefinition[];
  results: Record<string, SuiteResult>;
  runningSuite: string | null;
  onRunSuite: (id: string) => void;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function ToolchainView({ info, suites, results, runningSuite, onRunSuite }: ToolchainViewProps) {
  const binaries = info?.toolchain.binaries ?? [];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Native Toolchain &amp; Verification</h1>
        <p className="text-sm text-slate-600 mt-1">
          All static W^X Linux x86-64 binaries shipped inside <span className="font-mono text-slate-800">bin/</span>, verified against{' '}
          <span className="font-mono text-slate-800">bin/SHA256SUMS</span>.
        </p>
      </div>

      <section className="border border-slate-200 bg-white rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            <span>Prebuilt ELF64 Binaries ({info ? `${info.toolchain.binariesVerified}/${info.toolchain.binariesTotal} verified` : '—'})</span>
          </div>
          {info && (
            <span className="text-xs font-mono tabular-nums text-slate-500">
              {formatBytes(info.toolchain.totalBinaryBytes)} total
            </span>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-slate-200 bg-slate-50 text-slate-500">
                <th className="py-2.5 px-5 font-medium">Binary</th>
                <th className="py-2.5 px-4 font-medium">Responsibility</th>
                <th className="py-2.5 px-4 font-medium text-right">Size</th>
                <th className="py-2.5 px-4 font-medium">SHA-256</th>
                <th className="py-2.5 px-5 font-medium text-right">Integrity</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {binaries.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-6 px-5 text-slate-500">
                    Loading toolchain verification data...
                  </td>
                </tr>
              ) : (
                binaries.map((bin) => (
                  <tr key={bin.path} className="hover:bg-slate-50/70">
                    <td className="py-3 px-5 font-mono font-medium text-slate-900 whitespace-nowrap">{bin.path}</td>
                    <td className="py-3 px-4 text-slate-600 min-w-[240px]">{bin.description}</td>
                    <td className="py-3 px-4 font-mono tabular-nums text-slate-700 text-right whitespace-nowrap">
                      {formatBytes(bin.size)}
                    </td>
                    <td className="py-3 px-4 font-mono text-slate-500 whitespace-nowrap">
                      {bin.expectedHash.slice(0, 12)}…
                    </td>
                    <td className="py-3 px-5 text-right whitespace-nowrap">
                      {bin.verified ? (
                        <span className="inline-flex items-center gap-1 text-emerald-700 font-medium">
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          Verified
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-red-700 font-medium">
                          <XCircle className="w-3.5 h-3.5" />
                          Mismatch
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      <section className="space-y-4">
        <div>
          <h2 className="text-lg font-semibold text-slate-900">Detailed Execution Reports</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Run any suite to inspect per-file bytecode sizes, check time, run time, and stdout.
          </p>
        </div>

        <div className="space-y-4">
          {suites.map((suite) => {
            const res = results[suite.id];
            const isRunning = runningSuite === suite.id;
            return (
              <article key={suite.id} className="border border-slate-200 bg-white rounded-lg overflow-hidden">
                <div className="px-5 py-4 border-b border-slate-100 flex flex-wrap items-center justify-between gap-4">
                  <div className="min-w-0">
                    <h3 className="text-sm font-semibold text-slate-900">{suite.title}</h3>
                    <p className="text-xs text-slate-500 mt-0.5">{suite.summary}</p>
                  </div>
                  <button
                    type="button"
                    onClick={() => onRunSuite(suite.id)}
                    disabled={runningSuite !== null}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium rounded-md bg-orange-700 text-white hover:bg-orange-800 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5" />
                    {isRunning ? 'Running...' : res ? 'Re-run Suite' : 'Run Suite'}
                  </button>
                </div>

                {res && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="border-b border-slate-200 bg-slate-50 text-slate-500">
                          <th className="py-2 px-5 font-medium">Example</th>
                          <th className="py-2 px-4 font-medium text-right">Bytecode</th>
                          <th className="py-2 px-4 font-medium text-right">Check</th>
                          <th className="py-2 px-4 font-medium text-right">Run</th>
                          <th className="py-2 px-5 font-medium">Output</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {res.items.map((item) => {
                          const ok = item.exitCode === 0 && item.checkOk;
                          return (
                            <tr key={item.path}>
                              <td className="py-2.5 px-5 font-mono text-slate-800 whitespace-nowrap">
                                <span className="inline-flex items-center gap-1.5">
                                  {ok ? (
                                    <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                                  ) : (
                                    <XCircle className="w-3.5 h-3.5 text-red-600 shrink-0" />
                                  )}
                                  {item.path.replace(/^examples\//, '')}
                                </span>
                              </td>
                              <td className="py-2.5 px-4 font-mono tabular-nums text-slate-600 text-right whitespace-nowrap">
                                {item.bytecodeBytes !== null ? `${item.bytecodeBytes} B` : '—'}
                              </td>
                              <td className="py-2.5 px-4 font-mono tabular-nums text-slate-600 text-right whitespace-nowrap">
                                {item.checkMs} ms
                              </td>
                              <td className="py-2.5 px-4 font-mono tabular-nums text-slate-900 text-right whitespace-nowrap">
                                {item.runMs} ms
                              </td>
                              <td className="py-2.5 px-5 font-mono text-slate-600 max-w-xs truncate" title={item.stdout || item.stderr}>
                                {(ok ? item.stdout : item.stderr).replace(/\s+/g, ' ').slice(0, 80) || '(empty)'}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      </section>
    </div>
  );
}
