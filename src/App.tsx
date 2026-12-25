import { useEffect, useState } from 'react';
import { FolderGit2, GitBranch, Layers, LayoutDashboard, ListChecks, Play, Terminal } from 'lucide-react';
import { ExamplesView } from './components/ExamplesView';
import { ExplorerView } from './components/ExplorerView';
import { GitHubView } from './components/GitHubView';
import { OverviewView } from './components/OverviewView';
import { RoadmapView } from './components/RoadmapView';
import { ToolchainView } from './components/ToolchainView';
import type {
  GitHubInfoResponse,
  NavSection,
  RepoFileEntry,
  RepoInfoResponse,
  RoadmapResponse,
  SuiteDefinition,
  SuiteResult,
} from './types';

const NAV_ITEMS: { id: NavSection; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'github', label: 'GitHub', icon: GitBranch },
  { id: 'roadmap', label: 'Roadmap', icon: ListChecks },
  { id: 'toolchain', label: 'Toolchain', icon: Layers },
  { id: 'examples', label: 'Examples', icon: Terminal },
  { id: 'explorer', label: 'Files', icon: FolderGit2 },
];

export default function App() {
  const [section, setSection] = useState<NavSection>('overview');
  const [info, setInfo] = useState<RepoInfoResponse | null>(null);
  const [infoError, setInfoError] = useState<string | null>(null);
  const [github, setGithub] = useState<GitHubInfoResponse | null>(null);
  const [githubError, setGithubError] = useState<string | null>(null);
  const [roadmap, setRoadmap] = useState<RoadmapResponse | null>(null);
  const [roadmapError, setRoadmapError] = useState<string | null>(null);
  const [files, setFiles] = useState<RepoFileEntry[]>([]);
  const [suites, setSuites] = useState<SuiteDefinition[]>([]);
  const [results, setResults] = useState<Record<string, SuiteResult>>({});
  const [runningSuite, setRunningSuite] = useState<string | null>(null);
  const [suiteError, setSuiteError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetch('/api/info')
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Failed to read repo info');
        if (active) setInfo(data);
      })
      .catch((err: Error) => {
        if (active) setInfoError(err.message);
      });

    fetch('/api/github')
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Failed to load GitHub metadata');
        if (active) setGithub(data);
      })
      .catch((err: Error) => {
        if (active) setGithubError(err.message);
      });

    fetch('/api/roadmap')
      .then(async (res) => {
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || 'Failed to load roadmap');
        if (active) setRoadmap(data);
      })
      .catch((err: Error) => {
        if (active) setRoadmapError(err.message);
      });

    fetch('/api/files')
      .then((res) => res.json())
      .then((data) => {
        if (active && Array.isArray(data.files)) setFiles(data.files);
      })
      .catch(() => {});

    fetch('/api/suites')
      .then((res) => res.json())
      .then((data) => {
        if (!active) return;
        if (Array.isArray(data.suites)) setSuites(data.suites);
        if (data.results && typeof data.results === 'object') setResults(data.results);
      })
      .catch(() => {});

    return () => {
      active = false;
    };
  }, []);

  async function runSuite(id: string) {
    setRunningSuite(id);
    setSuiteError(null);
    try {
      const res = await fetch('/api/run-suite', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id }),
      });
      const data = await res.json();
      if (!res.ok) {
        setSuiteError(data.error || `Suite ${id} failed`);
        return;
      }
      setResults((prev) => ({ ...prev, [id]: data }));
    } catch {
      setSuiteError(`Network error while running suite ${id}.`);
    } finally {
      setRunningSuite(null);
    }
  }

  async function runAllSuites() {
    for (const suite of suites) {
      await runSuite(suite.id);
    }
  }

  const sectionLabel = NAV_ITEMS.find((i) => i.id === section)?.label || 'Overview';

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-slate-50 text-slate-900">
      <aside className="w-full lg:w-60 shrink-0 bg-white border-b lg:border-b-0 lg:border-r border-slate-200 flex flex-col">
        <div className="h-14 px-5 flex items-center border-b border-slate-200">
          <span className="font-display text-sm font-bold tracking-tight text-slate-900 whitespace-nowrap shrink-0">
            FlowCode Workbench
          </span>
        </div>
        <nav className="grid grid-cols-3 sm:grid-cols-6 lg:flex lg:flex-col gap-1 p-2 sm:p-3" aria-label="Workspace navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = section === item.id;
            return (
              <button
                key={item.id}
                type="button"
                aria-current={active ? 'page' : undefined}
                onClick={() => setSection(item.id)}
                className={`flex flex-col sm:flex-row items-center justify-center lg:justify-start gap-1 sm:gap-2 px-2 sm:px-3 py-2 text-[11px] sm:text-xs font-medium rounded-md transition-colors whitespace-nowrap cursor-pointer ${
                  active ? 'bg-slate-900 text-white' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                {item.label}
              </button>
            );
          })}
        </nav>
        <div className="hidden lg:block mt-auto p-5 border-t border-slate-200 text-xs text-slate-500 space-y-1">
          <div className="font-mono text-slate-700 truncate">FlowCode/ (git)</div>
          <div className="tabular-nums truncate font-mono">
            {info ? `${info.repo.branch} · ${info.repo.commitHash}` : 'Loading toolchain...'}
          </div>
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 px-4 sm:px-6 bg-white border-b border-slate-200 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2 text-xs text-slate-500 whitespace-nowrap shrink-0">
            <span>FlowCode</span>
            <span aria-hidden="true">/</span>
            <span className="font-medium text-slate-900">{sectionLabel}</span>
          </div>
          <button
            type="button"
            onClick={() => {
              setSection('overview');
              void runAllSuites();
            }}
            disabled={runningSuite !== null || suites.length === 0}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 text-xs font-medium rounded-md bg-orange-700 text-white hover:bg-orange-800 disabled:opacity-50 transition-colors whitespace-nowrap shrink-0 cursor-pointer"
          >
            <Play className="w-3.5 h-3.5" />
            {runningSuite ? `Running ${runningSuite}` : 'Run All Suites'}
          </button>
        </header>

        <main className="flex-1 px-4 sm:px-6 py-8 max-w-6xl w-full mx-auto">
          {suiteError && (
            <div className="mb-6 border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-800 rounded-md">
              {suiteError}
            </div>
          )}
          {section === 'overview' && (
            <OverviewView
              info={info}
              infoError={infoError}
              suites={suites}
              results={results}
              runningSuite={runningSuite}
              onRunSuite={(id) => void runSuite(id)}
              onNavigate={setSection}
            />
          )}
          {section === 'github' && (
            <GitHubView
              data={github}
              error={githubError}
              onOpenExplorer={() => setSection('explorer')}
            />
          )}
          {section === 'roadmap' && <RoadmapView data={roadmap} error={roadmapError} />}
          {section === 'toolchain' && (
            <ToolchainView
              info={info}
              suites={suites}
              results={results}
              runningSuite={runningSuite}
              onRunSuite={(id) => void runSuite(id)}
            />
          )}
          {section === 'examples' && <ExamplesView files={files} />}
          {section === 'explorer' && <ExplorerView files={files} />}
        </main>
      </div>
    </div>
  );
}
