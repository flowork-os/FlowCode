import { ExternalLink, FileText, Folder, GitBranch, GitCommitHorizontal, GitFork, Star } from 'lucide-react';
import type { GitHubInfoResponse } from '../types';

interface GitHubViewProps {
  data: GitHubInfoResponse | null;
  error: string | null;
  onOpenExplorer: () => void;
}

export function GitHubView({ data, error, onOpenExplorer }: GitHubViewProps) {
  if (error) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">GitHub Repository</h1>
        <div className="border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 rounded-md">{error}</div>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">GitHub Repository</h1>
        <div className="p-6 border border-slate-200 bg-white rounded-lg text-xs text-slate-500">
          Loading FlowCode repository metadata from GitHub and local <span className="font-mono">FlowCode/.git</span>...
        </div>
      </div>
    );
  }

  const repoUrl = data.remote?.htmlUrl || 'https://github.com/flowork-os/FlowCode';
  const fullName = data.remote?.fullName || 'flowork-os/FlowCode';

  return (
    <div className="space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
        <div className="flex items-start gap-3.5 min-w-0">
          {data.remote?.avatarUrl && (
            <img
              src={data.remote.avatarUrl}
              alt={`${fullName} avatar`}
              className="w-11 h-11 rounded-lg border border-slate-200 shrink-0 bg-white"
            />
          )}
          <div className="min-w-0">
            <h1 className="text-2xl font-semibold tracking-tight text-slate-900 truncate">{fullName}</h1>
            <p className="text-sm text-slate-600 mt-0.5 max-w-2xl">
              {data.remote?.description || 'Self-hosted native programming language for Linux x86-64 & Flowork OS.'}
            </p>
            <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-mono text-slate-500">
              <span>Isolated at {data.localPath}</span>
              <span aria-hidden="true">·</span>
              <span className="inline-flex items-center gap-1">
                <GitBranch className="w-3.5 h-3.5" />
                {data.branch}
              </span>
              <span aria-hidden="true">·</span>
              <span>{data.dirtyFiles.length === 0 ? 'Working tree clean' : `${data.dirtyFiles.length} modified`}</span>
            </div>
          </div>
        </div>
        <a
          href={repoUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 transition-colors whitespace-nowrap shrink-0"
        >
          <ExternalLink className="w-3.5 h-3.5" />
          Open on GitHub
        </a>
      </div>

      <section className="grid grid-cols-2 lg:grid-cols-4 gap-4" aria-label="GitHub statistics">
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <Star className="w-3.5 h-3.5" />
            Stars
          </div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {data.remote ? data.remote.stars : '—'}
          </div>
        </div>
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="flex items-center gap-1.5 text-xs text-slate-500">
            <GitFork className="w-3.5 h-3.5" />
            Forks
          </div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {data.remote ? data.remote.forks : '—'}
          </div>
        </div>
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">Open Issues</div>
          <div className="mt-1.5 text-2xl font-semibold tabular-nums text-slate-900">
            {data.remote ? data.remote.openIssues : '—'}
          </div>
        </div>
        <div className="p-4 border border-slate-200 bg-white rounded-lg">
          <div className="text-xs text-slate-500">License &amp; Branch</div>
          <div className="mt-1.5 text-lg font-semibold text-slate-900 font-mono">
            {data.remote?.license || 'MIT'} · {data.branch}
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        <section className="lg:col-span-5 border border-slate-200 bg-white rounded-lg overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between gap-3">
            <h2 className="text-sm font-semibold text-slate-900">Folder: {data.localPath}</h2>
            <button
              type="button"
              onClick={onOpenExplorer}
              className="text-xs font-medium text-orange-700 hover:text-orange-800 cursor-pointer"
            >
              Browse files
            </button>
          </div>
          <ul className="divide-y divide-slate-100 text-xs">
            {data.topEntries.map((entry) => (
              <li key={entry.name} className="px-5 py-2 flex items-center gap-2.5 font-mono text-slate-700">
                {entry.isDir ? (
                  <Folder className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                ) : (
                  <FileText className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                )}
                <span className="truncate">{entry.isDir ? `${entry.name}/` : entry.name}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="lg:col-span-7 border border-slate-200 bg-white rounded-lg overflow-hidden">
          <div className="px-5 py-3.5 border-b border-slate-200">
            <h2 className="text-sm font-semibold text-slate-900">Recent Commits</h2>
          </div>
          <ul className="divide-y divide-slate-100 text-xs">
            {data.commits.length === 0 ? (
              <li className="px-5 py-4 text-slate-500">No commit history available.</li>
            ) : (
              data.commits.map((c) => (
                <li key={c.hash} className="px-5 py-3 flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2.5 min-w-0">
                    <GitCommitHorizontal className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                    <div className="min-w-0">
                      <div className="text-slate-900 font-medium break-words">{c.subject}</div>
                      <div className="text-slate-500 mt-0.5 font-mono">
                        {c.hash} · {c.author}
                      </div>
                    </div>
                  </div>
                  <span className="font-mono tabular-nums text-slate-400 whitespace-nowrap shrink-0">{c.date}</span>
                </li>
              ))
            )}
          </ul>
        </section>
      </div>

      <section className="border border-slate-200 bg-white rounded-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between gap-3">
          <h2 className="text-sm font-semibold text-slate-900 font-mono">FlowCode/README.md</h2>
          <span className="text-xs text-slate-500 font-mono">{data.remoteUrl}</span>
        </div>
        <pre className="p-5 bg-slate-900 text-slate-100 text-xs overflow-x-auto leading-relaxed max-h-[520px] whitespace-pre-wrap">
          {data.readme || 'README.md not found.'}
        </pre>
      </section>
    </div>
  );
}
