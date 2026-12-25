export type NavSection = 'overview' | 'github' | 'roadmap' | 'toolchain' | 'examples' | 'explorer';

export interface BinaryStatus {
  path: string;
  size: number;
  expectedHash: string;
  actualHash: string;
  verified: boolean;
  exists: boolean;
  description: string;
}

export interface RepoInfoResponse {
  repo: {
    url: string;
    name: string;
    localPath: string;
    branch: string;
    commitHash: string;
    commitSubject: string;
    commitDate: string;
    license: string;
    externalDependencies: number;
  };
  toolchain: {
    version: string;
    host: string;
    binariesTotal: number;
    binariesVerified: number;
    totalBinaryBytes: number;
    binaries: BinaryStatus[];
  };
  counts: {
    total: number;
    flowExamples: number;
    compilerFc: number;
    docs: number;
    binaries: number;
    scripts: number;
  };
}

export interface RepoFileEntry {
  path: string;
  size: number;
  category: string;
  ext: string;
  isBinary: boolean;
}

export interface SuiteDefinition {
  id: string;
  title: string;
  summary: string;
  command: string;
  files: string[];
}

export interface SuiteItemResult {
  path: string;
  exitCode: number;
  checkOk: boolean;
  bytecodeBytes: number | null;
  checkMs: number;
  runMs: number;
  totalMs: number;
  stdout: string;
  stderr: string;
}

export interface SuiteResult {
  id: string;
  title: string;
  ranAt: string;
  durationMs: number;
  passed: number;
  total: number;
  items: SuiteItemResult[];
}

export interface RunExampleResult {
  command: string;
  stdout: string;
  stderr: string;
  exitCode: number;
  durationMs: number;
  meta?: Record<string, string>;
}

export interface GitCommit {
  hash: string;
  subject: string;
  date: string;
  author: string;
}

export interface GitHubInfoResponse {
  localPath: string;
  remoteUrl: string;
  branch: string;
  dirtyFiles: string[];
  commits: GitCommit[];
  remote: {
    fullName: string;
    description: string;
    htmlUrl: string;
    avatarUrl: string;
    defaultBranch: string;
    stars: number;
    forks: number;
    openIssues: number;
    language: string;
    updatedAt: string;
    license: string;
  } | null;
  topEntries: { name: string; isDir: boolean }[];
  readme: string;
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

export interface EnvToolStatus {
  name: string;
  purpose: string;
  required: boolean;
  installed: boolean;
  detail: string;
}

export interface RoadmapResponse {
  roadmapPath: string;
  tasks: RoadmapTask[];
  batches: RoadmapBatch[];
  entries: RoadmapEntry[];
  partialCount: number;
  deferredCount: number;
  environment: EnvToolStatus[];
}
