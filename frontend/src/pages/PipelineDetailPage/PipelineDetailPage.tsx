import {
  isValidElement,
  memo,
  type ReactNode,
  type Ref,
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from 'react';
import mermaidRenderer from 'mermaid';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronRight,
  Clock3,
  Cloud,
  Code2,
  Database,
  Download,
  Eye,
  FileText,
  Folder,
  GitBranch,
  ListChecks,
  Pause,
  Pencil,
  Play,
  Radio,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
  ShieldAlert,
  Search,
  Server,
  Table2,
  X,
} from 'lucide-react';
import AccessTimeRoundedIcon from '@mui/icons-material/AccessTimeRounded';
import AutorenewRoundedIcon from '@mui/icons-material/AutorenewRounded';
import CancelRoundedIcon from '@mui/icons-material/CancelRounded';
import CheckCircleRoundedIcon from '@mui/icons-material/CheckCircleRounded';
import PauseCircleOutlineRoundedIcon from '@mui/icons-material/PauseCircleOutlineRounded';

import {
  createPipelineEventsSource,
  downloadPipelineFinalPackage,
  getPipelineArtifact,
  getPipelineArtifactByRef,
  getPipelineSourceSnippet,
  updatePipelineArtifact,
  updatePipelineArtifactByRef,
  type DecisionType,
  type FeedbackImpact,
  type GateDecisionRequest,
  type HitlCurrentResponse,
  type OpenQuestionRecord,
  type PipelineArtifactContent,
  type PipelineErrorRecord,
  type PipelineRunEvent,
  type PipelineStreamEvent,
  type ReviewArtifact,
  type RunStatus,
} from '@shared/api/pipeline';
import { useDocumentTitle } from '@shared/hooks/useDocumentTitle';
import { cn } from '@shared/lib/cn';
import {
  displayDecisionTypeLabel,
  displayEnumLabel,
  displayGateStatusLabel,
  displayReviewPhaseLabel,
  displayRunEventStatusLabel,
  displayRunStatusLabel,
  replaceBackendEnumLabels,
} from '@shared/lib/pipelineLabels';
import {
  isAgent5SnapshotInterruption,
  safeHitlMessage,
  safePipelineErrorMessage,
  safePipelineErrorTitle,
} from '@shared/lib/pipelineMessages';
import { redactSourceCredentials } from '@shared/lib/pipelineSecurity';
import type { Pipeline } from '@shared/types/pipeline';

import styles from './PipelineDetailPage.module.scss';

type PipelinePhase =
  | 'analysis'
  | 'artifacts'
  | 'documentation'
  | 'future-state'
  | 'ingestion'
  | 'migration-plan'
  | 'review-gate'
  | 'workflow';

type PipelineDetailPageProps = {
  onBack: () => void;
  onOpenAnalysis: () => void;
  onOpenArtifacts: () => void;
  onOpenDocumentation: () => void;
  onOpenFutureState: () => void;
  onOpenIngestion: () => void;
  onOpenMigrationPlan: () => void;
  onOpenReviewGate: (gateId: string, reviewPhase?: MacroReviewPhase) => void;
  onOpenWorkflow: () => void;
  onRefreshPipeline: (pipelineId: string) => Promise<void>;
  onResumePipeline: (pipelineId: string) => Promise<void>;
  onRunPipeline: (pipelineId: string) => void;
  onSubmitHitlDecision: (
    pipelineId: string,
    gateId: string,
    request: GateDecisionRequest,
    autoResume: boolean,
  ) => Promise<void>;
  phase?: PipelinePhase;
  pipeline: Pipeline;
  reviewGateId?: string;
  reviewGatePhase?: string;
};

type WorkflowStageState = 'complete' | 'failed' | 'pending' | 'review' | 'running';
type StreamConnectionStatus = 'closed' | 'connecting' | 'error' | 'idle' | 'live';
type MacroReviewPhase = 'ARCHITECTURE' | 'FUTURE_STATE' | 'IMPLEMENTATION';
type AnalysisTab = 'business-rules' | 'lineage' | 'summary' | 'transformations' | 'warnings';
type DocumentationTab = 'functional' | 'summary' | 'technical';
type FutureStateTab = 'brief' | 'summary';
type AnalysisConfidence = 'HIGH' | 'LOW' | 'MEDIUM';
type PhaseTone = 'completed' | 'hitl' | 'idle' | 'running' | 'terminated';
type PhaseExecutionState = 'failed' | 'not-started' | 'ready' | 'review' | 'running';
type DocumentationDocumentTab = Exclude<DocumentationTab, 'summary'>;

type WorkflowStageDefinition = {
  artifactKeys?: string[];
  detail: string;
  gateId?: string;
  id: string;
  nodeName?: string;
  reviewPhase?: MacroReviewPhase;
  title: string;
};

type WorkflowStage = WorkflowStageDefinition & {
  meta?: string;
  state: WorkflowStageState;
};

type AgentTimingRow = {
  duration: string;
  endedAt: string;
  nodeName: string;
  startedAt: string;
  status: string;
};

type PhaseExecutionSummary = {
  artifactCount: number;
  completed: boolean;
  errors: PipelineErrorRecord[];
  events: PipelineRunEvent[];
  latestEvent: PipelineRunEvent | null;
  nodeName: string | null;
  phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>;
  state: PhaseExecutionState;
};

type DocumentationDocumentState = {
  artifact: PipelineArtifactContent | null;
  body: string;
  error: string | null;
  loading: boolean;
};

type MarkdownTocItem = {
  id: string;
  label: string;
  level: number;
};

type AnalysisFinding = {
  actions: string[];
  columns?: string;
  confidence: AnalysisConfidence;
  description: string;
  endLine?: number;
  evidence?: Array<[string, string]>;
  file: string;
  id: string;
  kind: string;
  pseudocode?: string;
  reviewNote?: string;
  sourceFileId?: string;
  startLine?: number;
  sources: string;
  targets: string;
};

type GeneratedArtifactPreview = {
  artifactKey?: string;
  artifactRef?: string;
  artifactType?: string;
  content: string;
  group: string;
  id: string;
  name: string;
  status: 'complete' | 'warning';
  traceability: string[];
};

type Agent5ManifestState = {
  error: string | null;
  loading: boolean;
  manifest: Record<string, unknown> | null;
  ref: string | null;
};

type GeneratedArtifactContentState = {
  artifactId: string | null;
  body: string;
  error: string | null;
  loading: boolean;
};

type AnalysisArtifactState = {
  error: string | null;
  loading: boolean;
  package: Record<string, unknown> | null;
  ref: string | null;
};

type FutureStateBriefState = {
  brief: Record<string, unknown> | null;
  error: string | null;
  loading: boolean;
  ref: string | null;
};

type FutureStateMarkdownState = {
  artifact: PipelineArtifactContent | null;
  body: string;
  error: string | null;
  loading: boolean;
  ref: string | null;
};

type FutureStateOutputDefinition = {
  alternateKeys?: string[];
  artifactKey: string;
  description: string;
  label: string;
  suffix: string;
};

type FutureStateOutputArtifact = {
  artifactKey: string;
  artifactRef: string;
  description: string;
  label: string;
  source: 'derived' | 'registered';
};

type Agent4DraftState = {
  error: string | null;
  loading: boolean;
  manifest: Record<string, unknown> | null;
  planMarkdown: string;
  refsKey: string;
};

type Agent4FinalState = {
  diagramSource: string;
  error: string | null;
  loading: boolean;
  planMarkdown: string;
  refsKey: string;
};

type Agent4PlanTab = 'architecture' | 'iam-network' | 'roadmap' | 'rollback' | 'summary' | 'topology';

type LineagePreview = {
  anomalies: string[];
  sources: [string, string, string];
  target: string;
  transforms: [string, string];
};

type LineageStepDetail = {
  id: string;
  logic: string;
  operation: string;
  source: string;
  target: string;
};

type DetailModalContent = {
  body: string;
  format?: 'code' | 'markdown' | 'mermaid' | 'text';
  meta?: Array<[string, string]>;
  title: string;
};

type ArtifactEditModalContent = {
  body: string;
  meta?: Array<[string, string]>;
  onSave: (body: string) => Promise<PipelineArtifactContent>;
  onSaved?: (artifact: PipelineArtifactContent) => void;
  title: string;
};

type MarkdownSegment = {
  body: string;
  type: 'markdown' | 'mermaid';
};

type LiveOutputEventGroup = {
  count: number;
  event: PipelineStreamEvent;
};

const agent4PlanTabs: Array<{ id: Agent4PlanTab; label: string }> = [
  { id: 'summary', label: 'Summary' },
  { id: 'roadmap', label: 'Roadmap' },
  { id: 'architecture', label: 'Architecture' },
  { id: 'topology', label: 'Topology' },
  { id: 'iam-network', label: 'IAM/Network' },
  { id: 'rollback', label: 'Rollback' },
];

const futureStateTabs: Array<{ id: FutureStateTab; label: string }> = [
  { id: 'summary', label: 'Summary' },
  { id: 'brief', label: 'Future State Brief' },
];

const futureStateOutputDefinitions: FutureStateOutputDefinition[] = [
  {
    alternateKeys: ['markdown_ref'],
    artifactKey: 'future_state_brief_markdown_ref',
    description: 'Agent-generated markdown brief rendered in the Future State Brief tab.',
    label: 'Future-State Brief Markdown',
    suffix: 'future_state_brief.md',
  },
];

const humanGeneratedDisplayTimeZone = 'Asia/Kolkata';
const humanGeneratedDisplayTimeZoneLabel = 'IST';
const modalMarkdownPreviewLimit = 120000;
const modalMarkdownEditPreviewLimit = 32000;
const modalMarkdownEditChunkSize = 32000;
const modalMarkdownEditChunkDelayMs = 80;
const modalTextPreviewLimit = 220000;
const modalPlainTextChunkSize = 90000;
const modalPlainTextChunkDelayMs = 24;
const staleRunResumeAgeMs = 30 * 60 * 1000;

const stageOrder: WorkflowStageDefinition[] = [
  { artifactKeys: ['manifest_ref'], detail: 'Source intake', id: 'ingestion', nodeName: 'ingestion', title: 'Ingestion' },
  {
    artifactKeys: ['analysis_report_ref', 'analysis_markdown_ref'],
    detail: 'Analyse Code Agent',
    id: 'agent_1',
    nodeName: 'agent_1',
    title: 'Analyse',
  },
  {
    artifactKeys: ['technical_spec_ref', 'functional_spec_ref', 'metadata_sidecar_ref', 'tech_function_spec_ref'],
    detail: 'Document Code Agent',
    id: 'agent_2',
    nodeName: 'agent_2',
    title: 'Document',
  },
  {
    detail: 'Document Code Agent review',
    gateId: 'human_gateway',
    id: 'human_gateway',
    nodeName: 'human_gateway',
    title: 'HITL Gate',
  },
  {
    artifactKeys: ['future_state_brief_ref'],
    detail: 'Business Analysis & Future-State Agent',
    id: 'agent_3',
    nodeName: 'agent_3',
    title: 'Future-State',
  },
  {
    detail: 'After Business Analysis & Future-State Agent',
    gateId: 'macro_review_gateway',
    id: 'macro_gate_3',
    nodeName: 'macro_review_gateway',
    reviewPhase: 'FUTURE_STATE',
    title: 'HITL Gate',
  },
  {
    artifactKeys: ['adrs_ref', 'architecture_diagram_ref', 'diagram_ref', 'migration_plan_ref', 'build_spec_ref'],
    detail: 'Architecture Agent',
    id: 'agent_4',
    nodeName: 'agent_4',
    title: 'Architecture',
  },
  {
    detail: 'Architecture Agent draft',
    gateId: 'agent_4_review',
    id: 'agent_4_review',
    nodeName: 'agent_4_review',
    reviewPhase: 'ARCHITECTURE',
    title: 'Draft Review',
  },
  {
    detail: 'Final Architecture Agent',
    gateId: 'macro_review_gateway',
    id: 'macro_gate_4',
    nodeName: 'macro_review_gateway',
    reviewPhase: 'ARCHITECTURE',
    title: 'Architecture Review',
  },
  {
    artifactKeys: [],
    detail: 'ETL Developer Agent',
    id: 'agent_5',
    nodeName: 'agent_5',
    title: 'Code Gen',
  },
  {
    detail: 'After ETL Developer Agent',
    gateId: 'macro_review_gateway',
    id: 'macro_gate_5',
    nodeName: 'macro_review_gateway',
    reviewPhase: 'IMPLEMENTATION',
    title: 'HITL Gate',
  },
  { detail: 'Migration package', id: 'completed', nodeName: 'completed', title: 'Final' },
];

const runningNodeByStatus: Partial<Record<RunStatus, string>> = {
  ANALYSING: 'agent_1',
  DESIGNING: 'agent_3',
  DOCUMENTING: 'agent_2',
  GENERATING: 'agent_5',
  INGESTING: 'ingestion',
  PLANNING: 'agent_4',
};

const phaseTitles: Record<PipelinePhase, string> = {
  analysis: 'Analysis',
  artifacts: 'Generated Artifacts',
  documentation: 'Documentation',
  'future-state': 'Future-State Design',
  ingestion: 'Source Ingestion',
  'migration-plan': 'Migration Plan',
  'review-gate': 'Review Gate',
  workflow: 'Pipeline Workflow',
};

const analysisTabs: Array<{ id: AnalysisTab; label: string }> = [
  { id: 'summary', label: 'Summary' },
  { id: 'transformations', label: 'Transformations' },
  { id: 'business-rules', label: 'Business Rules' },
  { id: 'lineage', label: 'Lineage' },
  { id: 'warnings', label: 'Warnings' },
];

const analysisFindings: AnalysisFinding[] = [
  {
    actions: ['View code'],
    columns: 'customer_id, name, status, region',
    confidence: 'HIGH',
    description: 'Read customer master with filter on active status.',
    file: 'customer_load.sql:L23',
    id: 'finding-customer-select',
    kind: 'select',
    sources: 'dbo.customers',
    targets: '-',
  },
  {
    actions: ['View component', 'Why MEDIUM?'],
    confidence: 'MEDIUM',
    description: 'Lookup customer_id in dim_customer dimension.',
    file: 'orders_etl.dtsx (Lookup Component)',
    id: 'finding-orders-join',
    kind: 'join',
    sources: 'orders, dim_customer',
    targets: 'orders_enriched',
  },
  {
    actions: ['View code'],
    confidence: 'LOW',
    description: 'Hardcoded threshold: amount > 50000 excludes large orders.',
    file: 'daily_aggregations.py:L87',
    id: 'finding-threshold-filter',
    kind: 'filter',
    reviewNote: 'Requires business confirmation',
    sources: 'daily_aggregations',
    targets: 'daily_summary',
  },
];

const businessRuleItems = [
  'Only active customers are loaded into downstream customer dimensions.',
  'Customer lookup enriches orders before warehouse publication.',
  'Large-order exclusion uses a hardcoded threshold and requires business validation.',
  'Daily aggregation groups transactions by business date before publishing summary outputs.',
];

const warningItems = [
  '1 cycle detected: products -> tx::filter_2 -> products (self-reference).',
  '1 orphan table detected: legacy_lookup_table has no incoming or outgoing edges.',
  'LOW-confidence threshold amount > 50000 requires stakeholder approval.',
  'Dynamic lookup behavior in orders_etl.dtsx needs developer inspection.',
];

const documentationTabs: Array<{ id: DocumentationTab; label: string }> = [
  { id: 'summary', label: 'Summary' },
  { id: 'technical', label: 'Technical Spec' },
  { id: 'functional', label: 'Functional Spec' },
];

const documentationArtifactKeys: Record<DocumentationDocumentTab, string> = {
  functional: 'functional_spec_ref',
  technical: 'technical_spec_ref',
};

const reviewerDecisionOptions: DecisionType[] = ['APPROVE', 'REWORK'];

const roadmapPhases = [
  {
    items: ['Set up GCS landing buckets', 'Configure source connectors', 'Validate raw data parity'],
    phase: 'Phase 1: Ingestion',
    weeks: 'Week 1-2',
  },
  {
    items: ['Deploy PySpark jobs to Dataproc', 'Migrate transformation logic', 'Run shadow-mode comparison'],
    phase: 'Phase 2: Transformation',
    weeks: 'Week 3-5',
  },
  {
    items: ['Build BigQuery datasets', 'Implement raw, refined, and curated layers'],
    phase: 'Phase 3: Curated Layer',
    weeks: 'Week 6-7',
  },
  {
    items: ['Deploy Cloud Composer DAGs', 'Enable monitoring and alerts', 'Production cutover'],
    phase: 'Phase 4: Orchestration',
    weeks: 'Week 8',
  },
];

const artifactPreviews: GeneratedArtifactPreview[] = [
  {
    content: [
      'from pyspark.sql import SparkSession',
      'from pyspark.sql.functions import col',
      '',
      '',
      'def load_customers(spark, source_path):',
      '    """',
      '    Load customer master from Oracle.',
      '    TODO: VERIFY WITH BUSINESS',
      '    Original SSIS Lookup component used a hardcoded threshold of 50000.',
      '    """',
      '    df = spark.read.parquet(source_path)',
      '    df = df.filter(col("status") == "A")',
      '    return df',
    ].join('\n'),
    id: 'customer-load',
    group: 'pyspark',
    name: 'customer_load.py',
    status: 'complete',
    traceability: ['Source: customer_load.sql:L1-L45', 'Spec ref: TechSpec Section 3.2', 'Confidence: HIGH 87%, MEDIUM 13%', 'Validation: lint, types, syntax'],
  },
  {
    content: [
      'from pyspark.sql.functions import broadcast',
      '',
      '',
      'def enrich_orders(orders_df, customers_df):',
      '    return orders_df.join(broadcast(customers_df), "customer_id", "left")',
    ].join('\n'),
    id: 'orders-etl',
    group: 'pyspark',
    name: 'orders_etl.py',
    status: 'complete',
    traceability: ['Source: orders_etl.dtsx', 'Spec ref: FunctionalSpec Section 2.4', 'Validation: lint, types, syntax'],
  },
  {
    content: [
      'from pyspark.sql.functions import sum as spark_sum',
      '',
      '',
      'def build_daily_summary(orders_df):',
      '    return orders_df.groupBy("business_date").agg(spark_sum("amount").alias("total_amount"))',
    ].join('\n'),
    id: 'daily-agg',
    group: 'pyspark',
    name: 'daily_agg.py',
    status: 'complete',
    traceability: ['Source: daily_aggregations.py:L1-L120', 'Spec ref: TechSpec Section 4.1', 'Validation: lint, types, syntax'],
  },
  {
    content: [
      '# TODO: reviewer confirmation required',
      '# Original vendor pivot used dynamic columns.',
      '',
      'def vendor_pivot(source_df):',
      '    return source_df',
    ].join('\n'),
    id: 'vendor-pivot',
    group: 'pyspark',
    name: 'vendor_pivot.py',
    status: 'warning',
    traceability: ['Source: vendor_config.yml', 'Spec ref: Review backlog', 'Validation: needs business confirmation'],
  },
];

export function PipelineDetailPage({
  onBack,
  onOpenAnalysis,
  onOpenArtifacts,
  onOpenDocumentation,
  onOpenFutureState,
  onOpenIngestion,
  onOpenMigrationPlan,
  onOpenReviewGate,
  onOpenWorkflow,
  onRefreshPipeline,
  onResumePipeline,
  onRunPipeline,
  onSubmitHitlDecision,
  phase = 'workflow',
  pipeline,
  reviewGateId,
  reviewGatePhase,
}: PipelineDetailPageProps) {
  useDocumentTitle(`${phaseTitles[phase]} | ${pipeline.name} | Trace2Transform`);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const runHistory = pipeline.state?.pipeline_run_history ?? [];
  const activeErrors = visiblePipelineErrors(pipeline);
  const artifactEntries = useMemo(() => artifactRows(pipeline.artifactRefs), [pipeline.artifactRefs]);
  const currentGateId = pipeline.hitl?.gate_id ?? 'human_gateway';
  const overviewMessage = messageForPipelineDetail(pipeline);
  const overviewTitle = pipeline.status === 'review' || pipeline.hitl?.pending ? 'Waiting for Human Review' : 'Backend Orchestrator';
  const reviewMessage = safeHitlMessage(pipeline.hitl) ?? 'Human review is waiting. Submit a review decision to continue.';
  const canRun = pipeline.status === 'draft' || (!pipeline.backendStatus && pipeline.status !== 'running');
  const canResumeFromDecision = Boolean(
    pipeline.lastDecision?.resume_required &&
      pipeline.lastDecision.next_action === 'call_resume' &&
      !pipeline.hitl?.pending &&
      pipeline.backendStatus === 'PENDING_REVIEW',
  );
  const canResumeStaleRun = !canResumeFromDecision && shouldOfferStaleResume(pipeline, runHistory);
  const canResume = canResumeFromDecision || canResumeStaleRun;
  const resumeButtonLabel = canResumeFromDecision ? 'Resume' : retryResumeLabel(pipeline) ?? 'Resume Stuck Run';
  const workflowStages = buildWorkflowStages(pipeline, runHistory);
  const [streamEvents, setStreamEvents] = useState<PipelineStreamEvent[]>([]);
  const [streamStatus, setStreamStatus] = useState<StreamConnectionStatus>('idle');
  const runHistoryPanelRef = useRef<HTMLElement | null>(null);
  const artifactRefsPanelRef = useRef<HTMLElement | null>(null);
  const [pairedPanelMaxHeight, setPairedPanelMaxHeight] = useState<number | null>(null);
  const streamRefreshTimerRef = useRef<number | null>(null);

  useEffect(() => {
    const setMeasuredHeight = (nextHeight: number | null) => {
      setPairedPanelMaxHeight((currentHeight) => {
        if (nextHeight === null) {
          return currentHeight === null ? currentHeight : null;
        }

        return currentHeight !== null && Math.abs(currentHeight - nextHeight) < 1 ? currentHeight : nextHeight;
      });
    };

    const measurePairedPanelHeights = () => {
      const runHistoryHeight = runHistoryPanelRef.current?.getBoundingClientRect().height ?? null;
      const artifactRefsHeight = artifactRefsPanelRef.current?.getBoundingClientRect().height ?? null;

      if (runHistoryHeight !== null && artifactRefsHeight !== null) {
        setMeasuredHeight(Math.min(runHistoryHeight, artifactRefsHeight));
        return;
      }

      setMeasuredHeight(null);
    };

    measurePairedPanelHeights();

    const targets = [runHistoryPanelRef.current, artifactRefsPanelRef.current].filter(Boolean) as HTMLElement[];
    if (!targets.length) {
      return;
    }

    if (typeof ResizeObserver !== 'undefined') {
      const observer = new ResizeObserver(measurePairedPanelHeights);
      targets.forEach((target) => observer.observe(target));

      return () => observer.disconnect();
    }

    window.addEventListener('resize', measurePairedPanelHeights);

    return () => window.removeEventListener('resize', measurePairedPanelHeights);
  }, [artifactEntries.length, runHistory.length]);

  useEffect(() => {
    const shouldStream = pipeline.status !== 'draft';

    if (!shouldStream || typeof EventSource === 'undefined') {
      setStreamStatus('idle');
      return;
    }

    const source = createPipelineEventsSource(pipeline.id);

    setStreamStatus('connecting');
    setStreamEvents([]);

    const schedulePipelineRefresh = (event: PipelineStreamEvent) => {
      if (!shouldRefreshPipelineFromStreamEvent(event) || streamRefreshTimerRef.current !== null) {
        return;
      }

      streamRefreshTimerRef.current = window.setTimeout(() => {
        streamRefreshTimerRef.current = null;
        void onRefreshPipeline(pipeline.id);
      }, 350);
    };

    const appendEvent = (event: MessageEvent<string>) => {
      try {
        const parsed = JSON.parse(event.data) as PipelineStreamEvent;

        setStreamEvents((currentEvents) => {
          if (currentEvents.some((item) => item.id === parsed.id)) {
            return currentEvents;
          }

          return [...currentEvents, parsed].slice(-100);
        });
        schedulePipelineRefresh(parsed);
      } catch {
        return;
      }
    };

    const closeStream = (event: MessageEvent<string>) => {
      appendEvent(event);
      setStreamStatus('closed');
      source.close();
    };

    source.onopen = () => setStreamStatus('live');
    source.onerror = () => setStreamStatus((currentStatus) => (currentStatus === 'closed' ? currentStatus : 'error'));
    source.addEventListener('pipeline_event', appendEvent);
    source.addEventListener('stream_closed', closeStream);

    return () => {
      source.removeEventListener('pipeline_event', appendEvent);
      source.removeEventListener('stream_closed', closeStream);
      source.close();
      if (streamRefreshTimerRef.current !== null) {
        window.clearTimeout(streamRefreshTimerRef.current);
        streamRefreshTimerRef.current = null;
      }
    };
  }, [onRefreshPipeline, pipeline.id, pipeline.status]);

  const refresh = async () => {
    setIsRefreshing(true);

    try {
      await onRefreshPipeline(pipeline.id);
    } finally {
      setIsRefreshing(false);
    }
  };

  if (phase === 'review-gate') {
    return (
      <ReviewGateView
        onBack={onBack}
        onOpenReviewGate={onOpenReviewGate}
        onOpenWorkflow={onOpenWorkflow}
        onRefresh={refresh}
        onSubmitHitlDecision={onSubmitHitlDecision}
        pipeline={pipeline}
        refreshing={isRefreshing}
        selectedGateId={reviewGateId}
        selectedReviewPhase={normaliseMacroReviewPhase(reviewGatePhase)}
      />
    );
  }

  if (phase !== 'workflow') {
    return (
      <PhaseView
        artifactEntries={artifactEntries}
        onBack={onBack}
        onOpenReviewGate={onOpenReviewGate}
        onOpenWorkflow={onOpenWorkflow}
        onRefresh={refresh}
        phase={phase}
        pipeline={pipeline}
        refreshing={isRefreshing}
        runHistory={runHistory}
      />
    );
  }

  return (
    <div className={styles.page}>
      <Topbar onBack={onBack} onRefresh={refresh} refreshing={isRefreshing} />
      <section className={styles.detail} aria-label="Pipeline detail">
        <div className={styles.detailHeader}>
          <div>
            <h1>{pipeline.name}</h1>
            <p>{pipeline.platform}</p>
          </div>
          <strong className={cn(styles.statusBadge, styles[`${pipeline.status}Badge`])}>{pipeline.statusLabel}</strong>
        </div>

        {pipeline.hitl?.pending ? (
          <section className={styles.actionRequired}>
            <AlertTriangle aria-hidden="true" size={30} />
            <div>
              <strong>Human Review Required</strong>
              <p>{reviewMessage}</p>
            </div>
            <button onClick={() => onOpenReviewGate(currentGateId, normaliseMacroReviewPhase(currentReviewPhase(pipeline)))} type="button">
              Open Review Gate
              <ArrowRight aria-hidden="true" size={20} />
            </button>
          </section>
        ) : null}

        <section className={styles.statusGrid} aria-label="Run status">
          <Metric
            label="Status"
            tone={metricToneForStatus(pipeline.backendStatus ?? pipeline.statusLabel)}
            value={pipeline.backendStatus ? displayRunStatusLabel(pipeline.backendStatus) : 'Not started'}
          />
          <Metric
            label="Review gate"
            tone={reviewGateMetricTone(pipeline)}
            value={reviewGateMetricValue(pipeline)}
          />
          <Metric label="Artifacts" tone={artifactEntries.length ? 'info' : undefined} value={String(artifactEntries.length)} />
          <Metric label="Errors" tone={activeErrors.length ? 'danger' : undefined} value={String(activeErrors.length)} />
        </section>

        <section className={styles.progressPanel} aria-label="Pipeline progress">
          <h2>Pipeline Progress</h2>
          <div className={styles.workflowFlow}>
            {workflowStages.map((stage, index) => {
              const StageIcon = iconForStage(stage.state);
              const onClick = actionForStage(stage, {
                onOpenAnalysis,
                onOpenArtifacts,
                onOpenDocumentation,
                onOpenFutureState,
                onOpenIngestion,
                onOpenMigrationPlan,
                onOpenReviewGate,
              });

              return (
                <div className={styles.workflowStep} key={stage.id}>
                  <button
                    aria-current={stage.state === 'running' ? 'step' : undefined}
                    className={cn(styles.stageCard, styles[`${stage.state}Stage`])}
                    disabled={!onClick}
                    onClick={onClick}
                    type="button"
                  >
                    <span className={styles.stageIcon}>
                      <StageIcon aria-hidden="true" fontSize="inherit" />
                    </span>
                    <span className={styles.stageText}>
                      <strong>{stage.title}</strong>
                      <small>{stage.detail}</small>
                      {stage.meta ? <em>{stage.meta}</em> : null}
                    </span>
                  </button>
                  {index < workflowStages.length - 1 && stage.state !== 'failed' ? (
                    <span
                      className={cn(
                        styles.stageConnector,
                        styles[`${stage.state}Connector`],
                        isWorkflowRowEnd(index) && styles.rowBreakConnector,
                      )}
                      aria-hidden="true"
                    >
                      <ArrowRight size={18} />
                    </span>
                  ) : null}
                </div>
              );
            })}
          </div>
        </section>

        <LiveOutputPanel events={streamEvents} pipeline={pipeline} status={streamStatus} />

        <ErrorPanel errors={activeErrors} />

        <AgentTimingTable events={runHistory} pipeline={pipeline} />

        <section className={styles.splitPanel}>
          <RunHistoryTable events={runHistory} maxPanelHeight={pairedPanelMaxHeight} panelRef={runHistoryPanelRef} />
          <ArtifactTable
            maxPanelHeight={pairedPanelMaxHeight}
            panelRef={artifactRefsPanelRef}
            rows={artifactEntries}
            scrollable={pairedPanelMaxHeight !== null}
            title="Artifact Refs"
          />
        </section>

        <section className={styles.orchestrator}>
          <GitBranch aria-hidden="true" size={28} />
          <div>
            <strong>{overviewTitle}</strong>
            <p>{overviewMessage}</p>
          </div>
        </section>

        <div className={styles.actionBar}>
          {canRun ? (
            <button className={styles.primaryButton} onClick={() => onRunPipeline(pipeline.id)} type="button">
              <Play aria-hidden="true" size={20} />
              Run Pipeline
            </button>
          ) : null}
          {canResume ? (
            <button className={styles.primaryButton} onClick={() => onResumePipeline(pipeline.id)} type="button">
              <RotateCcw aria-hidden="true" size={20} />
              {resumeButtonLabel}
            </button>
          ) : null}
        </div>
      </section>
    </div>
  );
}

function LiveOutputPanel({
  events,
  pipeline,
  status,
}: {
  events: PipelineStreamEvent[];
  pipeline: Pipeline;
  status: StreamConnectionStatus;
}) {
  const newestFirstEventGroups = useMemo(() => groupLiveOutputEvents(events).reverse(), [events]);

  return (
    <section className={styles.liveOutputPanel} aria-label="Live output stream">
      <header>
        <div>
          <Activity aria-hidden="true" size={22} />
          <h2>Live Output</h2>
        </div>
        <span className={cn(styles.streamBadge, styles[streamStatusClass(status, pipeline)])}>
          <Radio aria-hidden="true" size={16} />
          {streamStatusLabel(status, pipeline)}
        </span>
      </header>

      <div className={styles.liveFeed}>
        {newestFirstEventGroups.length ? (
          newestFirstEventGroups.map(({ event }) => (
            <article className={cn(styles.liveEvent, styles[`${eventLevel(event.level)}Event`])} key={event.id}>
              <div>
                <strong>{displayStreamTitle(event)}</strong>
                <time>{event.timestamp ? formatDate(event.timestamp) : 'now'}</time>
              </div>
              <p>{safeStreamEventMessage(event)}</p>
              <small>{displayStreamSource(event)}</small>
            </article>
          ))
        ) : (
          <p className={styles.emptyState}>No live output events yet.</p>
        )}
      </div>
    </section>
  );
}

function PhaseView({
  artifactEntries,
  onBack,
  onOpenReviewGate,
  onOpenWorkflow,
  onRefresh,
  phase,
  pipeline,
  refreshing,
  runHistory,
}: {
  artifactEntries: Array<[string, string]>;
  onBack: () => void;
  onOpenReviewGate: (gateId: string, reviewPhase?: MacroReviewPhase) => void;
  onOpenWorkflow: () => void;
  onRefresh: () => Promise<void>;
  phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>;
  pipeline: Pipeline;
  refreshing: boolean;
  runHistory: PipelineRunEvent[];
}) {
  const agent5Completed = hasNodeStatus(runHistory, 'agent_5', ['COMPLETED']);
  const scopedArtifacts = artifactsForPhase(artifactEntries, phase, agent5Completed);
  const sourceConfigRows = Object.entries(redactSourceCredentials(pipeline.targetConfig.source)).map(
    ([key, value]) => [key, formatValue(value)] as [string, string],
  );
  const execution = phaseExecutionSummary(phase, pipeline, runHistory, scopedArtifacts);
  const tone = phaseToneForExecution(execution);
  const [analysisTab, setAnalysisTab] = useState<AnalysisTab>('summary');
  const [documentationTab, setDocumentationTab] = useState<DocumentationTab>('summary');
  const [selectedArtifactId, setSelectedArtifactId] = useState(artifactPreviews[0].id);
  const [analysisArtifact, setAnalysisArtifact] = useState<AnalysisArtifactState>({
    error: null,
    loading: false,
    package: null,
    ref: null,
  });
  const [agent5Manifest, setAgent5Manifest] = useState<Agent5ManifestState>({
    error: null,
    loading: false,
    manifest: null,
    ref: null,
  });
  const [packageDownloadError, setPackageDownloadError] = useState<string | null>(null);
  const [isDownloadingPackage, setIsDownloadingPackage] = useState(false);
  const artifactRequestCacheRef = useRef(new Map<string, PipelineArtifactContent | Promise<PipelineArtifactContent>>());
  const generatedArtifacts = useMemo(
    () => generatedArtifactPreviews(scopedArtifacts, pipeline, agent5Manifest.manifest),
    [agent5Manifest.manifest, pipeline, scopedArtifacts],
  );
  const selectedArtifact = generatedArtifacts.find((artifact) => artifact.id === selectedArtifactId) ?? generatedArtifacts[0] ?? null;
  const analysisReportRef = pipeline.artifactRefs?.analysis_report_ref ?? null;
  const finalArtifactsRef = agent5Completed ? pipeline.artifactRefs?.final_artifacts_ref ?? null : null;
  const backendRunId = runIdFromArtifactRefs(artifactEntries) ?? pipeline.id;
  const showPhaseContent = execution.state === 'ready' || execution.state === 'review';
  const description = phaseDescription(phase, execution);
  const getCachedArtifact = useCallback(
    (artifactKey: string) => {
      const artifactRef = pipeline.artifactRefs?.[artifactKey] ?? '';
      const cacheKey = `${backendRunId}:${artifactKey}:${artifactRef}`;
      const cached = artifactRequestCacheRef.current.get(cacheKey);

      if (cached) {
        return Promise.resolve(cached);
      }

      const request = getPipelineArtifact(backendRunId, artifactKey)
        .then((artifact) => {
          artifactRequestCacheRef.current.set(cacheKey, artifact);
          return artifact;
        })
        .catch((error: unknown) => {
          artifactRequestCacheRef.current.delete(cacheKey);
          throw error;
        });

      artifactRequestCacheRef.current.set(cacheKey, request);
      return request;
    },
    [backendRunId, pipeline.artifactRefs],
  );
  const setCachedArtifact = useCallback(
    (artifact: PipelineArtifactContent) => {
      artifactRequestCacheRef.current.set(`${backendRunId}:${artifact.artifact_key}:${artifact.artifact_ref}`, artifact);
    },
    [backendRunId],
  );

  useEffect(() => {
    if (phase !== 'analysis' || !analysisReportRef) {
      setAnalysisArtifact({ error: null, loading: false, package: null, ref: analysisReportRef });
      return;
    }

    if (analysisTab === 'summary') {
      setAnalysisArtifact((current) =>
        current.ref === analysisReportRef
          ? current.loading
            ? { ...current, loading: false }
            : current
          : { error: null, loading: false, package: null, ref: analysisReportRef },
      );
      return;
    }

    if (analysisArtifact.ref === analysisReportRef && analysisArtifact.package) {
      return;
    }

    let active = true;
    setAnalysisArtifact((current) => ({
      error: null,
      loading: true,
      package: current.ref === analysisReportRef ? current.package : null,
      ref: analysisReportRef,
    }));

    getCachedArtifact('analysis_report_ref')
      .then((artifact: PipelineArtifactContent) => {
        if (!active) {
          return;
        }

        if (!isRecord(artifact.content)) {
          setAnalysisArtifact({
            error: 'Analyse Code Agent artifact was returned, but it was not a JSON object.',
            loading: false,
            package: null,
            ref: analysisReportRef,
          });
          return;
        }

        setAnalysisArtifact({
          error: null,
          loading: false,
          package: artifact.content,
          ref: artifact.artifact_ref,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setAnalysisArtifact({
          error: error instanceof Error ? error.message : 'Unable to load Analyse Code Agent artifact.',
          loading: false,
          package: null,
          ref: analysisReportRef,
        });
      });

    return () => {
      active = false;
    };
  }, [analysisArtifact.package, analysisArtifact.ref, analysisReportRef, analysisTab, getCachedArtifact, phase]);

  useEffect(() => {
    if (phase !== 'artifacts' || !finalArtifactsRef) {
      setAgent5Manifest({ error: null, loading: false, manifest: null, ref: finalArtifactsRef });
      return;
    }

    if (agent5Manifest.ref === finalArtifactsRef && agent5Manifest.manifest) {
      return;
    }

    let active = true;
    setAgent5Manifest((current) => ({
      error: null,
      loading: true,
      manifest: current.ref === finalArtifactsRef ? current.manifest : null,
      ref: finalArtifactsRef,
    }));

    getCachedArtifact('final_artifacts_ref')
      .then((artifact: PipelineArtifactContent) => {
        if (!active) {
          return;
        }

        if (!isRecord(artifact.content)) {
          setAgent5Manifest({
            error: 'ETL Developer Agent manifest was returned, but it was not a JSON object.',
            loading: false,
            manifest: null,
            ref: finalArtifactsRef,
          });
          return;
        }

        setAgent5Manifest({
          error: null,
          loading: false,
          manifest: artifact.content,
          ref: artifact.artifact_ref,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setAgent5Manifest({
          error: error instanceof Error ? error.message : 'Unable to load ETL Developer Agent manifest.',
          loading: false,
          manifest: null,
          ref: finalArtifactsRef,
        });
      });

    return () => {
      active = false;
    };
  }, [agent5Manifest.manifest, agent5Manifest.ref, finalArtifactsRef, getCachedArtifact, phase]);

  const downloadFinalPackage = useCallback(async () => {
    setIsDownloadingPackage(true);
    setPackageDownloadError(null);

    try {
      const packageDownload = await downloadPipelineFinalPackage(backendRunId);
      downloadBlobFile(packageDownload.filename, packageDownload.blob);
    } catch (error) {
      setPackageDownloadError(error instanceof Error ? error.message : 'Unable to download generated artifacts ZIP.');
    } finally {
      setIsDownloadingPackage(false);
    }
  }, [backendRunId]);

  return (
    <div className={styles.page}>
      <Topbar onBack={onBack} onRefresh={onRefresh} refreshing={refreshing} />
      <Breadcrumb current={phaseTitles[phase]} onBack={onBack} onOpenWorkflow={onOpenWorkflow} pipeline={pipeline} />
      <section className={cn(styles.phasePanel, styles[`${tone}PhasePanel`])}>
        <header className={styles.phaseHeader}>
          <div>
            <h1>{phaseHeading(phase)}</h1>
            {description ? <p>{description}</p> : null}
          </div>
          <div className={styles.phaseHeaderRight}>
            <span className={cn(styles.phaseStateBadge, styles[`${tone}PhaseState`])}>{phaseToneLabel(tone, pipeline)}</span>
            {phase === 'artifacts' ? (
              <div className={styles.headerActions}>
                <button disabled={isDownloadingPackage || !finalArtifactsRef} onClick={() => void downloadFinalPackage()} type="button">
                  <Download aria-hidden="true" size={18} />
                  {isDownloadingPackage ? 'Preparing ZIP' : 'Download All (ZIP)'}
                </button>
              </div>
            ) : null}
          </div>
        </header>

        <PhaseExecutionPanel execution={execution} pipeline={pipeline} />

        {phase === 'artifacts' && packageDownloadError ? <p className={styles.emptyState}>{packageDownloadError}</p> : null}

        {!showPhaseContent ? null : phase === 'analysis' ? (
          <AnalysisReport
            activeTab={analysisTab}
            analysisPackage={analysisArtifact.package}
            artifactError={analysisArtifact.error}
            artifactRefs={scopedArtifacts}
            backendRunId={backendRunId}
            getArtifact={getCachedArtifact}
            onArtifactUpdated={setCachedArtifact}
            onSelectTab={setAnalysisTab}
            pipeline={pipeline}
            runHistory={runHistory.filter((event) => event.node_name === 'agent_1')}
          />
        ) : phase === 'documentation' ? (
          <DocumentationReport
            activeTab={documentationTab}
            artifactRefs={scopedArtifacts}
            backendRunId={backendRunId}
            onSelectTab={setDocumentationTab}
            pipeline={pipeline}
          />
        ) : phase === 'future-state' ? (
          <FutureStateDesign artifactRefs={scopedArtifacts} pipeline={pipeline} />
        ) : phase === 'migration-plan' ? (
          <MigrationPlan artifactRefs={scopedArtifacts} onOpenReviewGate={onOpenReviewGate} pipeline={pipeline} />
        ) : phase === 'artifacts' ? (
          <GeneratedArtifacts
            backendRunId={backendRunId}
            manifestError={agent5Manifest.error}
            manifestLoading={agent5Manifest.loading}
            artifactRefs={scopedArtifacts}
            artifacts={generatedArtifacts}
            onSelectArtifact={setSelectedArtifactId}
            selectedArtifact={selectedArtifact}
          />
        ) : phase === 'ingestion' ? (
          <KeyValueTable rows={sourceConfigRows} title="Source Config" />
        ) : (
          <ArtifactTable emptyMessage={emptyArtifactMessage(phase)} rows={scopedArtifacts} title="Backend Artifact Refs" />
        )}

        {phase !== 'future-state' && phase !== 'migration-plan' && phase !== 'artifacts' ? null : (
          <p className={styles.note}>Backend artifact refs are still shown in this view when the corresponding agent writes them.</p>
        )}
      </section>
    </div>
  );
}

function PhaseExecutionPanel({
  execution,
  pipeline,
}: {
  execution: PhaseExecutionSummary;
  pipeline: Pipeline;
}) {
  if (execution.state === 'ready' || execution.state === 'review') {
    return null;
  }

  if (execution.state === 'running') {
    return (
      <section className={cn(styles.executionPanel, styles.runningExecutionPanel)} aria-live="polite">
        <RefreshCw aria-hidden="true" className={styles.spinIcon} size={28} />
        <div>
          <strong>{phaseTitles[execution.phase]} is running</strong>
          <p>{execution.nodeName ? `${displayNodeLabel(execution.nodeName)} is active. Fresh output will appear here after the backend writes the artifact.` : 'The backend is preparing this step.'}</p>
          <ExecutionEventList events={execution.events} />
        </div>
      </section>
    );
  }

  if (execution.state === 'failed') {
    return (
      <section className={cn(styles.executionPanel, styles.failedExecutionPanel)}>
        <ShieldAlert aria-hidden="true" size={28} />
        <div>
          <strong>{phaseTitles[execution.phase]} failed</strong>
          <p>The backend stopped on this node. The failure log below shows the reason returned by the orchestrator.</p>
          <FailureLogList errors={execution.errors.length ? execution.errors : pipeline.errors ?? []} />
          <ExecutionEventList events={execution.events} />
        </div>
      </section>
    );
  }

  return (
    <section className={cn(styles.executionPanel, styles.waitingExecutionPanel)}>
      <Clock3 aria-hidden="true" size={28} />
      <div>
        <strong>{phaseTitles[execution.phase]} is waiting for its turn</strong>
        <p>
          {execution.nodeName
            ? `${displayNodeLabel(execution.nodeName)} has not started yet. This view will switch to live progress once the orchestrator reaches it.`
            : 'This step has not started yet.'}
        </p>
        {execution.latestEvent ? <ExecutionEventList events={execution.events} /> : null}
      </div>
    </section>
  );
}

function FailureLogList({ errors }: { errors: PipelineErrorRecord[] }) {
  if (!errors.length) {
    return <p className={styles.emptyState}>No backend error record was returned for this node.</p>;
  }

  return (
    <div className={cn(styles.failureLogList, errors.length > 4 ? styles.scrollableFailureLogList : undefined)}>
      {errors.map((error, index) => (
        <article key={`${error.error_type}-${error.timestamp ?? index}`}>
          <header>
            <div>
              <strong>{safePipelineErrorTitle(error)}</strong>
              <small>{displayEnumLabel(error.error_type)}</small>
            </div>
            <span>{error.timestamp ? formatDate(error.timestamp) : 'Time not recorded'}</span>
          </header>
          <p>{safePipelineErrorMessage(error)}</p>
        </article>
      ))}
    </div>
  );
}

function ExecutionEventList({ events }: { events: PipelineRunEvent[] }) {
  const visibleEvents = events.slice(-6);

  if (!visibleEvents.length) {
    return <p className={styles.emptyState}>No run events have been recorded for this node yet.</p>;
  }

  return (
    <div className={styles.executionEventList} aria-label="Node run log">
      {visibleEvents.map((event, index) => (
        <div key={`${event.node_name}-${event.status}-${event.timestamp}-${index}`}>
          <span>{formatDate(event.timestamp)}</span>
          <strong>{displayNodeLabel(event.node_name)} {displayRunEventStatusLabel(event.status)}</strong>
          <span>{displayNodeLabel(event.trigger ?? 'orchestrator')}</span>
        </div>
      ))}
    </div>
  );
}

function AnalysisReport({
  activeTab,
  analysisPackage,
  artifactError,
  artifactRefs,
  backendRunId,
  getArtifact,
  onArtifactUpdated,
  onSelectTab,
  pipeline,
  runHistory,
}: {
  activeTab: AnalysisTab;
  analysisPackage: Record<string, unknown> | null;
  artifactError: string | null;
  artifactRefs: Array<[string, string]>;
  backendRunId: string;
  getArtifact: (key: string) => Promise<PipelineArtifactContent>;
  onArtifactUpdated: (artifact: PipelineArtifactContent) => void;
  onSelectTab: (tab: AnalysisTab) => void;
  pipeline: Pipeline;
  runHistory: PipelineRunEvent[];
}) {
  const pageSize = 8;
  const secondaryPageSize = 5;
  const [confidenceFilter, setConfidenceFilter] = useState('All');
  const [fileFilter, setFileFilter] = useState('All');
  const [kindFilter, setKindFilter] = useState('All');
  const [searchTerm, setSearchTerm] = useState('');
  const [pageIndex, setPageIndex] = useState(0);
  const [businessRulePageIndex, setBusinessRulePageIndex] = useState(0);
  const [warningPageIndex, setWarningPageIndex] = useState(0);
  const [detailModal, setDetailModal] = useState<DetailModalContent | null>(null);
  const [editModal, setEditModal] = useState<ArtifactEditModalContent | null>(null);
  const showFindingFilters = activeTab === 'transformations';
  const metrics = analysisPackage
    ? analysisMetricsForReport(analysisPackage, pipeline)
    : analysisMetricsForPipeline(pipeline, artifactRefs, runHistory);
  const findings = analysisPackage ? analysisFindingsForReport(analysisPackage, pipeline) : analysisFindingsForPipeline(pipeline);
  const businessRules = analysisPackage ? businessRuleItemsForReport(analysisPackage) : businessRuleItems;
  const warnings = analysisPackage ? warningItemsForReport(analysisPackage, pipeline) : warningItems;
  const fileOptions = uniqueValues(findings.map((finding) => baseFileName(finding.file))).slice(0, 12);
  const kindOptions = uniqueValues(findings.map((finding) => finding.kind)).slice(0, 12);
  const filteredFindings = findings.filter((finding) => {
    const matchesConfidence = confidenceFilter === 'All' || finding.confidence === confidenceFilter;
    const matchesFile = fileFilter === 'All' || baseFileName(finding.file) === fileFilter;
    const matchesKind = kindFilter === 'All' || finding.kind === kindFilter;
    const searchable = [finding.id, finding.kind, finding.file, finding.description, finding.sources, finding.targets, finding.pseudocode ?? '']
      .join(' ')
      .toLowerCase();
    const matchesSearch = !searchTerm.trim() || searchable.includes(searchTerm.trim().toLowerCase());

    return matchesConfidence && matchesFile && matchesKind && matchesSearch;
  });
  const pageCount = Math.max(1, Math.ceil(filteredFindings.length / pageSize));
  const safePageIndex = Math.min(pageIndex, pageCount - 1);
  const visibleFindings = filteredFindings.slice(safePageIndex * pageSize, safePageIndex * pageSize + pageSize);
  const firstVisible = filteredFindings.length ? safePageIndex * pageSize + 1 : 0;
  const lastVisible = filteredFindings.length ? firstVisible + visibleFindings.length - 1 : 0;
  const businessRulePage = pagedItems(businessRules, businessRulePageIndex, secondaryPageSize);
  const warningPage = pagedItems(warnings, warningPageIndex, secondaryPageSize);

  useEffect(() => {
    setPageIndex(0);
  }, [activeTab, confidenceFilter, fileFilter, kindFilter, searchTerm]);

  useEffect(() => {
    setBusinessRulePageIndex(0);
    setWarningPageIndex(0);
  }, [activeTab, businessRules.length, warnings.length]);

  const openFindingDetails = async (finding: AnalysisFinding) => {
    setDetailModal({
      body: 'Loading source snippet...',
      meta: finding.evidence,
      title: `${finding.kind} - ${finding.file}`,
    });

    if (!finding.sourceFileId) {
      setDetailModal(findingDetailModal(finding));
      return;
    }

    try {
      const snippet = await getPipelineSourceSnippet(
        backendRunId,
        finding.sourceFileId,
        finding.startLine ?? 1,
        finding.endLine ?? (finding.startLine ?? 1) + 80,
      );

      setDetailModal({
        body: [snippet.content, '', 'Extracted logic:', finding.pseudocode || finding.description].join('\n'),
        meta: [
          ['File', snippet.file_path],
          ['Lines', `${snippet.start_line}-${snippet.end_line}`],
          ...(finding.evidence ?? []),
        ],
        title: `Source: ${snippet.file_path}`,
      });
    } catch (error) {
      setDetailModal({
        ...findingDetailModal(finding),
        body: [
          error instanceof Error ? `Source snippet could not be loaded: ${error.message}` : 'Source snippet could not be loaded.',
          '',
          findingDetailModal(finding).body,
        ].join('\n'),
      });
    }
  };

  const openArtifact = async (key: string) => {
    setDetailModal({
      body: 'Loading artifact...',
      meta: [['Artifact key', key]],
      title: key,
    });

    try {
      const artifact = await getArtifact(key);
      setDetailModal({
        body: typeof artifact.content === 'string' ? artifact.content : JSON.stringify(artifact.content, null, 2),
        format: artifactModalFormat(artifact),
        meta: [
          ['Artifact key', artifact.artifact_key],
          ['Artifact ref', artifact.artifact_ref],
          ['Content type', artifact.content_type],
        ],
        title: artifactNameFromRef(artifact.artifact_key, artifact.artifact_ref),
      });
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load artifact.',
        meta: [['Artifact key', key]],
        title: `Unable to open ${key}`,
      });
    }
  };

  const editArtifact = async (key: string) => {
    setDetailModal({
      body: 'Loading artifact...',
      meta: [['Artifact key', key]],
      title: `Edit ${key}`,
    });

    try {
      const artifact = await getArtifact(key);
      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(
          artifact,
          (body) => updatePipelineArtifact(backendRunId, key, body),
          onArtifactUpdated,
        ),
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load artifact for editing.',
        meta: [['Artifact key', key]],
        title: `Unable to edit ${key}`,
      });
    }
  };

  const downloadArtifactByKey = async (key: string) => {
    setDetailModal({
      body: 'Preparing artifact download...',
      meta: [['Artifact key', key]],
      title: key,
    });

    try {
      const artifact = await getArtifact(key);
      downloadArtifact(artifact, `${pipeline.name}-${key}.${artifactExtensionForRef(artifact.artifact_ref, artifact.content_type)}`);
      setDetailModal(null);
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to download artifact.',
        meta: [['Artifact key', key]],
        title: `Unable to download ${key}`,
      });
    }
  };

  return (
    <div className={styles.analysisReport}>
      <nav className={styles.analysisTabs} aria-label="Analyse Code Agent analysis sections">
        {analysisTabs.map((tab) => (
          <button
            className={activeTab === tab.id ? styles.activeAnalysisTab : undefined}
            key={tab.id}
            onClick={() => onSelectTab(tab.id)}
            type="button"
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {artifactError ? <p className={styles.note}>Using the fallback preview because Analyse Code Agent output could not be loaded: {artifactError}</p> : null}

      {activeTab === 'summary' ? (
        <AnalysisSummary
          artifactRefs={artifactRefs}
          onDownloadArtifact={(key) => void downloadArtifactByKey(key)}
          onEditArtifact={(key) => void editArtifact(key)}
          onViewArtifact={(key) => void openArtifact(key)}
        />
      ) : null}

      {showFindingFilters ? (
        <>
          <div className={styles.analysisMetricGrid}>
            {metrics.map(([label, value]) => (
              <article className={analysisMetricToneClass(label)} key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </article>
            ))}
          </div>
          <div className={styles.analysisFilters}>
            <span>Filter:</span>
            <label>
              Confidence:
              <select onChange={(event) => setConfidenceFilter(event.target.value)} value={confidenceFilter}>
                <option>All</option>
                <option>HIGH</option>
                <option>MEDIUM</option>
                <option>LOW</option>
              </select>
            </label>
            <label>
              File:
              <select onChange={(event) => setFileFilter(event.target.value)} value={fileFilter}>
                <option>All</option>
                {fileOptions.map((file) => (
                  <option key={file}>{file}</option>
                ))}
              </select>
            </label>
            <label>
              Kind:
              <select onChange={(event) => setKindFilter(event.target.value)} value={kindFilter}>
                <option>All</option>
                {kindOptions.map((kind) => (
                  <option key={kind}>{kind}</option>
                ))}
              </select>
            </label>
          </div>
          <label className={styles.analysisSearch}>
            <Search aria-hidden="true" size={20} />
            <input onChange={(event) => setSearchTerm(event.target.value)} placeholder="Search transformations..." value={searchTerm} />
          </label>
          <div className={styles.findingList}>
            {visibleFindings.map((finding) => (
              <article className={cn(styles.findingCard, styles[`finding${finding.confidence}`])} key={finding.id}>
                <span className={styles.confidenceDot} />
                <div>
                  <header>
                    <strong>{finding.confidence}</strong>
                    <span aria-hidden="true">.</span>
                    <b>{finding.kind}</b>
                    <span aria-hidden="true">.</span>
                    <b>{finding.file}</b>
                    {finding.confidence === 'LOW' ? <AlertTriangle aria-hidden="true" size={18} /> : null}
                  </header>
                  <p>{finding.description}</p>
                  <dl>
                    <div>
                      <dt>Sources:</dt>
                      <dd>{finding.sources}</dd>
                    </div>
                    <div>
                      <dt>Targets:</dt>
                      <dd>{finding.targets}</dd>
                    </div>
                    {finding.columns ? (
                      <div>
                        <dt>Columns:</dt>
                        <dd>{finding.columns}</dd>
                      </div>
                    ) : null}
                  </dl>
                  {finding.reviewNote ? (
                    <em>
                      <AlertTriangle aria-hidden="true" size={17} />
                      {finding.reviewNote}
                    </em>
                  ) : null}
                </div>
                <div className={styles.findingActions}>
                  {finding.actions.map((action) => (
                    <button key={action} onClick={() => void openFindingDetails(finding)} type="button">
                      {action}
                    </button>
                  ))}
                </div>
              </article>
            ))}
          </div>
          <footer className={styles.reportPagination}>
            <span>
              Showing {filteredFindings.length ? `${firstVisible}-${lastVisible}` : '0'} of {filteredFindings.length}
            </span>
            <div>
              <button disabled={safePageIndex === 0} onClick={() => setPageIndex((current) => Math.max(0, current - 1))} type="button">
                Prev
              </button>
              <button
                disabled={safePageIndex >= pageCount - 1}
                onClick={() => setPageIndex((current) => Math.min(pageCount - 1, current + 1))}
                type="button"
              >
                Next
              </button>
            </div>
          </footer>
        </>
      ) : null}

      {activeTab === 'business-rules' ? (
        <>
          <div className={styles.analysisList}>
            {businessRulePage.items.map((rule) => (
              <article key={rule}>
                <Check aria-hidden="true" size={20} />
                <p>{rule}</p>
              </article>
            ))}
          </div>
          <PageControls
            currentPage={businessRulePage.pageIndex}
            onPageChange={setBusinessRulePageIndex}
            pageCount={businessRulePage.pageCount}
            pageSize={secondaryPageSize}
            total={businessRules.length}
          />
        </>
      ) : null}

      {activeTab === 'warnings' ? (
        <>
          <div className={styles.analysisList}>
            {warningPage.items.map((warning) => (
              <article key={warning}>
                <AlertTriangle aria-hidden="true" size={20} />
                <p>{warning}</p>
              </article>
            ))}
          </div>
          <PageControls
            currentPage={warningPage.pageIndex}
            onPageChange={setWarningPageIndex}
            pageCount={warningPage.pageCount}
            pageSize={secondaryPageSize}
            total={warnings.length}
          />
        </>
      ) : null}

      {activeTab === 'lineage' ? <LineageGraph analysisPackage={analysisPackage} pipeline={pipeline} /> : null}

      {detailModal ? <DetailModal content={detailModal} onClose={() => setDetailModal(null)} /> : null}
      {editModal ? <ArtifactEditModal content={editModal} onClose={() => setEditModal(null)} /> : null}
    </div>
  );
}

function AnalysisSummary({
  artifactRefs,
  onDownloadArtifact,
  onEditArtifact,
  onViewArtifact,
}: {
  artifactRefs: Array<[string, string]>;
  onDownloadArtifact: (key: string) => void;
  onEditArtifact: (key: string) => void;
  onViewArtifact: (key: string) => void;
}) {
  return (
    <section className={styles.analysisSummary}>
      {artifactRefs.length ? (
        <ArtifactTable
          onDownloadArtifact={onDownloadArtifact}
          onEditArtifact={onEditArtifact}
          onViewArtifact={onViewArtifact}
          rows={artifactRefs}
          title="Analyse Code Agent Artifact Refs"
        />
      ) : (
        <p className={styles.emptyState}>Analyse Code Agent artifact refs are not available yet.</p>
      )}
    </section>
  );
}

function LineageGraph({
  analysisPackage,
  pipeline,
}: {
  analysisPackage: Record<string, unknown> | null;
  pipeline: Pipeline;
}) {
  const preview = lineagePreviewForReport(analysisPackage, pipeline);
  const mermaidSource = mermaidForReport(analysisPackage, preview);
  const stepDetails = lineageStepDetailsForReport(analysisPackage);
  const [zoom, setZoom] = useState(1);
  const [modal, setModal] = useState<DetailModalContent | null>(null);
  const [renderedSvg, setRenderedSvg] = useState('');
  const [renderError, setRenderError] = useState('');

  useEffect(() => {
    let cancelled = false;
    const renderId = `agent-1-lineage-${Math.abs(hashString(mermaidSource))}`;

    mermaidRenderer.initialize({
      flowchart: {
        curve: 'basis',
        htmlLabels: false,
        nodeSpacing: 44,
        rankSpacing: 64,
        useMaxWidth: true,
      },
      securityLevel: 'strict',
      startOnLoad: false,
      theme: 'base',
      themeVariables: {
        edgeLabelBackground: '#ffffff',
        fontFamily: 'Inter, Arial, sans-serif',
        lineColor: '#64748b',
        mainBkg: '#ffffff',
        nodeBorder: '#94a3b8',
        primaryColor: '#eff6ff',
        primaryTextColor: '#0f172a',
        tertiaryColor: '#ecfdf5',
      },
    });

    void mermaidRenderer
      .render(renderId, mermaidSource)
      .then(({ svg }) => {
        if (!cancelled) {
          setRenderedSvg(svg);
          setRenderError('');
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setRenderedSvg('');
          setRenderError(error instanceof Error ? error.message : 'Mermaid diagram could not be rendered.');
        }
      });

    return () => {
      cancelled = true;
    };
  }, [mermaidSource]);

  return (
    <section className={styles.lineageGraphPanel} aria-label="Data lineage graph">
      <header className={styles.lineageGraphHeader}>
        <h2>Data Lineage Graph</h2>
        <div>
          <button aria-label="Zoom in" onClick={() => setZoom((current) => Math.min(1.25, Number((current + 0.1).toFixed(2))))} type="button">
            +
          </button>
          <button aria-label="Zoom out" onClick={() => setZoom((current) => Math.max(0.75, Number((current - 0.1).toFixed(2))))} type="button">
            -
          </button>
          <button onClick={() => setZoom(1)} type="button">Reset</button>
          <span className={styles.zoomValue}>{Math.round(zoom * 100)}%</span>
        </div>
      </header>
      <div className={styles.mermaidPanel}>
        <header>
          <strong>Mermaid Diagram</strong>
          <span>{renderError ? 'Showing Mermaid source because rendering failed.' : 'Extracted source-to-target flow with transformation rules.'}</span>
        </header>
        {renderedSvg ? (
          <div
            className={styles.mermaidDiagram}
            dangerouslySetInnerHTML={{ __html: renderedSvg }}
            style={{ transform: `scale(${zoom})` }}
          />
        ) : (
          <pre className={styles.mermaidCode} style={{ fontSize: `${zoom}rem` }}>
            <code>{mermaidSource}</code>
          </pre>
        )}
        {renderError ? <p className={styles.note}>{renderError}</p> : null}
      </div>
      {stepDetails.length ? (
        <section className={styles.lineageLogicPanel} aria-label="Extracted transformation logic">
          <header>
            <strong>Extracted Transformation Logic</strong>
          </header>
          <div>
            {stepDetails.slice(0, 8).map((step) => (
              <article key={step.id}>
                <span>{step.operation}</span>
                <strong>{step.logic}</strong>
                <small>
                  {step.source} to {step.target}
                </small>
              </article>
            ))}
          </div>
        </section>
      ) : null}
      <footer className={styles.lineageFooter}>
        <button onClick={() => exportMermaidPng(mermaidSource, pipeline.name)} type="button">
          <Download aria-hidden="true" size={18} />
          Export as PNG
        </button>
        <button
          onClick={() => {
            downloadTextFile(`${pipeline.name}-lineage.mmd`, mermaidSource, 'text/plain;charset=utf-8');
            setModal({ body: mermaidSource, format: 'code', title: 'Mermaid Export' });
          }}
          type="button"
        >
          <Code2 aria-hidden="true" size={18} />
          Export as Mermaid
        </button>
      </footer>
      {modal ? <DetailModal content={modal} onClose={() => setModal(null)} /> : null}
    </section>
  );
}

function DocumentationReport({
  activeTab,
  artifactRefs,
  backendRunId,
  onSelectTab,
  pipeline,
}: {
  activeTab: DocumentationTab;
  artifactRefs: Array<[string, string]>;
  backendRunId: string;
  onSelectTab: (tab: DocumentationTab) => void;
  pipeline: Pipeline;
}) {
  const artifactRefsKey = artifactRefs.map(([key, value]) => `${key}\u0000${value}`).join('\u0001');
  const artifactRefMap = useMemo(() => artifactRefsKeyToMap(artifactRefsKey), [artifactRefsKey]);
  const visibleArtifactRefs = useMemo(() => markdownArtifactRows(artifactRefs), [artifactRefs]);
  const documentPaneRef = useRef<HTMLElement | null>(null);
  const [detailModal, setDetailModal] = useState<DetailModalContent | null>(null);
  const [editModal, setEditModal] = useState<ArtifactEditModalContent | null>(null);
  const [documentArtifacts, setDocumentArtifacts] = useState<Record<DocumentationDocumentTab, DocumentationDocumentState>>(() =>
    emptyDocumentationDocumentState(),
  );
  const activeDocumentTab: DocumentationDocumentTab | null = activeTab === 'summary' ? null : activeTab;
  const activeDocument = activeDocumentTab ? documentArtifacts[activeDocumentTab] : null;
  const activeDocumentArtifactKey = activeDocumentTab ? documentationArtifactKeys[activeDocumentTab] : null;
  const activeDocumentHeadingPrefix = activeDocumentTab ? `agent2-${activeDocumentTab}` : undefined;
  const activeDocumentToc = useMemo(() => markdownTocFromContent(activeDocument?.body ?? ''), [activeDocument?.body]);

  useEffect(() => {
    let active = true;
    const nextState = emptyDocumentationDocumentState();

    (Object.keys(documentationArtifactKeys) as DocumentationDocumentTab[]).forEach((tab) => {
      const artifactKey = documentationArtifactKeys[tab];

      nextState[tab] = artifactRefMap.get(artifactKey)
        ? {
            artifact: null,
            body: '',
            error: null,
            loading: true,
          }
        : {
            artifact: null,
            body: '',
            error: `${readableLabel(artifactKey)} is not available yet.`,
            loading: false,
          };
    });

    setDocumentArtifacts(nextState);

    (Object.keys(documentationArtifactKeys) as DocumentationDocumentTab[]).forEach((tab) => {
      const artifactKey = documentationArtifactKeys[tab];

      if (!artifactRefMap.get(artifactKey)) {
        return;
      }

      getPipelineArtifact(backendRunId, artifactKey)
        .then((artifact) => {
          if (!active) {
            return;
          }

          setDocumentArtifacts((current) => ({
            ...current,
            [tab]: {
              artifact,
              body: artifactContentText(artifact),
              error: null,
              loading: false,
            },
          }));
        })
        .catch((error: unknown) => {
          if (!active) {
            return;
          }

          setDocumentArtifacts((current) => ({
            ...current,
            [tab]: {
              artifact: null,
              body: '',
              error: error instanceof Error ? error.message : `Unable to load ${readableLabel(artifactKey)}.`,
              loading: false,
            },
          }));
        });
    });

    return () => {
      active = false;
    };
  }, [artifactRefMap, backendRunId]);

  const openArtifact = async (key: string) => {
    setDetailModal({
      body: 'Loading artifact...',
      meta: [['Artifact key', key]],
      title: key,
    });

    try {
      const artifact = await getPipelineArtifact(backendRunId, key);
      setDetailModal({
        body: typeof artifact.content === 'string' ? artifact.content : JSON.stringify(artifact.content, null, 2),
        format: artifactModalFormat(artifact),
        meta: [
          ['Artifact key', artifact.artifact_key],
          ['Artifact ref', artifact.artifact_ref],
          ['Content type', artifact.content_type],
        ],
        title: artifactNameFromRef(artifact.artifact_key, artifact.artifact_ref),
      });
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load artifact.',
        meta: [['Artifact key', key]],
        title: `Unable to open ${key}`,
      });
    }
  };

  const downloadArtifactByKey = async (key: string) => {
    try {
      const artifact = await getPipelineArtifact(backendRunId, key);
      downloadArtifact(artifact, `${pipeline.name}-${key}.${artifactExtensionForRef(artifact.artifact_ref, artifact.content_type)}`);
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : `Unable to download ${readableLabel(key)}.`,
        meta: [['Artifact key', key]],
        title: `Unable to download ${key}`,
      });
    }
  };

  const updateDocumentArtifactState = (artifact: PipelineArtifactContent) => {
    const matchedEntry = (Object.entries(documentationArtifactKeys) as Array<[DocumentationDocumentTab, string]>).find(
      ([, artifactKey]) => artifactKey === artifact.artifact_key,
    );

    if (!matchedEntry) {
      return;
    }

    const [tab] = matchedEntry;

    setDocumentArtifacts((current) => ({
      ...current,
      [tab]: {
        artifact,
        body: artifactContentText(artifact),
        error: null,
        loading: false,
      },
    }));
  };

  const editArtifact = async (key: string) => {
    setDetailModal({
      body: 'Loading artifact...',
      meta: [['Artifact key', key]],
      title: `Edit ${readableLabel(key)}`,
    });

    try {
      const artifact = await getPipelineArtifact(backendRunId, key);
      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(
          artifact,
          (body) => updatePipelineArtifact(backendRunId, key, body),
          updateDocumentArtifactState,
        ),
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : `Unable to load ${readableLabel(key)} for editing.`,
        meta: [['Artifact key', key]],
        title: `Unable to edit ${key}`,
      });
    }
  };

  const downloadActiveDocument = () => {
    if (!activeDocumentArtifactKey) {
      return;
    }

    if (activeDocument?.artifact) {
      const artifact = activeDocument.artifact;
      downloadArtifact(artifact, `${pipeline.name}-${activeDocumentArtifactKey}.${artifactExtensionForRef(artifact.artifact_ref, artifact.content_type)}`);
      return;
    }

    void downloadArtifactByKey(activeDocumentArtifactKey);
  };

  const scrollToDocumentSection = (headingId: string) => {
    const pane = documentPaneRef.current;
    const target = pane?.querySelector<HTMLElement>(`[data-heading-id="${headingId}"]`);

    if (!pane || !target) {
      return;
    }

    const paneRect = pane.getBoundingClientRect();
    const targetRect = target.getBoundingClientRect();
    const top = pane.scrollTop + targetRect.top - paneRect.top - 16;

    pane.scrollTo({
      behavior: 'smooth',
      top: Math.max(top, 0),
    });
  };

  return (
    <div className={styles.documentationReport}>
      <section className={styles.documentationWorkspace} aria-label="Document Code Agent generated documentation">
        <nav className={styles.documentationTabs} aria-label="Documentation sections">
          {documentationTabs.map((tab) => {
            const TabIcon = tab.id === 'summary' ? Folder : tab.id === 'technical' ? FileText : ListChecks;

            return (
              <button
                className={activeTab === tab.id ? styles.activeDocumentationTab : undefined}
                key={tab.id}
                onClick={() => onSelectTab(tab.id)}
                type="button"
              >
                <TabIcon aria-hidden="true" size={22} />
                {tab.label}
              </button>
            );
          })}
        </nav>

        <div
          className={cn(
            styles.documentationBody,
            activeTab === 'summary' && styles.documentationSummaryBody,
          )}
        >
          {activeTab !== 'summary' ? (
            <aside className={styles.documentationToc}>
              <h2>Table of Contents</h2>
              {activeDocument?.loading ? <p className={styles.emptyState}>Loading sections...</p> : null}
              {!activeDocument?.loading && activeDocumentToc.length ? (
                <ol>
                  {activeDocumentToc.map((item) => (
                    <li className={styles[`tocLevel${item.level}`]} key={`${item.id}-${item.label}`}>
                      <button onClick={() => scrollToDocumentSection(item.id)} type="button">
                        {item.label}
                      </button>
                    </li>
                  ))}
                </ol>
              ) : null}
              {!activeDocument?.loading && !activeDocumentToc.length ? (
                <p className={styles.emptyState}>No document sections found.</p>
              ) : null}
              {activeDocumentArtifactKey ? (
                <div className={styles.docDecisionActions}>
                  <button onClick={() => void editArtifact(activeDocumentArtifactKey)} type="button">
                    <Pencil aria-hidden="true" size={18} />
                    Edit Markdown
                  </button>
                  <button onClick={downloadActiveDocument} type="button">
                    <Download aria-hidden="true" size={19} />
                    Download Markdown
                  </button>
                </div>
              ) : null}
            </aside>
          ) : null}

          <article
            className={cn(styles.documentPane, activeTab === 'summary' && styles.documentationSummaryPane)}
            ref={documentPaneRef}
          >
            {activeTab === 'summary' ? (
              <ArtifactTable
                emptyMessage="Document Code Agent artifact refs are not available yet."
                onDownloadArtifact={(key) => void downloadArtifactByKey(key)}
                onEditArtifact={(key) => void editArtifact(key)}
                onViewArtifact={(key) => void openArtifact(key)}
                rows={visibleArtifactRefs}
                title="Document Code Agent Artifact Refs"
              />
            ) : null}

            {activeDocument ? (
              <>
                {activeDocument.loading ? <p className={styles.emptyState}>Loading generated document...</p> : null}
                {activeDocument.error ? <p className={styles.emptyState}>{activeDocument.error}</p> : null}
                {activeDocument.body ? (
                  <MarkdownPreview headingPrefix={activeDocumentHeadingPrefix} markdown={activeDocument.body} searchTerm="" />
                ) : null}
                {activeDocument.body ? (
                  <footer className={styles.documentFooter}>
                    {activeDocumentArtifactKey ? (
                      <button onClick={() => void editArtifact(activeDocumentArtifactKey)} type="button">
                        <Pencil aria-hidden="true" size={18} />
                        Edit Markdown
                      </button>
                    ) : null}
                    <button onClick={downloadActiveDocument} type="button">
                      <Download aria-hidden="true" size={18} />
                      Download Markdown
                    </button>
                  </footer>
                ) : null}
              </>
            ) : null}
          </article>
        </div>
      </section>

      {detailModal ? <DetailModal content={detailModal} onClose={() => setDetailModal(null)} /> : null}
      {editModal ? <ArtifactEditModal content={editModal} onClose={() => setEditModal(null)} /> : null}
    </div>
  );
}

function FutureStateDesign({
  artifactRefs,
  pipeline,
}: {
  artifactRefs: Array<[string, string]>;
  pipeline: Pipeline;
}) {
  const futureStateRef = pipeline.artifactRefs?.future_state_brief_ref ?? artifactRefs.find(([key]) => key === 'future_state_brief_ref')?.[1] ?? null;
  const backendRunId =
    runIdFromArtifactRefs(artifactRefs) ??
    (futureStateRef ? runIdFromArtifactRefs([['future_state_brief_ref', futureStateRef]]) : null) ??
    pipeline.id;
  const futureStatePaneRef = useRef<HTMLElement | null>(null);
  const [activeTab, setActiveTab] = useState<FutureStateTab>('summary');
  const initialFutureStateMarkdownRef = futureStateRef ? futureStateSiblingRef(futureStateRef, 'future_state_brief.md') : null;
  const [futureStateArtifact, setFutureStateArtifact] = useState<FutureStateBriefState>(() => ({
    brief: null,
    error: null,
    loading: Boolean(futureStateRef),
    ref: futureStateRef,
  }));
  const [futureStateMarkdown, setFutureStateMarkdown] = useState<FutureStateMarkdownState>(() => ({
    artifact: null,
    body: '',
    error: null,
    loading: Boolean(futureStateRef),
    ref: initialFutureStateMarkdownRef,
  }));
  const [detailModal, setDetailModal] = useState<DetailModalContent | null>(null);
  const [editModal, setEditModal] = useState<ArtifactEditModalContent | null>(null);
  const futureStateOutputs = useMemo(
    () => futureStateOutputArtifacts(futureStateRef, artifactRefs),
    [artifactRefs, futureStateRef],
  );
  const futureStateMarkdownRef = useMemo(
    () => (futureStateRef ? futureStateSiblingRef(futureStateRef, 'future_state_brief.md') : null),
    [futureStateRef],
  );
  const markdownOutput = futureStateOutputs.find((output) => output.artifactKey === 'future_state_brief_markdown_ref') ?? null;
  const targetOptions = futureStateArtifact.brief ? targetOptionsForFutureStateBrief(futureStateArtifact.brief) : [];
  const estimates = futureStateArtifact.brief ? sizingEstimatesForFutureStateBrief(futureStateArtifact.brief) : [];
  const redesignItems = futureStateArtifact.brief ? redesignItemsForFutureStateBrief(futureStateArtifact.brief) : [];
  const risks = futureStateArtifact.brief ? riskRegisterForFutureStateBrief(futureStateArtifact.brief) : [];
  const futureStateToc = useMemo(() => markdownTocFromContent(futureStateMarkdown.body), [futureStateMarkdown.body]);

  useEffect(() => {
    if (!futureStateRef) {
      setFutureStateArtifact({ brief: null, error: null, loading: false, ref: null });
      return;
    }

    let active = true;
    setFutureStateArtifact((current) => ({
      brief: current.ref === futureStateRef ? current.brief : null,
      error: null,
      loading: true,
      ref: futureStateRef,
    }));

    getPipelineArtifact(backendRunId, 'future_state_brief_ref')
      .then((artifact) => {
        if (!active) {
          return;
        }

        if (!isRecord(artifact.content)) {
          setFutureStateArtifact({
            brief: null,
            error: 'Business Analysis & Future-State Agent artifact was returned, but it was not a JSON object.',
            loading: false,
            ref: artifact.artifact_ref,
          });
          return;
        }

        setFutureStateArtifact({
          brief: artifact.content,
          error: null,
          loading: false,
          ref: artifact.artifact_ref,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setFutureStateArtifact({
          brief: null,
          error: error instanceof Error ? error.message : 'Unable to load Business Analysis & Future-State Agent future-state brief.',
          loading: false,
          ref: futureStateRef,
        });
      });

    return () => {
      active = false;
    };
  }, [backendRunId, futureStateRef]);

  useEffect(() => {
    if (!futureStateMarkdownRef) {
      setFutureStateMarkdown({
        artifact: null,
        body: '',
        error: 'Future-state markdown is not available yet.',
        loading: false,
        ref: null,
      });
      return;
    }

    let active = true;
    setFutureStateMarkdown((current) => ({
      artifact: current.ref === futureStateMarkdownRef ? current.artifact : null,
      body: current.ref === futureStateMarkdownRef ? current.body : '',
      error: null,
      loading: true,
      ref: futureStateMarkdownRef,
    }));

    getPipelineArtifactByRef(backendRunId, futureStateMarkdownRef, 'future_state_brief_markdown_ref')
      .then((artifact) => {
        if (!active) {
          return;
        }

        setFutureStateMarkdown({
          artifact,
          body: artifactContentText(artifact),
          error: null,
          loading: false,
          ref: artifact.artifact_ref,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setFutureStateMarkdown({
          artifact: null,
          body: '',
          error: error instanceof Error ? error.message : 'Unable to load Business Analysis & Future-State Agent future-state markdown.',
          loading: false,
          ref: futureStateMarkdownRef,
        });
      });

    return () => {
      active = false;
    };
  }, [backendRunId, futureStateMarkdownRef]);

  const loadFutureStateOutput = (output: FutureStateOutputArtifact) => {
    if (!output.artifactRef) {
      throw new Error(`${output.label} is not available yet.`);
    }

    return getPipelineArtifactByRef(backendRunId, output.artifactRef, output.artifactKey);
  };

  const openOutputArtifact = async (output: FutureStateOutputArtifact) => {
    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', output.artifactKey],
        ['Artifact ref', output.artifactRef],
      ],
      title: output.label,
    });

    try {
      const artifact = await loadFutureStateOutput(output);
      setDetailModal({
        body: artifactContentText(artifact),
        format: artifactModalFormat(artifact),
        meta: [
          ['Artifact key', artifact.artifact_key],
          ['Artifact ref', artifact.artifact_ref],
          ['Content type', artifact.content_type],
        ],
        title: artifactNameFromRef(artifact.artifact_key, artifact.artifact_ref),
      });
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load artifact.',
        meta: [
          ['Artifact key', output.artifactKey],
          ['Artifact ref', output.artifactRef],
        ],
        title: `Unable to open ${output.label}`,
      });
    }
  };

  const editOutputArtifact = async (output: FutureStateOutputArtifact) => {
    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', output.artifactKey],
        ['Artifact ref', output.artifactRef],
      ],
      title: `Edit ${output.label}`,
    });

    try {
      const artifact = await loadFutureStateOutput(output);
      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(
          artifact,
          (body) => updatePipelineArtifactByRef(backendRunId, output.artifactRef, output.artifactKey, body),
          (updatedArtifact) => {
            if (futureStateMarkdown.ref === updatedArtifact.artifact_ref) {
              setFutureStateMarkdown({
                artifact: updatedArtifact,
                body: artifactContentText(updatedArtifact),
                error: null,
                loading: false,
                ref: updatedArtifact.artifact_ref,
              });
            }
          },
        ),
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load artifact for editing.',
        meta: [
          ['Artifact key', output.artifactKey],
          ['Artifact ref', output.artifactRef],
        ],
        title: `Unable to edit ${output.label}`,
      });
    }
  };

  const downloadOutputArtifact = async (output: FutureStateOutputArtifact) => {
    try {
      const artifact = await loadFutureStateOutput(output);
      downloadArtifact(artifact, `${pipeline.name}-${output.artifactKey}.${artifactExtensionForRef(artifact.artifact_ref, artifact.content_type)}`);
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : `Unable to download ${output.label}.`,
        meta: [
          ['Artifact key', output.artifactKey],
          ['Artifact ref', output.artifactRef],
        ],
        title: `Unable to download ${output.label}`,
      });
    }
  };

  const downloadFutureStateMarkdown = () => {
    if (futureStateMarkdown.artifact) {
      const artifact = futureStateMarkdown.artifact;
      downloadArtifact(artifact, `${pipeline.name}-future-state-brief.${artifactExtensionForRef(artifact.artifact_ref, artifact.content_type)}`);
      return;
    }

    if (markdownOutput) {
      void downloadOutputArtifact(markdownOutput);
    }
  };

  const scrollToFutureStateSection = (headingId: string) => {
    const pane = futureStatePaneRef.current;
    const target = pane?.querySelector<HTMLElement>(`[data-heading-id="${headingId}"]`);

    if (!pane || !target) {
      return;
    }

    const paneRect = pane.getBoundingClientRect();
    const targetRect = target.getBoundingClientRect();
    const top = pane.scrollTop + targetRect.top - paneRect.top - 16;

    pane.scrollTo({
      behavior: 'smooth',
      top: Math.max(top, 0),
    });
  };

  return (
    <div className={styles.documentationReport}>
      <section className={styles.documentationWorkspace} aria-label="Business Analysis & Future-State Agent future-state outputs">
        <nav className={styles.documentationTabs} aria-label="Business Analysis & Future-State Agent sections">
          {futureStateTabs.map((tab) => {
            const TabIcon = tab.id === 'summary' ? Folder : FileText;

            return (
              <button
                className={activeTab === tab.id ? styles.activeDocumentationTab : undefined}
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                type="button"
              >
                <TabIcon aria-hidden="true" size={22} />
                {tab.label}
              </button>
            );
          })}
        </nav>

        <div
          className={cn(
            styles.documentationBody,
            activeTab === 'summary' && styles.documentationSummaryBody,
            activeTab === 'brief' && styles.futureStateBriefBody,
          )}
        >
          {activeTab === 'brief' ? (
            <aside className={styles.documentationToc}>
              <h2>Table of Contents</h2>
              {futureStateMarkdown.loading ? <p className={styles.emptyState}>Loading sections...</p> : null}
              {!futureStateMarkdown.loading && futureStateToc.length ? (
                <ol>
                  {futureStateToc.map((item) => (
                    <li className={styles[`tocLevel${item.level}`]} key={`${item.id}-${item.label}`}>
                      <button onClick={() => scrollToFutureStateSection(item.id)} type="button">
                        {item.label}
                      </button>
                    </li>
                  ))}
                </ol>
              ) : null}
              {!futureStateMarkdown.loading && !futureStateToc.length ? (
                <p className={styles.emptyState}>No brief sections found.</p>
              ) : null}
              {markdownOutput || futureStateMarkdown.artifact ? (
                <div className={styles.docDecisionActions}>
                  {markdownOutput ? (
                    <button onClick={() => void editOutputArtifact(markdownOutput)} type="button">
                      <Pencil aria-hidden="true" size={18} />
                      Edit Markdown
                    </button>
                  ) : null}
                  <button onClick={downloadFutureStateMarkdown} type="button">
                    <Download aria-hidden="true" size={19} />
                    Download Markdown
                  </button>
                </div>
              ) : null}
            </aside>
          ) : null}

          <article
            className={cn(styles.documentPane, activeTab === 'summary' && styles.documentationSummaryPane)}
            ref={futureStatePaneRef}
          >
            {activeTab === 'summary' ? (
              <>
                {futureStateArtifact.loading ? <p className={styles.emptyState}>Loading Business Analysis & Future-State Agent future-state brief...</p> : null}
                {futureStateArtifact.error ? (
                  <p className={styles.note}>Business Analysis & Future-State Agent artifact could not be loaded: {futureStateArtifact.error}</p>
                ) : null}

                <section className={styles.futureStateSummaryHeader}>
                  <div>
                    <h2>Business Analysis & Future-State Agent Output Files</h2>
                    <p>Markdown files written under the business analysis agent output folder for this run.</p>
                  </div>
                  <div className={styles.futureStateSummaryStats} aria-label="Business Analysis & Future-State Agent output summary">
                    <span>{futureStateOutputs.length} files</span>
                    <span>{risks.length} risks</span>
                    <span>{redesignItems.length} redesign flags</span>
                  </div>
                </section>

                {futureStateOutputs.length ? (
                  <div className={styles.artifactList}>
                    {futureStateOutputs.map((output) => (
                      <article key={`${output.artifactKey}-${output.artifactRef}`}>
                        <FileText aria-hidden="true" size={24} />
                        <div>
                          <strong>{output.label}</strong>
                          <span>{output.description}</span>
                          <small>{output.artifactRef}</small>
                        </div>
                        <div className={styles.artifactActions}>
                          <button onClick={() => void openOutputArtifact(output)} type="button">
                            <Eye aria-hidden="true" size={17} />
                            View
                          </button>
                          {isMarkdownArtifactRef(output.artifactKey, output.artifactRef) ? (
                            <button onClick={() => void editOutputArtifact(output)} type="button">
                              <Pencil aria-hidden="true" size={17} />
                              Edit
                            </button>
                          ) : null}
                          <button onClick={() => void downloadOutputArtifact(output)} type="button">
                            <Download aria-hidden="true" size={17} />
                            Download
                          </button>
                        </div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <p className={styles.emptyState}>No Business Analysis & Future-State Agent output files are available yet.</p>
                )}

                <section className={styles.richSection}>
                  <h2>Ranked Target Options</h2>
                  <div className={cn(styles.stackTable, styles.targetOptionTable)} role="table" aria-label="Ranked target options">
                    <div role="row">
                      <strong role="columnheader">Rank</strong>
                      <strong role="columnheader">Option</strong>
                      <strong role="columnheader">Services</strong>
                      <strong role="columnheader">Rationale</strong>
                    </div>
                    {targetOptions.map((option) => (
                      <div key={`${option.rank}-${option.optionName}`} role="row">
                        <span role="cell">{option.rank}</span>
                        <span role="cell">{option.optionName}</span>
                        <span role="cell">{option.services}</span>
                        <span role="cell">{option.rationale}</span>
                      </div>
                    ))}
                  </div>
                  {!futureStateArtifact.loading && !targetOptions.length ? (
                    <p className={styles.emptyState}>No ranked target options found in the Business Analysis & Future-State Agent brief.</p>
                  ) : null}
                </section>

                <section className={styles.richSection}>
                  <h2>Sizing Assumptions</h2>
                  <ul className={styles.compactList}>
                    {estimates.map((estimate) => (
                      <li key={estimate}>{estimate}</li>
                    ))}
                  </ul>
                  {!futureStateArtifact.loading && !estimates.length ? (
                    <p className={styles.emptyState}>No sizing assumptions found in the Business Analysis & Future-State Agent brief.</p>
                  ) : null}
                </section>

                <section className={styles.richSection}>
                  <h2>
                    <RefreshCw aria-hidden="true" size={20} />
                    Redesign Flags ({redesignItems.length})
                  </h2>
                  <div className={styles.redesignList}>
                    {redesignItems.map(([issue, recommendation]) => (
                      <article key={issue}>
                        <div className={styles.redesignIssue}>
                          <AlertTriangle aria-hidden="true" size={18} />
                          <div>
                            <span>Issue</span>
                            <strong>{issue}</strong>
                          </div>
                        </div>
                        <div className={styles.redesignRecommendation}>
                          <span>Recommendation</span>
                          <p>{recommendation}</p>
                        </div>
                      </article>
                    ))}
                  </div>
                  {!futureStateArtifact.loading && !redesignItems.length ? (
                    <p className={styles.emptyState}>No redesign flags found in the Business Analysis & Future-State Agent brief.</p>
                  ) : null}
                </section>

                <section className={styles.richSection}>
                  <h2>
                    <ListChecks aria-hidden="true" size={20} />
                    Migration Risk Register ({risks.length})
                  </h2>
                  <div className={styles.riskTable}>
                    {risks.map(([level, risk]) => (
                      <article className={styles[`risk${level}`]} key={`${level}-${risk}`}>
                        <span>{level}</span>
                        <strong>{risk}</strong>
                      </article>
                    ))}
                  </div>
                  {!futureStateArtifact.loading && !risks.length ? (
                    <p className={styles.emptyState}>No risk records found in the Business Analysis & Future-State Agent brief.</p>
                  ) : null}
                </section>
              </>
            ) : null}

            {activeTab === 'brief' ? (
              <>
                {futureStateMarkdown.loading ? <p className={styles.emptyState}>Loading future-state brief...</p> : null}
                {futureStateMarkdown.error ? <p className={styles.emptyState}>{futureStateMarkdown.error}</p> : null}
                {futureStateMarkdown.body ? (
                  <MarkdownPreview headingPrefix="agent3-future-state" markdown={futureStateMarkdown.body} searchTerm="" />
                ) : null}
                {futureStateMarkdown.body ? (
                  <footer className={styles.documentFooter}>
                    {markdownOutput ? (
                      <button onClick={() => void editOutputArtifact(markdownOutput)} type="button">
                        <Pencil aria-hidden="true" size={18} />
                        Edit Markdown
                      </button>
                    ) : null}
                    <button onClick={downloadFutureStateMarkdown} type="button">
                      <Download aria-hidden="true" size={18} />
                      Download Markdown
                    </button>
                  </footer>
                ) : null}
              </>
            ) : null}
          </article>
        </div>
      </section>

      {detailModal ? <DetailModal content={detailModal} onClose={() => setDetailModal(null)} /> : null}
      {editModal ? <ArtifactEditModal content={editModal} onClose={() => setEditModal(null)} /> : null}
    </div>
  );
}

function MigrationPlan({
  artifactRefs,
  onOpenReviewGate,
  pipeline,
}: {
  artifactRefs: Array<[string, string]>;
  onOpenReviewGate: (gateId: string, reviewPhase?: MacroReviewPhase) => void;
  pipeline: Pipeline;
}) {
  const reviewArtifacts = visibleReviewArtifacts(pipeline.hitl?.gate_id === 'agent_4_review' ? pipeline.hitl.review_artifacts : []);
  const draftPlanArtifact = reviewArtifactByType(reviewArtifacts, 'agent_4_draft_plan');
  const draftManifestArtifact = reviewArtifactByType(reviewArtifacts, 'agent_4_review_manifest');
  const draftRefsKey = [draftPlanArtifact?.artifact_ref ?? '', draftManifestArtifact?.artifact_ref ?? ''].join('|');
  const hasDraftReview = Boolean(draftPlanArtifact || draftManifestArtifact);
  const backendRunId = runIdFromArtifactRefs(artifactRefs) ?? pipeline.id;
  const finalRefsKey = artifactRefs.map(([key, ref]) => `${key}\u0000${ref}`).join('\u0001');
  const finalArtifactRefMap = useMemo(() => artifactRefsKeyToMap(finalRefsKey), [finalRefsKey]);
  const [activePlanTab, setActivePlanTab] = useState<Agent4PlanTab>('summary');
  const [draftState, setDraftState] = useState<Agent4DraftState>({
    error: null,
    loading: hasDraftReview,
    manifest: null,
    planMarkdown: '',
    refsKey: draftRefsKey,
  });
  const [finalState, setFinalState] = useState<Agent4FinalState>({
    diagramSource: '',
    error: null,
    loading: !hasDraftReview && Boolean(finalArtifactRefMap.size),
    planMarkdown: '',
    refsKey: finalRefsKey,
  });
  const [detailModal, setDetailModal] = useState<DetailModalContent | null>(null);
  const [editModal, setEditModal] = useState<ArtifactEditModalContent | null>(null);
  const roadmap = roadmapForPipeline(pipeline);
  const diagram = architectureDiagramForPipeline(pipeline);
  const reviewGate = activeReviewGateForPhase('migration-plan', pipeline);
  const hasArchitectureReview = phaseHasPendingHitl('migration-plan', pipeline);

  useEffect(() => {
    if (!hasDraftReview) {
      setDraftState({
        error: null,
        loading: false,
        manifest: null,
        planMarkdown: '',
        refsKey: draftRefsKey,
      });
      return;
    }

    let active = true;
    setDraftState((current) => ({
      error: null,
      loading: true,
      manifest: current.refsKey === draftRefsKey ? current.manifest : null,
      planMarkdown: current.refsKey === draftRefsKey ? current.planMarkdown : '',
      refsKey: draftRefsKey,
    }));

    Promise.allSettled([
      draftPlanArtifact?.artifact_ref
        ? getPipelineArtifactByRef(backendRunId, draftPlanArtifact.artifact_ref, draftPlanArtifact.artifact_type)
        : Promise.resolve(null),
      draftManifestArtifact?.artifact_ref
        ? getPipelineArtifactByRef(backendRunId, draftManifestArtifact.artifact_ref, draftManifestArtifact.artifact_type)
        : Promise.resolve(null),
    ])
      .then(([planResult, manifestResult]) => {
        if (!active) {
          return;
        }

        const planArtifact = planResult.status === 'fulfilled' ? planResult.value : null;
        const manifestArtifact = manifestResult.status === 'fulfilled' ? manifestResult.value : null;
        const failedReasons = [planResult, manifestResult]
          .filter((result): result is PromiseRejectedResult => result.status === 'rejected')
          .map((result) => (result.reason instanceof Error ? result.reason.message : 'Unable to load Architecture Agent draft artifact.'));

        setDraftState({
          error:
            failedReasons.length && !planArtifact && !manifestArtifact
              ? failedReasons[0]
              : failedReasons.length
                ? 'Some Architecture Agent draft artifacts could not be loaded. Open the artifact again to retry.'
                : null,
          loading: false,
          manifest: manifestArtifact && isRecord(manifestArtifact.content) ? manifestArtifact.content : null,
          planMarkdown: planArtifact ? artifactContentText(planArtifact) : '',
          refsKey: draftRefsKey,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setDraftState({
          error: error instanceof Error ? error.message : 'Unable to load Architecture Agent draft artifacts.',
          loading: false,
          manifest: null,
          planMarkdown: '',
          refsKey: draftRefsKey,
        });
      });

    return () => {
      active = false;
    };
  }, [backendRunId, draftManifestArtifact?.artifact_ref, draftManifestArtifact?.artifact_type, draftPlanArtifact?.artifact_ref, draftPlanArtifact?.artifact_type, draftRefsKey, hasDraftReview]);

  useEffect(() => {
    if (hasDraftReview || !finalArtifactRefMap.size) {
      setFinalState({
        diagramSource: '',
        error: null,
        loading: false,
        planMarkdown: '',
        refsKey: finalRefsKey,
      });
      return;
    }

    let active = true;
    setFinalState((current) => ({
      diagramSource: current.refsKey === finalRefsKey ? current.diagramSource : '',
      error: null,
      loading: true,
      planMarkdown: current.refsKey === finalRefsKey ? current.planMarkdown : '',
      refsKey: finalRefsKey,
    }));

    Promise.all([
      finalArtifactRefMap.has('migration_plan_ref') ? getPipelineArtifact(backendRunId, 'migration_plan_ref') : Promise.resolve(null),
      finalArtifactRefMap.has('architecture_diagram_ref') ? getPipelineArtifact(backendRunId, 'architecture_diagram_ref') : Promise.resolve(null),
    ])
      .then(([planArtifact, diagramArtifact]) => {
        if (!active) {
          return;
        }

        setFinalState({
          diagramSource: diagramArtifact ? artifactContentText(diagramArtifact) : '',
          error: null,
          loading: false,
          planMarkdown: planArtifact ? artifactContentText(planArtifact) : '',
          refsKey: finalRefsKey,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setFinalState({
          diagramSource: '',
          error: error instanceof Error ? error.message : 'Unable to load final Architecture Agent artifacts.',
          loading: false,
          planMarkdown: '',
          refsKey: finalRefsKey,
        });
      });

    return () => {
      active = false;
    };
  }, [backendRunId, finalArtifactRefMap, finalRefsKey, hasDraftReview]);

  const openDraftArtifact = async (artifact: ReviewArtifact) => {
    if (!artifact.artifact_ref) {
      setDetailModal(reviewArtifactFallbackModal(artifact, 'Artifact ref is missing.'));
      return;
    }

    const cachedDraftPlan =
      draftState.planMarkdown &&
      artifact.artifact_type === draftPlanArtifact?.artifact_type &&
      artifact.artifact_ref === draftPlanArtifact.artifact_ref
        ? draftState.planMarkdown
        : null;
    const cachedDraftManifest =
      draftState.manifest &&
      artifact.artifact_type === draftManifestArtifact?.artifact_type &&
      artifact.artifact_ref === draftManifestArtifact.artifact_ref
        ? draftState.manifest
        : null;

    if (cachedDraftPlan) {
      setDetailModal({
        body: cachedDraftPlan,
        format: 'markdown',
        meta: [
          ['Artifact key', artifact.artifact_type],
          ['Artifact ref', artifact.artifact_ref],
          ['Type', artifact.artifact_type],
        ],
        title: artifact.label,
      });
      return;
    }

    if (cachedDraftManifest) {
      setDetailModal({
        body: JSON.stringify(cachedDraftManifest, null, 2),
        format: 'code',
        meta: [
          ['Artifact key', artifact.artifact_type],
          ['Artifact ref', artifact.artifact_ref],
          ['Type', artifact.artifact_type],
        ],
        title: artifact.label,
      });
      return;
    }

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', artifact.artifact_type],
        ['Artifact ref', artifact.artifact_ref],
      ],
      title: artifact.label,
    });

    try {
      const loadedArtifact = await getPipelineArtifactByRef(backendRunId, artifact.artifact_ref, artifact.artifact_type);
      setDetailModal({
        body: artifactContentText(loadedArtifact),
        format: artifactModalFormat(loadedArtifact),
        meta: [
          ['Artifact key', loadedArtifact.artifact_key],
          ['Artifact ref', loadedArtifact.artifact_ref],
          ['Content type', loadedArtifact.content_type],
        ],
        title: artifact.label,
      });
    } catch (error) {
      setDetailModal(
        reviewArtifactFallbackModal(
          artifact,
          error instanceof Error ? error.message : 'Unable to load this draft artifact.',
          artifact.artifact_type,
        ),
      );
    }
  };

  const updateDraftArtifactState = (artifact: PipelineArtifactContent) => {
    if (draftPlanArtifact?.artifact_ref !== artifact.artifact_ref) {
      return;
    }

    setDraftState((current) => ({
      ...current,
      error: null,
      planMarkdown: artifactContentText(artifact),
    }));
  };

  const editDraftArtifact = async (artifact: ReviewArtifact) => {
    if (!artifact.artifact_ref) {
      setDetailModal(reviewArtifactFallbackModal(artifact, 'Artifact ref is missing.'));
      return;
    }

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', artifact.artifact_type],
        ['Artifact ref', artifact.artifact_ref],
      ],
      title: `Edit ${artifact.label}`,
    });

    try {
      const loadedArtifact = await getPipelineArtifactByRef(backendRunId, artifact.artifact_ref, artifact.artifact_type);
      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(
          loadedArtifact,
          (body) => updatePipelineArtifactByRef(backendRunId, artifact.artifact_ref ?? '', artifact.artifact_type, body),
          updateDraftArtifactState,
          `Edit ${artifact.label}`,
        ),
      );
    } catch (error) {
      setDetailModal(
        reviewArtifactFallbackModal(
          artifact,
          error instanceof Error ? error.message : 'Unable to load this draft artifact for editing.',
          artifact.artifact_type,
        ),
      );
    }
  };

  const openFinalArtifact = async (artifactKey: string) => {
    const artifactRef = finalArtifactRefMap.get(artifactKey);

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', artifactKey],
        ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
      ],
      title: readableLabel(artifactKey),
    });

    try {
      const loadedArtifact = await getPipelineArtifact(backendRunId, artifactKey);
      setDetailModal({
        body: artifactContentText(loadedArtifact),
        format: artifactModalFormat(loadedArtifact),
        meta: [
          ['Artifact key', loadedArtifact.artifact_key],
          ['Artifact ref', loadedArtifact.artifact_ref],
          ['Content type', loadedArtifact.content_type],
        ],
        title: artifactNameFromRef(loadedArtifact.artifact_key, loadedArtifact.artifact_ref),
      });
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load this artifact.',
        format: 'text',
        meta: [
          ['Artifact key', artifactKey],
          ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
        ],
        title: readableLabel(artifactKey),
      });
    }
  };

  const updateFinalArtifactState = (artifact: PipelineArtifactContent) => {
    if (artifact.artifact_key !== 'migration_plan_ref') {
      return;
    }

    setFinalState((current) => ({
      ...current,
      error: null,
      planMarkdown: artifactContentText(artifact),
    }));
  };

  const editFinalArtifact = async (artifactKey: string) => {
    const artifactRef = finalArtifactRefMap.get(artifactKey);

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', artifactKey],
        ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
      ],
      title: `Edit ${readableLabel(artifactKey)}`,
    });

    try {
      const loadedArtifact = await getPipelineArtifact(backendRunId, artifactKey);
      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(
          loadedArtifact,
          (body) => updatePipelineArtifact(backendRunId, artifactKey, body),
          updateFinalArtifactState,
        ),
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load this artifact for editing.',
        format: 'text',
        meta: [
          ['Artifact key', artifactKey],
          ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
        ],
        title: `Unable to edit ${artifactKey}`,
      });
    }
  };

  const downloadFinalArtifact = async (artifactKey: string) => {
    try {
      const loadedArtifact = await getPipelineArtifact(backendRunId, artifactKey);
      downloadArtifact(
        loadedArtifact,
        `${pipeline.name}-${artifactKey}.${artifactExtensionForRef(loadedArtifact.artifact_ref, loadedArtifact.content_type)}`,
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to download this artifact.',
        format: 'text',
        meta: [
          ['Artifact key', artifactKey],
          ['Artifact ref', finalArtifactRefMap.get(artifactKey) ?? 'Missing artifact ref'],
        ],
        title: readableLabel(artifactKey),
      });
    }
  };

  const downloadDraftArtifact = async (artifact: ReviewArtifact) => {
    if (!artifact.artifact_ref) {
      setDetailModal(reviewArtifactFallbackModal(artifact, 'Artifact ref is missing.'));
      return;
    }

    try {
      const loadedArtifact = await getPipelineArtifactByRef(backendRunId, artifact.artifact_ref, artifact.artifact_type);
      downloadArtifact(
        loadedArtifact,
        `${pipeline.name}-${artifact.artifact_type}.${artifactExtensionForRef(loadedArtifact.artifact_ref, loadedArtifact.content_type)}`,
      );
    } catch (error) {
      setDetailModal(
        reviewArtifactFallbackModal(
          artifact,
          error instanceof Error ? error.message : 'Unable to download this draft artifact.',
          artifact.artifact_type,
        ),
      );
    }
  };
  const activePlanMarkdown = agent4PlanMarkdownForTab(finalState.planMarkdown, activePlanTab);

  if (hasDraftReview) {
    return (
      <div className={styles.richPhase}>
        <section className={cn(styles.executionPanel, styles.runningExecutionPanel)}>
          <Pause aria-hidden="true" size={28} />
          <div>
            <strong>Architecture Agent draft review is waiting</strong>
            <p>The draft migration plan is generated. Approve this draft to resume Architecture Agent and produce the final architecture artifacts.</p>
          </div>
        </section>

        <section className={styles.richSection}>
          <h2>Architecture Agent Draft Migration Plan</h2>
          {draftState.loading ? <p className={styles.emptyState}>Loading draft migration plan...</p> : null}
          {draftState.error ? <p className={styles.note}>{draftState.error}</p> : null}
          {draftState.planMarkdown ? (
            <article className={styles.draftDocumentPane}>
              <MarkdownPreview markdown={draftState.planMarkdown} searchTerm="" />
            </article>
          ) : null}
          {!draftState.loading && !draftState.planMarkdown ? <p className={styles.emptyState}>Draft migration plan is not available yet.</p> : null}
        </section>

        <section className={styles.richSection}>
          <h2>Draft Review Manifest</h2>
          {draftState.manifest ? (
            <KeyValueTable rows={agent4DraftManifestRows(draftState.manifest)} title="Review Manifest" />
          ) : (
            <p className={styles.emptyState}>Draft review manifest is not available yet.</p>
          )}
        </section>

        <ReviewArtifactTable
          artifacts={reviewArtifacts}
          onDownloadArtifact={(artifact) => void downloadDraftArtifact(artifact)}
          onEditArtifact={(artifact) => void editDraftArtifact(artifact)}
          onViewArtifact={(artifact) => void openDraftArtifact(artifact)}
        />

        <footer className={styles.phaseActions}>
          <button onClick={() => onOpenReviewGate('agent_4_review', 'ARCHITECTURE')} type="button">
            Open Draft Review
            <ArrowRight aria-hidden="true" size={18} />
          </button>
        </footer>

        {detailModal ? <DetailModal content={detailModal} onClose={() => setDetailModal(null)} /> : null}
        {editModal ? <ArtifactEditModal content={editModal} onClose={() => setEditModal(null)} /> : null}
      </div>
    );
  }

  return (
    <div className={styles.richPhase}>
      <nav className={styles.planTabs} aria-label="Migration plan sections">
        {agent4PlanTabs.map((item) => (
          <button
            aria-pressed={activePlanTab === item.id}
            className={activePlanTab === item.id ? styles.activePlanTab : undefined}
            key={item.id}
            onClick={() => setActivePlanTab(item.id)}
            type="button"
          >
            {item.label}
          </button>
        ))}
      </nav>

      {finalState.loading ? <p className={styles.emptyState}>Loading final Architecture Agent artifacts...</p> : null}
      {finalState.error ? <p className={styles.note}>{finalState.error}</p> : null}

      {activePlanTab === 'summary' ? (
        <ArtifactTable
          emptyMessage="No Architecture Agent final artifact refs yet."
          onDownloadArtifact={(key) => void downloadFinalArtifact(key)}
          onEditArtifact={(key) => void editFinalArtifact(key)}
          onViewArtifact={(key) => void openFinalArtifact(key)}
          rows={artifactRefs}
          title="Architecture Agent Artifact Refs"
        />
      ) : activePlanMarkdown ? (
        <section className={styles.richSection}>
          <MarkdownPreview markdown={activePlanMarkdown} searchTerm="" />
        </section>
      ) : activePlanTab === 'roadmap' ? (
        <section className={styles.richSection}>
          <h2>Phased Roadmap</h2>
          <div className={styles.roadmapList}>
            {roadmap.map((phaseItem, index) => (
              <article key={phaseItem.phase}>
                <span>{index + 1}</span>
                <div>
                  <header>
                    <strong>{phaseItem.phase}</strong>
                    <em>{phaseItem.weeks}</em>
                  </header>
                  <ul>
                    {phaseItem.items.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              </article>
            ))}
          </div>
        </section>
      ) : activePlanTab === 'architecture' ? (
        <section className={styles.richSection}>
          <h2>Architecture Diagram</h2>
          {finalState.diagramSource ? (
            <MermaidPreview source={finalState.diagramSource} searchTerm="" />
          ) : (
            <div className={styles.diagramCanvas}>
              <article>
                <Database aria-hidden="true" size={24} />
                <strong>{diagram.source}</strong>
              </article>
              <ArrowRight aria-hidden="true" size={24} />
              <article>
                <Cloud aria-hidden="true" size={24} />
                <strong>{diagram.landing}</strong>
              </article>
              <ArrowRight aria-hidden="true" size={24} />
              <article>
                <Server aria-hidden="true" size={24} />
                <strong>{diagram.compute}</strong>
              </article>
              <ArrowRight aria-hidden="true" size={24} />
              <article>
                <Table2 aria-hidden="true" size={24} />
                <strong>{diagram.warehouse}</strong>
              </article>
              <ArrowRight aria-hidden="true" className={styles.composerConnector} size={24} />
              <article className={styles.composerNode}>
                <GitBranch aria-hidden="true" size={24} />
                <strong>{diagram.orchestration}</strong>
              </article>
            </div>
          )}
        </section>
      ) : (
        <section className={styles.richSection}>
          <p className={styles.emptyState}>This section is not present in the final migration plan yet.</p>
        </section>
      )}

      {hasArchitectureReview ? (
        <footer className={styles.phaseActions}>
          <button onClick={() => onOpenReviewGate(reviewGate, 'ARCHITECTURE')} type="button">
            Request Changes
          </button>
          <button onClick={() => onOpenReviewGate(reviewGate, 'ARCHITECTURE')} type="button">
            Approve & Build
            <ArrowRight aria-hidden="true" size={18} />
          </button>
        </footer>
      ) : null}
      {detailModal ? <DetailModal content={detailModal} onClose={() => setDetailModal(null)} /> : null}
      {editModal ? <ArtifactEditModal content={editModal} onClose={() => setEditModal(null)} /> : null}
    </div>
  );
}

function GeneratedArtifacts({
  artifactRefs,
  artifacts,
  backendRunId,
  manifestError,
  manifestLoading,
  onSelectArtifact,
  selectedArtifact,
}: {
  artifactRefs: Array<[string, string]>;
  artifacts: GeneratedArtifactPreview[];
  backendRunId: string;
  manifestError: string | null;
  manifestLoading: boolean;
  onSelectArtifact: (artifactId: string) => void;
  selectedArtifact: GeneratedArtifactPreview | null;
}) {
  const groupedArtifacts = groupGeneratedArtifacts(artifacts);
  const artifactTreeRef = useRef<HTMLElement | null>(null);
  const [artifactTreeHeight, setArtifactTreeHeight] = useState<number | null>(null);
  const [artifactContent, setArtifactContent] = useState<GeneratedArtifactContentState>({
    artifactId: null,
    body: selectedArtifact?.content ?? '',
    error: null,
    loading: false,
  });

  useEffect(() => {
    if (!selectedArtifact) {
      setArtifactContent({
        artifactId: null,
        body: '',
        error: null,
        loading: false,
      });
      return;
    }

    if (!selectedArtifact.artifactRef) {
      setArtifactContent({
        artifactId: selectedArtifact.id,
        body: selectedArtifact.content,
        error: null,
        loading: false,
      });
      return;
    }

    let active = true;
    setArtifactContent({
      artifactId: selectedArtifact.id,
      body: selectedArtifact.content,
      error: null,
      loading: true,
    });

    getPipelineArtifactByRef(backendRunId, selectedArtifact.artifactRef, selectedArtifact.artifactKey ?? 'generated_artifact')
      .then((artifact) => {
        if (!active) {
          return;
        }

        setArtifactContent({
          artifactId: selectedArtifact.id,
          body: previewTextForArtifactContent(artifact),
          error: null,
          loading: false,
        });
      })
      .catch((error: unknown) => {
        if (!active) {
          return;
        }

        setArtifactContent({
          artifactId: selectedArtifact.id,
          body: selectedArtifact.content,
          error: error instanceof Error ? error.message : 'Unable to load generated artifact preview.',
          loading: false,
        });
      });

    return () => {
      active = false;
    };
  }, [backendRunId, selectedArtifact]);

  useEffect(() => {
    const artifactTree = artifactTreeRef.current;

    if (!artifactTree) {
      return;
    }

    const updateArtifactTreeHeight = () => {
      setArtifactTreeHeight(Math.ceil(artifactTree.getBoundingClientRect().height));
    };

    updateArtifactTreeHeight();

    if (typeof ResizeObserver === 'undefined') {
      window.addEventListener('resize', updateArtifactTreeHeight);
      return () => window.removeEventListener('resize', updateArtifactTreeHeight);
    }

    const resizeObserver = new ResizeObserver(updateArtifactTreeHeight);
    resizeObserver.observe(artifactTree);
    window.addEventListener('resize', updateArtifactTreeHeight);

    return () => {
      resizeObserver.disconnect();
      window.removeEventListener('resize', updateArtifactTreeHeight);
    };
  }, [artifacts]);

  if (!artifacts.length || !selectedArtifact) {
    return (
      <div className={styles.richPhase}>
        {manifestLoading ? <p className={styles.note}>Loading ETL Developer Agent manifest...</p> : null}
        {manifestError ? <p className={styles.emptyState}>{manifestError}</p> : null}
        {!manifestLoading && !manifestError ? (
          <p className={styles.emptyState}>No ETL Developer Agent artifact files have been published yet.</p>
        ) : null}
        {artifactRefs.length ? <ArtifactTable rows={artifactRefs} title="Backend Artifact Refs" /> : null}
      </div>
    );
  }

  const previewBody = artifactContent.artifactId === selectedArtifact.id ? artifactContent.body : selectedArtifact.content;
  const previewStyle = artifactTreeHeight ? { height: `${artifactTreeHeight}px`, maxHeight: `${artifactTreeHeight}px` } : undefined;

  return (
    <div className={styles.richPhase}>
      {manifestLoading ? <p className={styles.note}>Loading ETL Developer Agent manifest...</p> : null}
      {manifestError ? <p className={styles.emptyState}>{manifestError}</p> : null}
      <div className={styles.artifactWorkspace}>
        <aside className={styles.artifactTree} ref={artifactTreeRef}>
          <h2 className={styles.artifactTreeTitle}>File Tree</h2>
          {groupedArtifacts.map(([group, groupArtifacts]) => (
            <div className={styles.artifactTreeGroup} key={group}>
              <h3>
                <Folder aria-hidden="true" size={18} />
                {group === 'root' ? 'root' : `${group}/`}
              </h3>
              {groupArtifacts.map((artifact) => (
                <button
                  className={selectedArtifact.id === artifact.id ? styles.activeArtifactFile : undefined}
                  key={artifact.id}
                  onClick={() => onSelectArtifact(artifact.id)}
                  type="button"
                >
                  {artifact.status === 'complete' ? (
                    <Check aria-hidden="true" className={styles.fileStatusOk} size={17} />
                  ) : (
                    <AlertTriangle aria-hidden="true" className={styles.fileStatusWarning} size={17} />
                  )}
                  {artifact.name}
                </button>
              ))}
            </div>
          ))}
        </aside>
        <article className={styles.artifactPreview} style={previewStyle}>
          <h3>Preview: {selectedArtifact.name}</h3>
          {artifactContent.loading && artifactContent.artifactId === selectedArtifact.id ? <p className={styles.note}>Loading backend artifact preview...</p> : null}
          {artifactContent.error && artifactContent.artifactId === selectedArtifact.id ? <p className={styles.emptyState}>{artifactContent.error}</p> : null}
          <pre>
            <code>{previewBody}</code>
          </pre>
          <section>
            <h4>Traceability</h4>
            <ul>
              {selectedArtifact.traceability.map((trace) => (
                <li key={trace}>{trace}</li>
              ))}
            </ul>
          </section>
        </article>
      </div>

      {artifactRefs.length ? <ArtifactTable rows={artifactRefs} title="Backend Artifact Refs" /> : null}
    </div>
  );
}

function ReviewGateView({
  onBack,
  onOpenReviewGate,
  onOpenWorkflow,
  onRefresh,
  onSubmitHitlDecision,
  pipeline,
  refreshing,
  selectedGateId,
  selectedReviewPhase,
}: {
  onBack: () => void;
  onOpenReviewGate: (gateId: string, reviewPhase?: MacroReviewPhase) => void;
  onOpenWorkflow: () => void;
  onRefresh: () => Promise<void>;
  onSubmitHitlDecision: (
    pipelineId: string,
    gateId: string,
    request: GateDecisionRequest,
    autoResume: boolean,
  ) => Promise<void>;
  pipeline: Pipeline;
  refreshing: boolean;
  selectedGateId?: string;
  selectedReviewPhase?: MacroReviewPhase;
}) {
  const hitl = pipeline.hitl;
  const routedGateId = selectedGateId ?? hitl?.gate_id ?? null;
  const routedReviewPhase = selectedReviewPhaseForGate(routedGateId, selectedReviewPhase, hitl?.review_phase);
  const selectedGateIsActive = selectedGateMatchesHitl(routedGateId, routedReviewPhase, hitl);
  const openQuestions = useMemo(() => hitl?.open_questions ?? [], [hitl?.open_questions]);
  const reviewArtifacts = useMemo(() => visibleReviewArtifacts(hitl?.review_artifacts), [hitl?.review_artifacts]);
  const decisionOptions = useMemo(
    () => {
      const allowedReviewerDecisions = hitl?.allowed_decisions?.filter((decisionOption) =>
        reviewerDecisionOptions.includes(decisionOption),
      );

      return allowedReviewerDecisions?.length ? allowedReviewerDecisions : reviewerDecisionOptions;
    },
    [hitl?.allowed_decisions],
  );
  const feedbackImpactOptions = useMemo(
    () => (hitl?.feedback_impacts?.length ? hitl.feedback_impacts : fallbackFeedbackImpacts(hitl?.gate_id, hitl?.review_phase)),
    [hitl?.feedback_impacts, hitl?.gate_id, hitl?.review_phase],
  );
  const [decision, setDecision] = useState<DecisionType>('APPROVE');
  const [feedbackImpact, setFeedbackImpact] = useState<FeedbackImpact>(() => defaultFeedbackImpact(hitl?.gate_id, hitl?.review_phase));
  const [notes, setNotes] = useState('');
  const [questionAnswers, setQuestionAnswers] = useState<Record<string, { answer: string; notes: string }>>({});
  const [detailModal, setDetailModal] = useState<DetailModalContent | null>(null);
  const [editModal, setEditModal] = useState<ArtifactEditModalContent | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const reviewArtifactEntries = useMemo(() => artifactRows(pipeline.artifactRefs), [pipeline.artifactRefs]);
  const backendRunId = runIdFromArtifactRefs(reviewArtifactEntries) ?? pipeline.id;

  useEffect(() => {
    if (!decisionOptions.includes(decision)) {
      setDecision(decisionOptions[0] ?? 'APPROVE');
    }
  }, [decision, decisionOptions]);

  useEffect(() => {
    const defaultImpact = defaultFeedbackImpact(hitl?.gate_id, hitl?.review_phase);
    setFeedbackImpact(feedbackImpactOptions.includes(defaultImpact) ? defaultImpact : feedbackImpactOptions[0] ?? defaultImpact);
  }, [feedbackImpactOptions, hitl?.gate_id, hitl?.review_phase]);

  useEffect(() => {
    setQuestionAnswers((currentAnswers) => {
      const nextAnswers: Record<string, { answer: string; notes: string }> = {};

      for (const question of openQuestions) {
        nextAnswers[question.question_id] = currentAnswers[question.question_id] ?? {
          answer: question.answer ?? '',
          notes: question.notes ?? '',
        };
      }

      return nextAnswers;
    });
  }, [openQuestions]);

  const openReviewArtifact = async (artifact: ReviewArtifact) => {
    const artifactKey = artifactKeyForReviewArtifact(artifact, pipeline.artifactRefs);
    const lookupKey = artifactKey ?? artifact.artifact_type;

    if (!artifactKey && !artifact.artifact_ref) {
      setDetailModal(reviewArtifactFallbackModal(artifact, 'Unable to resolve this artifact key from the current run state.'));
      return;
    }

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', lookupKey],
        ['Artifact ref', artifact.artifact_ref ?? 'Missing artifact ref'],
      ],
      title: artifact.label,
    });

    try {
      const loadedArtifact = artifactKey
        ? await getPipelineArtifact(backendRunId, artifactKey)
        : await getPipelineArtifactByRef(backendRunId, artifact.artifact_ref ?? '', lookupKey);
      setDetailModal({
        body: artifactContentText(loadedArtifact),
        format: artifactModalFormat(loadedArtifact),
        meta: [
          ['Artifact key', loadedArtifact.artifact_key],
          ['Artifact ref', loadedArtifact.artifact_ref],
          ['Content type', loadedArtifact.content_type],
        ],
        title: artifact.label,
      });
    } catch (error) {
      setDetailModal(
        reviewArtifactFallbackModal(
          artifact,
          error instanceof Error ? error.message : 'Unable to load this review artifact.',
          lookupKey,
        ),
      );
    }
  };

  const downloadReviewArtifact = async (artifact: ReviewArtifact) => {
    const artifactKey = artifactKeyForReviewArtifact(artifact, pipeline.artifactRefs);
    const lookupKey = artifactKey ?? artifact.artifact_type;

    if (!artifactKey && !artifact.artifact_ref) {
      setDetailModal(reviewArtifactFallbackModal(artifact, 'Unable to resolve this artifact key from the current run state.'));
      return;
    }

    try {
      const loadedArtifact = artifactKey
        ? await getPipelineArtifact(backendRunId, artifactKey)
        : await getPipelineArtifactByRef(backendRunId, artifact.artifact_ref ?? '', lookupKey);
      downloadArtifact(loadedArtifact, `${pipeline.name}-${lookupKey}.${artifactExtensionForRef(loadedArtifact.artifact_ref, loadedArtifact.content_type)}`);
    } catch (error) {
      setDetailModal(
        reviewArtifactFallbackModal(
          artifact,
          error instanceof Error ? error.message : 'Unable to download this review artifact.',
          lookupKey,
        ),
      );
    }
  };

  const editReviewArtifact = async (artifact: ReviewArtifact) => {
    const artifactKey = artifactKeyForReviewArtifact(artifact, pipeline.artifactRefs);
    const lookupKey = artifactKey ?? artifact.artifact_type;

    if (!artifactKey && !artifact.artifact_ref) {
      setDetailModal(reviewArtifactFallbackModal(artifact, 'Unable to resolve this artifact key from the current run state.'));
      return;
    }

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', lookupKey],
        ['Artifact ref', artifact.artifact_ref ?? 'Missing artifact ref'],
      ],
      title: `Edit ${artifact.label}`,
    });

    try {
      const loadedArtifact = artifactKey
        ? await getPipelineArtifact(backendRunId, artifactKey)
        : await getPipelineArtifactByRef(backendRunId, artifact.artifact_ref ?? '', lookupKey);

      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(
          loadedArtifact,
          (body) =>
            artifactKey
              ? updatePipelineArtifact(backendRunId, artifactKey, body)
              : updatePipelineArtifactByRef(backendRunId, artifact.artifact_ref ?? '', lookupKey, body),
          undefined,
          `Edit ${artifact.label}`,
        ),
      );
    } catch (error) {
      setDetailModal(
        reviewArtifactFallbackModal(
          artifact,
          error instanceof Error ? error.message : 'Unable to load this review artifact for editing.',
          lookupKey,
        ),
      );
    }
  };

  const openArtifactByKey = async (artifactKey: string) => {
    const artifactRef = pipeline.artifactRefs?.[artifactKey];

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', artifactKey],
        ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
      ],
      title: readableLabel(artifactKey),
    });

    try {
      const loadedArtifact = await getPipelineArtifact(backendRunId, artifactKey);
      setDetailModal({
        body: artifactContentText(loadedArtifact),
        format: artifactModalFormat(loadedArtifact),
        meta: [
          ['Artifact key', loadedArtifact.artifact_key],
          ['Artifact ref', loadedArtifact.artifact_ref],
          ['Content type', loadedArtifact.content_type],
        ],
        title: artifactNameFromRef(loadedArtifact.artifact_key, loadedArtifact.artifact_ref),
      });
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load this artifact.',
        format: 'text',
        meta: [
          ['Artifact key', artifactKey],
          ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
        ],
        title: readableLabel(artifactKey),
      });
    }
  };

  const editArtifactByKey = async (artifactKey: string) => {
    const artifactRef = pipeline.artifactRefs?.[artifactKey];

    setDetailModal({
      body: 'Loading artifact...',
      meta: [
        ['Artifact key', artifactKey],
        ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
      ],
      title: `Edit ${readableLabel(artifactKey)}`,
    });

    try {
      const loadedArtifact = await getPipelineArtifact(backendRunId, artifactKey);
      setDetailModal(null);
      setEditModal(
        artifactEditModalContent(loadedArtifact, (body) => updatePipelineArtifact(backendRunId, artifactKey, body)),
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to load this artifact for editing.',
        format: 'text',
        meta: [
          ['Artifact key', artifactKey],
          ['Artifact ref', artifactRef ?? 'Missing artifact ref'],
        ],
        title: `Unable to edit ${artifactKey}`,
      });
    }
  };

  const downloadArtifactByKey = async (artifactKey: string) => {
    try {
      const loadedArtifact = await getPipelineArtifact(backendRunId, artifactKey);
      downloadArtifact(
        loadedArtifact,
        `${pipeline.name}-${artifactKey}.${artifactExtensionForRef(loadedArtifact.artifact_ref, loadedArtifact.content_type)}`,
      );
    } catch (error) {
      setDetailModal({
        body: error instanceof Error ? error.message : 'Unable to download this artifact.',
        format: 'text',
        meta: [
          ['Artifact key', artifactKey],
          ['Artifact ref', pipeline.artifactRefs?.[artifactKey] ?? 'Missing artifact ref'],
        ],
        title: readableLabel(artifactKey),
      });
    }
  };

  const submit = async () => {
    if (!hitl?.gate_id) {
      setFormError('No pending review gate is available.');
      return;
    }

    if (decision === 'REWORK' && !notes.trim()) {
      setFormError('Rework requires review notes.');
      return;
    }

    const unansweredBlockingQuestions = openQuestions.filter(
      (question) => question.blocking && question.status === 'OPEN' && !questionAnswers[question.question_id]?.answer.trim(),
    );

    if (decision === 'APPROVE' && unansweredBlockingQuestions.length) {
      setFormError('Answer blocking open questions before approving this gate.');
      return;
    }

    const openQuestionAnswers = openQuestions
      .map((question) => {
        const answer = questionAnswers[question.question_id]?.answer.trim();

        if (!answer) {
          return null;
        }

        return {
          answer,
          notes: questionAnswers[question.question_id]?.notes.trim() || undefined,
          question_id: question.question_id,
          status: 'ANSWERED' as const,
        };
      })
      .filter((answer): answer is NonNullable<typeof answer> => Boolean(answer));

    const request: GateDecisionRequest = {
      amendments: [],
      decision_type: decision,
      notes: notes.trim() || undefined,
      open_question_answers: openQuestionAnswers.length ? openQuestionAnswers : undefined,
      reviewer: pipeline.owner || 'reviewer',
    };

    if (decision === 'REWORK') {
      request.feedback_impact = feedbackImpact;
    }

    setFormError(null);
    setIsSubmitting(true);

    try {
      await onSubmitHitlDecision(pipeline.id, hitl.gate_id, request, true);
    } catch (error) {
      setFormError(error instanceof Error ? error.message : 'Review decision failed.');
    } finally {
      setIsSubmitting(false);
    }
  };

  if (!selectedGateIsActive) {
    const selectedGateStatus = selectedReviewGateStatus(pipeline, routedGateId, routedReviewPhase);
    const selectedGateMessage = selectedReviewGateMessage(pipeline, routedGateId, routedReviewPhase);
    const activeGatePhase = normaliseMacroReviewPhase(hitl?.review_phase);

    return (
      <div className={styles.page}>
        <Topbar onBack={onBack} onRefresh={onRefresh} refreshing={refreshing} />
        <Breadcrumb current="Review Gate" onBack={onBack} onOpenWorkflow={onOpenWorkflow} pipeline={pipeline} />
        <section className={styles.reviewPanel}>
          <header className={styles.phaseHeader}>
            <div>
              <h1>{reviewGateTitle(routedGateId, routedReviewPhase)}</h1>
              <p>{selectedGateMessage}</p>
            </div>
            <strong className={cn(styles.statusBadge, selectedGateStatus.tone === 'success' ? styles.completedBadge : styles.draftBadge)}>
              {selectedGateStatus.label}
            </strong>
          </header>

          <section className={styles.statusGrid} aria-label="Selected review gate summary">
            <Metric label="Selected Gate" value={reviewGateShortLabel(routedGateId, routedReviewPhase)} />
            <Metric label="Selected Phase" value={reviewPhaseLabel(routedReviewPhase)} />
            <Metric
              label="Current Pending Gate"
              tone={hitl?.pending ? 'warning' : undefined}
              value={hitl?.pending ? reviewGateShortLabel(hitl.gate_id, hitl.review_phase) : 'None pending'}
            />
            <Metric label="Run Status" tone={metricToneForStatus(pipeline.backendStatus ?? pipeline.statusLabel)} value={pipeline.backendStatus ? displayRunStatusLabel(pipeline.backendStatus) : pipeline.statusLabel} />
          </section>

          <section className={styles.decisionForm}>
            <h2>{selectedGateStatus.tone === 'success' ? 'Review complete' : 'Review not open'}</h2>
            <p className={styles.note}>
              Only the active pending review gate can accept a decision. Future gates open automatically after the upstream agent finishes and the orchestrator creates that HITL checkpoint.
            </p>
            <div className={styles.formActions}>
              <button onClick={onOpenWorkflow} type="button">
                Back to Workflow
              </button>
              {hitl?.pending && hitl.gate_id ? (
                <button onClick={() => onOpenReviewGate(hitl.gate_id ?? 'human_gateway', activeGatePhase)} type="button">
                  Open Current Gate
                  <ArrowRight aria-hidden="true" size={18} />
                </button>
              ) : null}
            </div>
          </section>
        </section>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <Topbar onBack={onBack} onRefresh={onRefresh} refreshing={refreshing} />
      <Breadcrumb current="Review Gate" onBack={onBack} onOpenWorkflow={onOpenWorkflow} pipeline={pipeline} />
      <section className={styles.reviewPanel}>
        <header className={styles.phaseHeader}>
          <div>
            <h1>{reviewGateTitle(hitl?.gate_id, hitl?.review_phase)}</h1>
            <p>{hitl?.message ?? 'No pending backend review gate is available for this run.'}</p>
          </div>
          <strong className={cn(styles.statusBadge, hitl?.pending ? styles.reviewBadge : styles.draftBadge)}>
            {hitl?.gate_status ? displayGateStatusLabel(hitl.gate_status) : 'Not pending'}
          </strong>
        </header>

        {hitl?.pending ? (
          <>
            <section className={styles.statusGrid} aria-label="Review gate summary">
              <Metric label="Scope" value={hitl.review_scope.map(displayEnumLabel).join(', ') || 'Current gate'} />
              <Metric label="Phase" value={reviewPhaseLabel(hitl.review_phase)} />
              <Metric label="Artifacts" value={String(reviewArtifacts.length)} />
              <Metric
                label="Open Questions"
                tone={openQuestions.some((question) => question.blocking) ? 'danger' : undefined}
                value={String(openQuestions.length)}
              />
            </section>

            <ReviewArtifactTable
              artifacts={reviewArtifacts}
              onDownloadArtifact={(artifact) => void downloadReviewArtifact(artifact)}
              onEditArtifact={(artifact) => void editReviewArtifact(artifact)}
              onViewArtifact={(artifact) => void openReviewArtifact(artifact)}
            />

            <div className={styles.decisionGrid}>
              <OpenQuestionsPanel
                answers={questionAnswers}
                onChangeAnswer={(questionId, answer) =>
                  setQuestionAnswers((currentAnswers) => ({
                    ...currentAnswers,
                    [questionId]: {
                      answer,
                      notes: currentAnswers[questionId]?.notes ?? '',
                    },
                  }))
                }
                onChangeNotes={(questionId, questionNotes) =>
                  setQuestionAnswers((currentAnswers) => ({
                    ...currentAnswers,
                    [questionId]: {
                      answer: currentAnswers[questionId]?.answer ?? '',
                      notes: questionNotes,
                    },
                  }))
                }
                questions={openQuestions}
              />
              <section className={styles.decisionForm}>
                <h2>Decision</h2>
                <div className={styles.segmented}>
                  {decisionOptions.map((item) => (
                    <button
                      aria-pressed={decision === item}
                      className={decision === item ? styles.selectedSegment : undefined}
                      key={item}
                      onClick={() => setDecision(item)}
                      type="button"
                    >
                      {displayDecisionTypeLabel(item)}
                    </button>
                  ))}
                </div>
                <label>
                  Review Notes
                  <textarea onChange={(event) => setNotes(event.target.value)} value={notes} />
                </label>
                <p className={styles.note}>
                  Approve continues to the next orchestrator node. Rework uses the selected impact to route back to the earliest affected agent.
                </p>
                {formError ? <p className={styles.formError}>{formError}</p> : null}
                <div className={styles.formActions}>
                  <button disabled={isSubmitting} onClick={submit} type="button">
                    <Send aria-hidden="true" size={18} />
                    {isSubmitting ? 'Submitting...' : 'Submit Decision'}
                  </button>
                </div>
              </section>
            </div>
          </>
        ) : (
          <ArtifactTable
            onDownloadArtifact={(key) => void downloadArtifactByKey(key)}
            onEditArtifact={(key) => void editArtifactByKey(key)}
            onViewArtifact={(key) => void openArtifactByKey(key)}
            rows={artifactRows(pipeline.artifactRefs)}
            title="Latest Artifact Refs"
          />
        )}
      </section>
      {detailModal ? <DetailModal content={detailModal} onClose={() => setDetailModal(null)} /> : null}
      {editModal ? <ArtifactEditModal content={editModal} onClose={() => setEditModal(null)} /> : null}
    </div>
  );
}

function OpenQuestionsPanel({
  answers,
  onChangeAnswer,
  onChangeNotes,
  questions,
}: {
  answers: Record<string, { answer: string; notes: string }>;
  onChangeAnswer: (questionId: string, answer: string) => void;
  onChangeNotes: (questionId: string, notes: string) => void;
  questions: OpenQuestionRecord[];
}) {
  if (!questions.length) {
    return null;
  }

  return (
    <section className={styles.openQuestionsPanel} aria-label="Open reviewer questions">
      <header>
        <div>
          <h2>Open Questions</h2>
          <p>Answers are submitted with the gate decision.</p>
        </div>
        <span>{questions.filter((question) => question.blocking).length} blocking</span>
      </header>
      <div className={styles.openQuestionList}>
        {questions.map((question) => (
          <article className={cn(styles.openQuestionCard, question.blocking && styles.blockingQuestion)} key={question.question_id}>
            <div className={styles.questionMeta}>
              <span>{displayNodeLabel(question.source_agent)}</span>
              {question.review_phase ? <span>{displayReviewPhaseLabel(question.review_phase)}</span> : null}
              {question.blocking ? <strong>Blocking</strong> : null}
            </div>
            <h3>{question.question}</h3>
            {question.section || question.artifact_ref ? (
              <p>
                {[question.section, question.artifact_ref].filter(Boolean).join(' . ')}
              </p>
            ) : null}
            {question.evidence_refs.length ? (
              <ul>
                {question.evidence_refs.slice(0, 4).map((evidence) => (
                  <li key={evidence}>{evidence}</li>
                ))}
              </ul>
            ) : null}
            <label>
              Answer
              <textarea
                onChange={(event) => onChangeAnswer(question.question_id, event.target.value)}
                value={answers[question.question_id]?.answer ?? ''}
              />
            </label>
            <label>
              Notes
              <input
                onChange={(event) => onChangeNotes(question.question_id, event.target.value)}
                value={answers[question.question_id]?.notes ?? ''}
              />
            </label>
          </article>
        ))}
      </div>
    </section>
  );
}

function Topbar({ onBack, onRefresh, refreshing }: { onBack: () => void; onRefresh: () => Promise<void>; refreshing: boolean }) {
  return (
    <div className={styles.topbar}>
      <button className={styles.backButton} onClick={onBack} type="button">
        <ArrowLeft aria-hidden="true" size={20} />
        Back to Pipelines
      </button>
      <button className={styles.refreshButton} disabled={refreshing} onClick={onRefresh} type="button">
        <RefreshCw aria-hidden="true" size={18} />
        {refreshing ? 'Refreshing' : 'Refresh'}
      </button>
    </div>
  );
}

function Breadcrumb({
  current,
  onBack,
  onOpenWorkflow,
  pipeline,
}: {
  current: string;
  onBack: () => void;
  onOpenWorkflow: () => void;
  pipeline: Pipeline;
}) {
  return (
    <nav className={styles.phaseBreadcrumb} aria-label="Pipeline phase breadcrumb">
      <button onClick={onBack} type="button">
        Pipelines
      </button>
      <ChevronRight aria-hidden="true" size={18} />
      <button onClick={onOpenWorkflow} type="button">
        {pipeline.name}
      </button>
      <ChevronRight aria-hidden="true" size={18} />
      <span>{current}</span>
    </nav>
  );
}

type MetricTone = 'danger' | 'info' | 'success' | 'warning';

function Metric({ label, tone, value }: { label: string; tone?: MetricTone; value: string }) {
  return (
    <article className={cn(styles.metric, tone && styles[`${tone}Metric`])}>
      <span>{label}</span>
      <strong>{value}</strong>
    </article>
  );
}

function metricToneForStatus(status: string): MetricTone | undefined {
  const normalizedStatus = status.toLowerCase();

  if (['completed', 'success', 'succeeded'].includes(normalizedStatus)) {
    return 'success';
  }

  if (['failed', 'blocked', 'error'].includes(normalizedStatus)) {
    return 'danger';
  }

  if (['pending_review', 'review', 'awaiting_human_review'].includes(normalizedStatus)) {
    return 'warning';
  }

  if (['running', 'started', 'initialised', 'initialized'].includes(normalizedStatus)) {
    return 'info';
  }

  return undefined;
}

function analysisMetricToneClass(label: string) {
  const normalizedLabel = label.toLowerCase();

  if (normalizedLabel.includes('business')) {
    return styles.analysisWarningMetric;
  }

  if (normalizedLabel.includes('transform')) {
    return styles.analysisInfoMetric;
  }

  if (normalizedLabel.includes('file')) {
    return styles.analysisNeutralMetric;
  }

  return undefined;
}

function RunHistoryTable({
  events,
  maxPanelHeight,
  panelRef,
}: {
  events: PipelineRunEvent[];
  maxPanelHeight?: number | null;
  panelRef?: Ref<HTMLElement>;
}) {
  const panelStyle = maxPanelHeight ? { maxHeight: `${maxPanelHeight}px` } : undefined;

  return (
    <section className={cn(styles.tablePanel, maxPanelHeight ? styles.constrainedTablePanel : undefined)} ref={panelRef} style={panelStyle}>
      <h2>Run History</h2>
      {events.length ? (
        <div className={cn(styles.simpleTable, maxPanelHeight ? styles.scrollableRunHistoryTable : undefined)} role="table" aria-label="Run history">
          <div role="row">
            <strong>Node</strong>
            <strong>Status</strong>
            <strong>Timestamp</strong>
          </div>
          {events.map((event, index) => (
            <div key={`${event.node_name}-${event.status}-${index}`} role="row">
              <span>{displayNodeLabel(event.node_name)}</span>
              <span>{displayRunEventStatusLabel(event.status)}</span>
              <span>{formatDate(event.timestamp)}</span>
            </div>
          ))}
        </div>
      ) : (
        <p className={styles.emptyState}>No backend run history yet.</p>
      )}
    </section>
  );
}

function AgentTimingTable({ events, pipeline }: { events: PipelineRunEvent[]; pipeline: Pipeline }) {
  const rows = agentTimingRows(events, pipeline);

  return (
    <section className={styles.tablePanel}>
      <h2>Agent Timing</h2>
      {rows.length ? (
        <div className={cn(styles.simpleTable, styles.timingTable)} role="table" aria-label="Agent start and end times">
          <div role="row">
            <strong>Agent</strong>
            <strong>Status</strong>
            <strong>Start Time</strong>
            <strong>End Time</strong>
            <strong>Duration</strong>
          </div>
          {rows.map((row) => (
            <div key={row.nodeName} role="row">
              <span title={displayNodeLabel(row.nodeName)}>{displayNodeLabel(row.nodeName)}</span>
              <span className={cn(styles.timingStatus, styles[timingStatusClass(row.status)])}>{displayRunEventStatusLabel(row.status)}</span>
              <span>{row.startedAt}</span>
              <span>{row.endedAt}</span>
              <span>{row.duration}</span>
            </div>
          ))}
        </div>
      ) : (
        <p className={styles.emptyState}>No agent timing data yet.</p>
      )}
    </section>
  );
}

function ArtifactTable({
  emptyMessage = 'No backend artifact refs yet.',
  maxPanelHeight,
  onDownloadArtifact,
  onEditArtifact,
  onViewArtifact,
  panelRef,
  rows,
  scrollable = false,
  title,
}: {
  emptyMessage?: string;
  maxPanelHeight?: number | null;
  onDownloadArtifact?: (key: string) => void;
  onEditArtifact?: (key: string) => void;
  onViewArtifact?: (key: string) => void;
  panelRef?: Ref<HTMLElement>;
  rows: Array<[string, string]>;
  scrollable?: boolean;
  title: string;
}) {
  const panelStyle = maxPanelHeight ? { maxHeight: `${maxPanelHeight}px` } : undefined;

  return (
    <section className={cn(styles.tablePanel, maxPanelHeight ? styles.constrainedTablePanel : undefined)} ref={panelRef} style={panelStyle}>
      <h2>{title}</h2>
      {rows.length ? (
        <div className={cn(styles.artifactList, scrollable && styles.scrollableArtifactList)}>
          {rows.map(([key, value]) => (
            <article key={key}>
              <FileText aria-hidden="true" size={22} />
              <div>
                <strong>{key}</strong>
                <span title={value}>{value}</span>
              </div>
              {onViewArtifact || onEditArtifact || onDownloadArtifact ? (
                <div className={styles.artifactActions}>
                  {onViewArtifact ? (
                    <button onClick={() => onViewArtifact(key)} type="button">
                      <Eye aria-hidden="true" size={16} />
                      View
                    </button>
                  ) : null}
                  {onEditArtifact && isMarkdownArtifactRef(key, value) ? (
                    <button onClick={() => onEditArtifact(key)} type="button">
                      <Pencil aria-hidden="true" size={16} />
                      Edit
                    </button>
                  ) : null}
                  {onDownloadArtifact ? (
                    <button onClick={() => onDownloadArtifact(key)} type="button">
                      <Download aria-hidden="true" size={16} />
                      Download
                    </button>
                  ) : null}
                </div>
              ) : null}
            </article>
          ))}
        </div>
      ) : (
        <p className={styles.emptyState}>{emptyMessage}</p>
      )}
    </section>
  );
}

function PageControls({
  currentPage,
  onPageChange,
  pageCount,
  pageSize,
  total,
}: {
  currentPage: number;
  onPageChange: (page: number) => void;
  pageCount: number;
  pageSize: number;
  total: number;
}) {
  const first = total ? currentPage * pageSize + 1 : 0;
  const last = total ? Math.min(total, first + pageSize - 1) : 0;

  return (
    <footer className={styles.reportPagination}>
      <span>
        Showing {total ? `${first}-${last}` : '0'} of {total}
      </span>
      <div>
        <button disabled={currentPage === 0} onClick={() => onPageChange(Math.max(0, currentPage - 1))} type="button">
          Prev
        </button>
        <button disabled={currentPage >= pageCount - 1} onClick={() => onPageChange(Math.min(pageCount - 1, currentPage + 1))} type="button">
          Next
        </button>
      </div>
    </footer>
  );
}

function DetailModal({
  content,
  onClose,
}: {
  content: DetailModalContent;
  onClose: () => void;
}) {
  const [searchTerm, setSearchTerm] = useState('');
  const [showFullText, setShowFullText] = useState(false);
  const [hasAutoShownFullText, setHasAutoShownFullText] = useState(false);
  const [fullTextLength, setFullTextLength] = useState(0);
  const isMarkdown = content.format === 'markdown';
  const isMermaid = content.format === 'mermaid';
  const previewLimit = isMarkdown ? modalMarkdownPreviewLimit : modalTextPreviewLimit;
  const previewBody = isMermaid ? content.body : previewModalBody(content.body, previewLimit);
  const canShowFullText = !isMermaid && previewBody.length < content.body.length;
  const isPreview = canShowFullText && !showFullText;
  const initialFullTextLength = Math.min(Math.max(previewBody.length, modalPlainTextChunkSize), content.body.length);
  const loadedFullTextLength = canShowFullText ? Math.min(Math.max(fullTextLength, previewBody.length), content.body.length) : content.body.length;
  const visibleFullTextLength = showFullText && canShowFullText ? loadedFullTextLength : content.body.length;
  const visibleBody = isPreview ? previewBody : showFullText && canShowFullText ? content.body.slice(0, visibleFullTextLength) : content.body;
  const renderFullMarkdown = isMarkdown && showFullText && canShowFullText;
  const renderAsPlainText = showFullText && canShowFullText && !isMarkdown;
  const isBackgroundLoadingFullText = canShowFullText && loadedFullTextLength < content.body.length;
  const isFullTextReady = canShowFullText && loadedFullTextLength >= content.body.length;
  const isChunkingFullText = showFullText && isBackgroundLoadingFullText;
  const matchCount = searchTerm ? countMatches(visibleBody, searchTerm) : 0;
  const searchPlaceholder = isPreview
    ? 'Search in preview...'
    : isChunkingFullText
      ? 'Search in loaded text...'
      : 'Search in this file...';
  const searchScopeLabel = isPreview ? 'preview ' : isChunkingFullText ? 'loaded ' : '';

  useEffect(() => {
    setSearchTerm('');
    setShowFullText(false);
    setHasAutoShownFullText(false);
    setFullTextLength(0);
  }, [content.body, content.title]);

  useEffect(() => {
    if (!canShowFullText) {
      return;
    }

    let cancelled = false;
    setFullTextLength((current) => (current > 0 ? current : initialFullTextLength));

    const loadNextChunk = () => {
      window.setTimeout(() => {
        if (cancelled) {
          return;
        }

        setFullTextLength((current) => {
          const nextLength = Math.min(Math.max(current, initialFullTextLength) + modalPlainTextChunkSize, content.body.length);

          if (nextLength < content.body.length) {
            loadNextChunk();
          }

          return nextLength;
        });
      }, modalPlainTextChunkDelayMs);
    };

    loadNextChunk();

    return () => {
      cancelled = true;
    };
  }, [canShowFullText, content.body.length, initialFullTextLength]);

  useEffect(() => {
    if (!isFullTextReady || showFullText || hasAutoShownFullText) {
      return;
    }

    setShowFullText(true);
    setHasAutoShownFullText(true);
  }, [hasAutoShownFullText, isFullTextReady, showFullText]);

  return (
    <div className={styles.modalOverlay} onMouseDown={onClose} role="presentation">
      <section
        aria-modal="true"
        className={cn(styles.detailModal, canShowFullText && styles.previewDetailModal)}
        onMouseDown={(event) => event.stopPropagation()}
        role="dialog"
      >
        <header>
          <div>
            <h2>{content.title}</h2>
            {content.meta?.length ? (
              <dl>
                {content.meta.map(([label, value]) => (
                  <div key={`${label}-${value}`}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </div>
          <button aria-label="Close" onClick={onClose} type="button">
            <X aria-hidden="true" size={20} />
          </button>
        </header>
        <label className={styles.modalSearch}>
          <Search aria-hidden="true" size={18} />
          <input
            onChange={(event) => setSearchTerm(event.target.value)}
            placeholder={searchPlaceholder}
            value={searchTerm}
          />
          <span>{searchTerm ? `${matchCount} ${searchScopeLabel}match${matchCount === 1 ? '' : 'es'}` : 'Search'}</span>
        </label>
        <div className={styles.modalBody}>
          {isMermaid ? (
            <MermaidPreview source={visibleBody} searchTerm={searchTerm} />
          ) : renderFullMarkdown ? (
            <ChunkedMarkdownPreview markdown={visibleBody} searchTerm={searchTerm} />
          ) : isMarkdown && !renderAsPlainText ? (
            <MarkdownPreview markdown={visibleBody} searchTerm={searchTerm} />
          ) : (
            <pre>
              <code>{highlightText(visibleBody, searchTerm)}</code>
            </pre>
          )}
        </div>
      </section>
    </div>
  );
}

function ArtifactEditModal({
  content,
  onClose,
}: {
  content: ArtifactEditModalContent;
  onClose: () => void;
}) {
  const initialEditorMarkdown = previewModalBody(content.body, modalMarkdownEditPreviewLimit);
  const baseEditorMarkdownRef = useRef(initialEditorMarkdown);
  const loadedTextLengthRef = useRef(initialEditorMarkdown.length);
  const visibleCoversFullBodyRef = useRef(initialEditorMarkdown.length >= content.body.length);
  const editedBeforeReadyRef = useRef(false);
  const editorElementRef = useRef<HTMLDivElement | null>(null);
  const [savedBody, setSavedBody] = useState(content.body);
  const [editorMarkdown, setEditorMarkdown] = useState(initialEditorMarkdown);
  const [editorReady, setEditorReady] = useState(initialEditorMarkdown.length >= content.body.length);
  const [hasLocalEdits, setHasLocalEdits] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const hasChanges = editorReady && hasLocalEdits;

  useEffect(() => {
    const previewBody = previewModalBody(content.body, modalMarkdownEditPreviewLimit);
    const previewCoversFullBody = previewBody.length >= content.body.length;

    setEditorMarkdown(previewBody);
    setEditorReady(previewCoversFullBody);
    setSavedBody(content.body);
    baseEditorMarkdownRef.current = previewBody;
    loadedTextLengthRef.current = previewBody.length;
    visibleCoversFullBodyRef.current = previewCoversFullBody;
    editedBeforeReadyRef.current = false;
    setHasLocalEdits(false);
    setError(null);
    setStatus(null);
    setSaving(false);
  }, [content.body, content.title]);

  useEffect(() => {
    if (editorReady) {
      return;
    }

    let cancelled = false;

    const loadNextChunk = () => {
      window.setTimeout(() => {
        if (cancelled) {
          return;
        }

        const nextLength = Math.min(
          Math.max(loadedTextLengthRef.current, modalMarkdownEditPreviewLimit) + modalMarkdownEditChunkSize,
          savedBody.length,
        );
        const isComplete = nextLength >= savedBody.length;
        const nextMarkdown = isComplete ? savedBody : previewModalBody(savedBody, nextLength);

        loadedTextLengthRef.current = nextLength;

        if (!editedBeforeReadyRef.current) {
          baseEditorMarkdownRef.current = nextMarkdown;
          visibleCoversFullBodyRef.current = isComplete;
          setEditorMarkdown(nextMarkdown);
        }

        if (isComplete) {
          setEditorReady(true);
          return;
        }

        loadNextChunk();
      }, modalMarkdownEditChunkDelayMs);
    };

    loadNextChunk();

    return () => {
      cancelled = true;
    };
  }, [editorReady, savedBody]);

  const readVisibleEditorMarkdown = () =>
    editorElementRef.current ? markdownFromEditableElement(editorElementRef.current) : editorMarkdown;

  const buildDraftBody = () => {
    const visibleMarkdown = readVisibleEditorMarkdown();

    if (visibleCoversFullBodyRef.current) {
      return visibleMarkdown;
    }

    return reconcileEditedMarkdownPreview(savedBody, baseEditorMarkdownRef.current, visibleMarkdown);
  };

  const handleEditorInput = useCallback(() => {
    if (!visibleCoversFullBodyRef.current) {
      editedBeforeReadyRef.current = true;
    }

    setHasLocalEdits(true);
    setError(null);
    setStatus(null);
  }, []);

  const saveChanges = async () => {
    if (!editorReady || !hasChanges || saving) {
      return;
    }

    const nextDraftBody = buildDraftBody();

    if (nextDraftBody === savedBody) {
      setHasLocalEdits(false);
      setStatus('No changes to save.');
      return;
    }

    setError(null);
    setStatus(null);
    setSaving(true);

    try {
      const updatedArtifact = await content.onSave(nextDraftBody);
      const updatedBody = artifactRawText(updatedArtifact);
      const previewBody = previewModalBody(updatedBody, modalMarkdownEditPreviewLimit);
      const previewCoversFullBody = previewBody.length >= updatedBody.length;

      setEditorMarkdown(previewBody);
      setEditorReady(previewCoversFullBody);
      setSavedBody(updatedBody);
      baseEditorMarkdownRef.current = previewBody;
      loadedTextLengthRef.current = previewBody.length;
      visibleCoversFullBodyRef.current = previewCoversFullBody;
      editedBeforeReadyRef.current = false;
      setHasLocalEdits(false);
      setStatus('Saved changes.');
      content.onSaved?.(updatedArtifact);
    } catch (saveError) {
      setError(saveError instanceof Error ? saveError.message : 'Unable to save artifact.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className={styles.modalOverlay} onMouseDown={onClose} role="presentation">
      <section
        aria-modal="true"
        className={cn(styles.detailModal, styles.artifactEditorModal)}
        onMouseDown={(event) => event.stopPropagation()}
        role="dialog"
      >
        <header>
          <div>
            <h2>{content.title}</h2>
            {content.meta?.length ? (
              <dl>
                {content.meta.map(([label, value]) => (
                  <div key={`${label}-${value}`}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </div>
          <button aria-label="Close editor" onClick={onClose} type="button">
            <X aria-hidden="true" size={20} />
          </button>
        </header>

        <ReadableMarkdownEditor
          editable
          editorRef={editorElementRef}
          key={`${content.title}-${savedBody.length}`}
          markdown={editorMarkdown}
          onInput={handleEditorInput}
        />

        <footer className={styles.artifactEditorFooter}>
          <div>
            {error ? <p className={styles.formError}>{error}</p> : null}
            {status && !error ? <p className={styles.note}>{status}</p> : null}
          </div>
          <div className={styles.artifactEditorActions}>
            <button className={styles.artifactEditorPrimaryButton} disabled={!editorReady || !hasChanges || saving} onClick={() => void saveChanges()} type="button">
              <Save aria-hidden="true" size={17} />
              {saving ? 'Saving...' : 'Save'}
            </button>
          </div>
        </footer>
      </section>
    </div>
  );
}

const ReadableMarkdownEditor = memo(function ReadableMarkdownEditor({
  editable,
  editorRef,
  markdown,
  onInput,
}: {
  editable: boolean;
  editorRef: Ref<HTMLDivElement>;
  markdown: string;
  onInput: () => void;
}) {
  const chunks = useMemo(() => chunkMarkdownForPreview(markdown, modalMarkdownEditChunkSize), [markdown]);
  const handleInput = useCallback(() => {
    if (editable) {
      onInput();
    }
  }, [editable, onInput]);

  return (
    <div
      aria-label="Markdown editor"
      aria-readonly={!editable}
      className={cn(styles.markdownPreview, styles.artifactReadableEditor)}
      contentEditable={editable}
      onInput={handleInput}
      ref={editorRef}
      role="textbox"
      suppressContentEditableWarning
    >
      {chunks.map((chunk, index) => (
        <EditableMarkdownChunk key={`editable-markdown-${index}`} markdown={chunk} />
      ))}
    </div>
  );
});

const EditableMarkdownChunk = memo(function EditableMarkdownChunk({ markdown }: { markdown: string }) {
  const editorComponents = useMemo(() => markdownComponents('', undefined), []);

  return (
    <div className={styles.markdownChunk}>
      <ReactMarkdown components={editorComponents} remarkPlugins={[remarkGfm]}>
        {markdown}
      </ReactMarkdown>
    </div>
  );
});

function markdownFromEditableElement(element: HTMLElement) {
  return markdownFromChildNodes(element.childNodes)
    .replace(/\u00a0/g, ' ')
    .replace(/[ \t]+\n/g, '\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}

function reconcileEditedMarkdownPreview(fullMarkdown: string, originalPreview: string, editedPreview: string) {
  if (editedPreview === originalPreview) {
    return fullMarkdown;
  }

  const suffixStart = fullMarkdown.startsWith(originalPreview)
    ? originalPreview.length
    : commonPrefixLength(fullMarkdown, originalPreview);
  const suffix = fullMarkdown.slice(suffixStart);

  if (!suffix) {
    return editedPreview.trim();
  }

  const separator = editedPreview.endsWith('\n') || suffix.startsWith('\n') ? '' : '\n';

  return `${editedPreview}${separator}${suffix}`.trim();
}

function commonPrefixLength(left: string, right: string) {
  const limit = Math.min(left.length, right.length);
  let index = 0;

  while (index < limit && left[index] === right[index]) {
    index += 1;
  }

  return index;
}

function markdownFromChildNodes(nodes: NodeListOf<ChildNode> | ChildNode[]) {
  return Array.from(nodes)
    .map((node) => markdownFromBlockNode(node))
    .filter(Boolean)
    .join('\n\n');
}

function markdownFromBlockNode(node: ChildNode): string {
  if (node.nodeType === Node.TEXT_NODE) {
    return node.textContent?.trim() ?? '';
  }

  if (!(node instanceof HTMLElement)) {
    return '';
  }

  const tagName = node.tagName.toLowerCase();

  if (/^h[1-6]$/.test(tagName)) {
    return `${'#'.repeat(Number(tagName.slice(1)))} ${inlineMarkdownFromNodes(node.childNodes).trim()}`;
  }

  if (tagName === 'p') {
    return inlineMarkdownFromNodes(node.childNodes).trim();
  }

  if (tagName === 'ul' || tagName === 'ol') {
    return markdownFromList(node, tagName === 'ol', 0);
  }

  if (tagName === 'pre') {
    const code = node.querySelector('code');
    const language = code?.dataset.language ?? '';
    const source = (code?.textContent ?? node.textContent ?? '').replace(/\n$/, '');

    return `\`\`\`${language}\n${source}\n\`\`\``;
  }

  if (tagName === 'blockquote') {
    return markdownFromChildNodes(node.childNodes)
      .split('\n')
      .map((line) => `> ${line}`)
      .join('\n');
  }

  if (tagName === 'table') {
    return markdownFromTable(node);
  }

  if (tagName === 'hr') {
    return '---';
  }

  if (tagName === 'br') {
    return '\n';
  }

  return markdownFromChildNodes(node.childNodes);
}

function inlineMarkdownFromNodes(nodes: NodeListOf<ChildNode> | ChildNode[]) {
  return Array.from(nodes).map((node) => inlineMarkdownFromNode(node)).join('');
}

function inlineMarkdownFromNode(node: ChildNode): string {
  if (node.nodeType === Node.TEXT_NODE) {
    return node.textContent?.replace(/\u00a0/g, ' ') ?? '';
  }

  if (!(node instanceof HTMLElement)) {
    return '';
  }

  const tagName = node.tagName.toLowerCase();

  if (tagName === 'br') {
    return '\n';
  }

  if (tagName === 'code') {
    return `\`${node.textContent ?? ''}\``;
  }

  if (tagName === 'strong' || tagName === 'b') {
    return `**${inlineMarkdownFromNodes(node.childNodes)}**`;
  }

  if (tagName === 'em' || tagName === 'i') {
    return `*${inlineMarkdownFromNodes(node.childNodes)}*`;
  }

  if (tagName === 'del' || tagName === 's') {
    return `~~${inlineMarkdownFromNodes(node.childNodes)}~~`;
  }

  if (tagName === 'a') {
    const text = inlineMarkdownFromNodes(node.childNodes) || node.textContent || '';
    const href = node.getAttribute('href');

    return href ? `[${text}](${href})` : text;
  }

  if (tagName === 'img') {
    const alt = node.getAttribute('alt') ?? '';
    const src = node.getAttribute('src') ?? '';

    return src ? `![${alt}](${src})` : alt;
  }

  if (tagName === 'p') {
    return inlineMarkdownFromNodes(node.childNodes);
  }

  return inlineMarkdownFromNodes(node.childNodes);
}

function markdownFromList(list: HTMLElement, ordered: boolean, depth: number): string {
  return Array.from(list.children)
    .filter((child): child is HTMLElement => child instanceof HTMLElement && child.tagName.toLowerCase() === 'li')
    .map((item, index) => {
      const nestedLists: HTMLElement[] = [];
      const contentNodes = Array.from(item.childNodes).filter((child) => {
        if (child instanceof HTMLElement && ['ol', 'ul'].includes(child.tagName.toLowerCase())) {
          nestedLists.push(child);
          return false;
        }

        return true;
      });
      const marker = ordered ? `${index + 1}.` : '-';
      const indent = '  '.repeat(depth);
      const body = inlineMarkdownFromNodes(contentNodes).trim() || markdownFromChildNodes(contentNodes).trim();
      const nested: string = nestedLists
        .map((nestedList) => markdownFromList(nestedList, nestedList.tagName.toLowerCase() === 'ol', depth + 1))
        .filter(Boolean)
        .join('\n');

      return [body ? `${indent}${marker} ${body}` : `${indent}${marker}`, nested].filter(Boolean).join('\n');
    })
    .join('\n');
}

function markdownFromTable(table: HTMLElement) {
  const rows = Array.from(table.querySelectorAll('tr')).map((row) =>
    Array.from(row.querySelectorAll('th,td')).map((cell) => (cell.textContent ?? '').replace(/\|/g, '\\|').trim()),
  );

  if (!rows.length) {
    return '';
  }

  const columnCount = Math.max(...rows.map((row) => row.length));
  const normalizedRows = rows.map((row) => [...row, ...Array(Math.max(0, columnCount - row.length)).fill('')]);
  const [header, ...bodyRows] = normalizedRows;
  const separator = Array.from({ length: columnCount }, () => '---');

  return [header, separator, ...bodyRows].map((row) => `| ${row.join(' | ')} |`).join('\n');
}

function previewModalBody(body: string, limit: number) {
  if (body.length <= limit) {
    return body;
  }

  const boundary = body.lastIndexOf('\n', limit);
  const previewEnd = boundary > Math.floor(limit * 0.65) ? boundary : limit;

  return body.slice(0, previewEnd).trimEnd();
}

function MermaidPreview({ searchTerm, source }: { searchTerm: string; source: string }) {
  const { renderedSvg, renderError, mermaidSource } = useRenderedMermaid(source, 'artifact-mermaid');

  return (
    <div className={styles.modalMermaidPreview}>
      {renderedSvg ? (
        <div className={styles.modalMermaidDiagram} dangerouslySetInnerHTML={{ __html: renderedSvg }} />
      ) : (
        <pre>
          <code>{highlightText(source, searchTerm)}</code>
        </pre>
      )}
      {renderError ? <p className={styles.note}>{renderError}</p> : null}
      <details className={styles.modalMermaidSource}>
        <summary>Mermaid source</summary>
        <pre>
          <code>{highlightText(mermaidSource, searchTerm)}</code>
        </pre>
      </details>
    </div>
  );
}

function MarkdownMermaidPreview({ searchTerm, source }: { searchTerm: string; source: string }) {
  const { renderedSvg, renderError, mermaidSource } = useRenderedMermaid(source, 'markdown-mermaid');

  return (
    <figure className={styles.markdownMermaidPreview}>
      {renderedSvg ? (
        <div className={styles.markdownMermaidDiagram} dangerouslySetInnerHTML={{ __html: renderedSvg }} />
      ) : (
        <pre>
          <code>{highlightText(source, searchTerm)}</code>
        </pre>
      )}
      {renderError ? <p className={styles.note}>{renderError}</p> : null}
      <details className={styles.markdownMermaidSource}>
        <summary>Mermaid source</summary>
        <pre>
          <code>{highlightText(mermaidSource, searchTerm)}</code>
        </pre>
      </details>
    </figure>
  );
}

function useRenderedMermaid(source: string, idPrefix: string) {
  const [renderedSvg, setRenderedSvg] = useState('');
  const [renderError, setRenderError] = useState('');
  const instanceId = useId();
  const mermaidSource = normalizeMermaidSource(source);

  useEffect(() => {
    let cancelled = false;
    const renderId = `${idPrefix}-${sanitizeDomId(instanceId)}-${Math.abs(hashString(mermaidSource))}`;

    mermaidRenderer.initialize({
      flowchart: {
        curve: 'basis',
        htmlLabels: false,
        nodeSpacing: 44,
        rankSpacing: 64,
        useMaxWidth: true,
      },
      securityLevel: 'strict',
      startOnLoad: false,
      theme: 'base',
      themeVariables: {
        edgeLabelBackground: '#ffffff',
        fontFamily: 'Inter, Arial, sans-serif',
        lineColor: '#64748b',
        mainBkg: '#ffffff',
        nodeBorder: '#94a3b8',
        primaryColor: '#eff6ff',
        primaryTextColor: '#0f172a',
        tertiaryColor: '#ecfdf5',
      },
    });

    void mermaidRenderer
      .render(renderId, mermaidSource)
      .then(({ svg }) => {
        if (!cancelled) {
          setRenderedSvg(svg);
          setRenderError('');
        }
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setRenderedSvg('');
          setRenderError(error instanceof Error ? error.message : 'Mermaid diagram could not be rendered.');
        }
      });

    return () => {
      cancelled = true;
    };
  }, [idPrefix, instanceId, mermaidSource]);

  return { renderedSvg, renderError, mermaidSource };
}

function MarkdownPreview({
  headingPrefix,
  markdown,
  searchTerm,
}: {
  headingPrefix?: string;
  markdown: string;
  searchTerm: string;
}) {
  return (
    <div className={styles.markdownPreview}>
      <MarkdownSegmentPreview headingPrefix={headingPrefix} markdown={markdown} searchTerm={searchTerm} />
    </div>
  );
}

function ChunkedMarkdownPreview({ markdown, searchTerm }: { markdown: string; searchTerm: string }) {
  const chunks = useMemo(() => chunkMarkdownForPreview(markdown, modalPlainTextChunkSize), [markdown]);

  return (
    <div className={styles.markdownPreview}>
      {chunks.map((chunk, index) => (
        <div className={styles.markdownChunk} key={`${index}-${chunk.length}`}>
          <MarkdownSegmentPreview headingPrefix={`chunk-${index}`} markdown={chunk} searchTerm={searchTerm} />
        </div>
      ))}
    </div>
  );
}

function MarkdownSegmentPreview({
  headingPrefix,
  markdown,
  searchTerm,
}: {
  headingPrefix?: string;
  markdown: string;
  searchTerm: string;
}) {
  const segments = useMemo(() => splitMarkdownMermaidBlocks(markdown), [markdown]);

  return (
    <>
      {segments.map((segment, index) =>
        segment.type === 'mermaid' ? (
          <MarkdownMermaidPreview key={`mermaid-${index}`} searchTerm={searchTerm} source={segment.body} />
        ) : (
          <ReactMarkdown key={`markdown-${index}`} components={markdownComponents(searchTerm, headingPrefix)} remarkPlugins={[remarkGfm]}>
            {segment.body}
          </ReactMarkdown>
        ),
      )}
    </>
  );
}

function chunkMarkdownForPreview(markdown: string, targetLength: number) {
  const lines = markdown.match(/[^\n]*\n|[^\n]+$/g) ?? [];
  const chunks: string[] = [];
  let current = '';
  let inFence = false;

  lines.forEach((line) => {
    const isFence = /^[ \t]{0,3}(`{3,}|~{3,})/.test(line);
    const isBoundary = /^#{1,4}\s+/.test(line) || !line.trim();

    if (!inFence && current.length >= targetLength && (isBoundary || current.length >= targetLength * 1.45)) {
      chunks.push(current.trimEnd());
      current = '';
    }

    current += line;

    if (isFence) {
      inFence = !inFence;
    }
  });

  if (current.trim()) {
    chunks.push(current.trimEnd());
  }

  return chunks.length ? chunks : [markdown];
}

function markdownComponents(searchTerm: string, headingPrefix?: string): Components {
  const headingAttributes = (children: ReactNode) => {
    if (!headingPrefix) {
      return {};
    }

    const headingId = slugify(childrenToPlainText(children));

    return {
      'data-heading-id': headingId,
      id: `${headingPrefix}-${headingId}`,
    };
  };

  return {
    a: ({ children, href }) => (
      <a href={href} rel="noreferrer" target="_blank">
        {highlightMarkdownChildren(children, searchTerm)}
      </a>
    ),
    code: ({ children, className }) => {
      const language = /language-(\w+)/.exec(className ?? '')?.[1];

      return (
        <code data-language={language}>
          {highlightMarkdownChildren(children, searchTerm)}
        </code>
      );
    },
    h1: ({ children }) => <h1 {...headingAttributes(children)}>{highlightMarkdownChildren(children, searchTerm)}</h1>,
    h2: ({ children }) => <h2 {...headingAttributes(children)}>{highlightMarkdownChildren(children, searchTerm)}</h2>,
    h3: ({ children }) => <h3 {...headingAttributes(children)}>{highlightMarkdownChildren(children, searchTerm)}</h3>,
    h4: ({ children }) => <h4 {...headingAttributes(children)}>{highlightMarkdownChildren(children, searchTerm)}</h4>,
    li: ({ children }) => <li>{highlightMarkdownChildren(children, searchTerm)}</li>,
    p: ({ children }) => <p>{highlightMarkdownChildren(children, searchTerm)}</p>,
    td: ({ children }) => <td>{highlightMarkdownChildren(children, searchTerm)}</td>,
    th: ({ children }) => <th>{highlightMarkdownChildren(children, searchTerm)}</th>,
  };
}

function highlightMarkdownChildren(children: ReactNode, searchTerm: string): ReactNode {
  if (typeof children === 'string') {
    return highlightText(children, searchTerm);
  }

  if (Array.isArray(children)) {
    return children.map((child, index) => <span key={index}>{highlightMarkdownChildren(child, searchTerm)}</span>);
  }

  return children;
}

function childrenToPlainText(children: ReactNode): string {
  if (typeof children === 'string' || typeof children === 'number') {
    return String(children);
  }

  if (Array.isArray(children)) {
    return children.map(childrenToPlainText).join('');
  }

  if (isValidElement<{ children?: ReactNode }>(children)) {
    return childrenToPlainText(children.props.children);
  }

  return '';
}

function markdownTocFromContent(markdown: string): MarkdownTocItem[] {
  return markdown
    .split(/\r?\n/)
    .map((line) => {
      const match = /^(#{1,3})\s+(.+?)\s*#*\s*$/.exec(line.trim());

      if (!match) {
        return null;
      }

      const label = cleanMarkdownHeading(match[2]);

      if (!label) {
        return null;
      }

      return {
        id: slugify(label),
        label,
        level: match[1].length,
      };
    })
    .filter((item): item is MarkdownTocItem => Boolean(item));
}

function cleanMarkdownHeading(value: string) {
  return value
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/[`*_~]/g, '')
    .replace(/<[^>]+>/g, '')
    .trim();
}

function slugify(value: string) {
  const slug = value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');

  return slug || 'section';
}

function futureStateOutputArtifacts(futureStateRef: string | null, artifactRefs: Array<[string, string]>): FutureStateOutputArtifact[] {
  const artifactRefMap = new Map(artifactRefs);
  const baseRef = artifactRefMap.get('future_state_brief_ref') ?? artifactRefMap.get('json_ref') ?? futureStateRef;
  const knownKeys = new Set(
    futureStateOutputDefinitions.flatMap((definition) => [definition.artifactKey, ...(definition.alternateKeys ?? [])]),
  );
  const outputs: FutureStateOutputArtifact[] = [];
  const seenRefs = new Set<string>();

  futureStateOutputDefinitions.forEach((definition) => {
    const registeredRef = [definition.artifactKey, ...(definition.alternateKeys ?? [])]
      .map((key) => artifactRefMap.get(key))
      .find((ref): ref is string => Boolean(ref));
    const artifactRef = registeredRef ?? (baseRef ? futureStateSiblingRef(baseRef, definition.suffix) : null);

    if (!artifactRef) {
      return;
    }

    const normalizedRef = normalizeArtifactRefForCompare(artifactRef);

    if (seenRefs.has(normalizedRef)) {
      return;
    }

    seenRefs.add(normalizedRef);
    outputs.push({
      artifactKey: definition.artifactKey,
      artifactRef,
      description: definition.description,
      label: definition.label,
      source: registeredRef ? 'registered' : 'derived',
    });
  });

  artifactRefs.forEach(([artifactKey, artifactRef]) => {
    if (!artifactRef || knownKeys.has(artifactKey) || !isMarkdownArtifactRef(artifactKey, artifactRef)) {
      return;
    }

    const normalizedRef = normalizeArtifactRefForCompare(artifactRef);

    if (seenRefs.has(normalizedRef)) {
      return;
    }

    seenRefs.add(normalizedRef);
    outputs.push({
      artifactKey,
      artifactRef,
      description: 'Additional Business Analysis & Future-State Agent artifact reference returned by the backend.',
      label: readableLabel(artifactKey),
      source: 'registered',
    });
  });

  return outputs;
}

function futureStateSiblingRef(futureStateRef: string, suffix: string) {
  const normalizedRef = futureStateRef.replace(/\\/g, '/');
  const match = /^(.*\/)?([^/]+)_future_state_brief\.json$/i.exec(normalizedRef);

  if (!match) {
    return null;
  }

  return `${match[1] ?? ''}${match[2]}_${suffix}`;
}

function normalizeArtifactRefForCompare(artifactRef: string) {
  return artifactRef.replace(/\\/g, '/').toLowerCase();
}

function emptyDocumentationDocumentState(): Record<DocumentationDocumentTab, DocumentationDocumentState> {
  return {
    functional: {
      artifact: null,
      body: '',
      error: null,
      loading: false,
    },
    technical: {
      artifact: null,
      body: '',
      error: null,
      loading: false,
    },
  };
}

function artifactContentText(artifact: PipelineArtifactContent) {
  const content = artifactRawText(artifact);

  return isMarkdownArtifact(artifact) ? humanizeGeneratedTimestamps(content) : content;
}

function artifactRawText(artifact: PipelineArtifactContent) {
  return typeof artifact.content === 'string' ? artifact.content : JSON.stringify(artifact.content, null, 2);
}

function artifactEditModalContent(
  artifact: PipelineArtifactContent,
  onSave: (body: string) => Promise<PipelineArtifactContent>,
  onSaved?: (artifact: PipelineArtifactContent) => void,
  title = `Edit ${artifactNameFromRef(artifact.artifact_key, artifact.artifact_ref)}`,
): ArtifactEditModalContent {
  return {
    body: artifactRawText(artifact),
    meta: [
      ['Artifact key', artifact.artifact_key],
      ['Artifact ref', artifact.artifact_ref],
      ['Content type', artifact.content_type],
    ],
    onSave,
    onSaved,
    title,
  };
}

function humanizeGeneratedTimestamps(markdown: string) {
  return markdown.replace(/^(\*\*Generated:\*\*\s*)(\d{4}-\d{2}-\d{2}T[^\s]+)(.*)$/gm, (match, prefix, timestamp, suffix) => {
    const formatted = formatHumanGeneratedTimestamp(timestamp);

    return formatted ? `${prefix}${formatted}${suffix}` : match;
  });
}

function formatHumanGeneratedTimestamp(value: string) {
  const date = new Date(normalizeIsoTimestampForDate(value));

  if (Number.isNaN(date.getTime())) {
    return null;
  }

  const formatted = new Intl.DateTimeFormat('en-US', {
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    month: 'short',
    timeZone: humanGeneratedDisplayTimeZone,
    year: 'numeric',
  }).format(date);

  return `${formatted} ${humanGeneratedDisplayTimeZoneLabel}`;
}

function normalizeIsoTimestampForDate(value: string) {
  return value.replace(/(\.\d{3})\d+/, '$1');
}

function artifactModalFormat(artifact: PipelineArtifactContent): DetailModalContent['format'] {
  if (isMermaidArtifact(artifact)) {
    return 'mermaid';
  }

  return isMarkdownArtifact(artifact) ? 'markdown' : 'code';
}

function isMermaidArtifact(artifact: PipelineArtifactContent) {
  const artifactKey = artifact.artifact_key.toLowerCase();
  const artifactRef = artifact.artifact_ref.toLowerCase();
  const content = typeof artifact.content === 'string' ? normalizeMermaidSource(artifact.content).trimStart().toLowerCase() : '';

  return (
    artifactKey.includes('diagram') ||
    artifactRef.endsWith('.mmd') ||
    artifactRef.endsWith('.mermaid') ||
    /^(flowchart|graph|sequencediagram|classdiagram|statediagram|erdiagram|journey|gantt|pie|mindmap|timeline)\b/.test(content)
  );
}

function normalizeMermaidSource(source: string) {
  const trimmed = source.trim();
  const fenced = /^```mermaid\s*([\s\S]*?)\s*```$/i.exec(trimmed);

  return fenced?.[1]?.trim() ?? trimmed;
}

function splitMarkdownMermaidBlocks(markdown: string): MarkdownSegment[] {
  const segments: MarkdownSegment[] = [];
  const mermaidFencePattern = /(^|\r?\n)([ \t]{0,3})(`{3,}|~{3,})[ \t]*mermaid[^\n]*\r?\n([\s\S]*?)\r?\n\2\3[ \t]*(?=\r?\n|$)/gi;
  let cursor = 0;
  let match: RegExpExecArray | null;

  while ((match = mermaidFencePattern.exec(markdown))) {
    const blockStart = match.index + match[1].length;
    const markdownBody = markdown.slice(cursor, blockStart);

    if (markdownBody) {
      segments.push({ body: markdownBody, type: 'markdown' });
    }

    segments.push({ body: match[4].trim(), type: 'mermaid' });
    cursor = mermaidFencePattern.lastIndex;
  }

  const remainingMarkdown = markdown.slice(cursor);

  if (remainingMarkdown) {
    segments.push({ body: remainingMarkdown, type: 'markdown' });
  }

  return segments.length ? segments : [{ body: markdown, type: 'markdown' }];
}

function agent4PlanMarkdownForTab(markdown: string, tab: Agent4PlanTab) {
  if (!markdown.trim()) {
    return '';
  }

  if (tab === 'summary') {
    return '';
  }

  if (tab === 'roadmap') {
    return joinMarkdownSections(
      extractMarkdownSection(markdown, 'Migration Blueprint'),
      extractMarkdownSection(markdown, 'Phased Migration Plan'),
    );
  }

  if (tab === 'architecture') {
    return extractMarkdownSection(markdown, 'Architecture Diagrams');
  }

  if (tab === 'topology') {
    return extractMarkdownSection(markdown, 'Environment Topology');
  }

  if (tab === 'iam-network') {
    return (
      extractMarkdownLabeledBlock(markdown, 'Governance and access') ||
      extractMarkdownSection(markdown, 'Implementation Readiness Controls')
    );
  }

  return extractMarkdownSection(markdown, 'Safety, Rollback, And Validation');
}

function joinMarkdownSections(...sections: string[]) {
  return sections.filter((section) => section.trim()).join('\n\n');
}

function extractMarkdownSection(markdown: string, heading: string) {
  const escapedHeading = escapeRegExp(heading);
  const sectionPattern = new RegExp(`(^|\\n)##\\s+${escapedHeading}\\s*\\n([\\s\\S]*?)(?=\\n##\\s+|$)`, 'i');
  const match = sectionPattern.exec(markdown);

  return match ? `## ${heading}\n${match[2].trim()}` : '';
}

function extractMarkdownLabeledBlock(markdown: string, label: string) {
  const escapedLabel = escapeRegExp(label);
  const blockPattern = new RegExp(`(^|\\n)${escapedLabel}:\\s*\\n([\\s\\S]*?)(?=\\n\\n(?:[A-Z][^\\n:]{2,80}:|##\\s+|###\\s+)|$)`, 'i');
  const match = blockPattern.exec(markdown);

  return match ? `## IAM / Network\n\n${label}:\n${match[2].trim()}` : '';
}

function sanitizeDomId(value: string) {
  return value.replace(/[^a-zA-Z0-9_-]/g, '');
}

function isMarkdownArtifact(artifact: PipelineArtifactContent) {
  const artifactKey = artifact.artifact_key.toLowerCase();
  const artifactRef = artifact.artifact_ref.toLowerCase();
  const contentType = artifact.content_type.toLowerCase();

  return (
    artifactKey.includes('markdown') ||
    artifactKey.includes('_md') ||
    artifactRef.endsWith('.md') ||
    artifactRef.endsWith('.markdown') ||
    contentType.includes('markdown')
  );
}

function artifactKeyForReviewArtifact(artifact: ReviewArtifact, artifactRefs: Pipeline['artifactRefs']) {
  if (artifact.artifact_ref) {
    const matched = Object.entries(artifactRefs ?? {}).find(([, value]) => value === artifact.artifact_ref);

    if (matched) {
      return matched[0];
    }
  }

  const keyByType: Record<string, string> = {
    adrs: 'adrs_ref',
    analysis_report: 'analysis_report_ref',
    architecture_diagram: 'architecture_diagram_ref',
    build_spec: 'build_spec_ref',
    final_artifacts_manifest: 'final_artifacts_ref',
    functional_spec: 'functional_spec_ref',
    future_state_brief: 'future_state_brief_ref',
    manifest: 'manifest_ref',
    metadata_sidecar: 'metadata_sidecar_ref',
    migration_plan: 'migration_plan_ref',
    technical_spec: 'technical_spec_ref',
  };

  return keyByType[artifact.artifact_type] ?? null;
}

function visibleReviewArtifacts(artifacts: ReviewArtifact[] = []) {
  return artifacts.filter((artifact) => artifact.artifact_type !== 'agent_4_checkpoint');
}

function reviewArtifactByType(artifacts: ReviewArtifact[], artifactType: string) {
  return artifacts.find((artifact) => artifact.artifact_type === artifactType) ?? null;
}

function reviewArtifactFallbackModal(artifact: ReviewArtifact, message: string, artifactKey?: string): DetailModalContent {
  return {
    body: [message, '', artifact.description ?? '', artifact.artifact_ref ? `Artifact ref: ${artifact.artifact_ref}` : 'Artifact ref is missing.']
      .filter(Boolean)
      .join('\n'),
    meta: [
      ['Artifact key', artifactKey ?? 'unresolved'],
      ['Artifact ref', artifact.artifact_ref ?? 'Missing artifact ref'],
      ['Type', artifact.artifact_type],
    ],
    title: artifact.label,
  };
}

function artifactRefsKeyToMap(value: string) {
  const map = new Map<string, string>();

  if (!value) {
    return map;
  }

  value.split('\u0001').forEach((entry) => {
    const [key, artifactRef = ''] = entry.split('\u0000');

    if (key) {
      map.set(key, artifactRef);
    }
  });

  return map;
}

function pagedItems<T>(items: T[], pageIndex: number, pageSize: number) {
  const pageCount = Math.max(1, Math.ceil(items.length / pageSize));
  const safePageIndex = Math.min(Math.max(pageIndex, 0), pageCount - 1);

  return {
    items: items.slice(safePageIndex * pageSize, safePageIndex * pageSize + pageSize),
    pageCount,
    pageIndex: safePageIndex,
  };
}

function countMatches(value: string, searchTerm: string) {
  const normalizedTerm = searchTerm.trim();

  if (!normalizedTerm) {
    return 0;
  }

  return value.match(new RegExp(escapeRegExp(normalizedTerm), 'gi'))?.length ?? 0;
}

function highlightText(value: string, searchTerm: string): ReactNode {
  const normalizedTerm = searchTerm.trim();

  if (!normalizedTerm) {
    return value;
  }

  const parts = value.split(new RegExp(`(${escapeRegExp(normalizedTerm)})`, 'gi'));

  return parts.map((part, index) =>
    part.toLowerCase() === normalizedTerm.toLowerCase() ? <mark key={`${part}-${index}`}>{part}</mark> : part,
  );
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function ReviewArtifactTable({
  artifacts,
  onDownloadArtifact,
  onEditArtifact,
  onViewArtifact,
}: {
  artifacts: ReviewArtifact[];
  onDownloadArtifact?: (artifact: ReviewArtifact) => void;
  onEditArtifact?: (artifact: ReviewArtifact) => void;
  onViewArtifact?: (artifact: ReviewArtifact) => void;
}) {
  return (
    <section className={styles.tablePanel}>
      <h2>Review Artifacts</h2>
      <div className={styles.artifactList}>
        {artifacts.map((artifact) => (
          <article key={`${artifact.artifact_type}-${artifact.label}-${artifact.artifact_ref ?? 'missing'}`}>
            <FileText aria-hidden="true" size={22} />
            <div>
              <strong>{artifact.label}</strong>
              <span>{artifact.artifact_ref ?? 'Missing artifact ref'}</span>
              <small>
                {artifact.artifact_type} . {artifact.required ? 'required' : 'optional'}
              </small>
            </div>
            {onViewArtifact || onEditArtifact || onDownloadArtifact ? (
              <div className={styles.artifactActions}>
                {onViewArtifact ? (
                  <button onClick={() => onViewArtifact(artifact)} type="button">
                    <Eye aria-hidden="true" size={16} />
                    View
                  </button>
                ) : null}
                {onEditArtifact && artifact.artifact_ref && isMarkdownArtifactRef(artifact.artifact_type, artifact.artifact_ref) ? (
                  <button onClick={() => onEditArtifact(artifact)} type="button">
                    <Pencil aria-hidden="true" size={16} />
                    Edit
                  </button>
                ) : null}
                {onDownloadArtifact ? (
                  <button onClick={() => onDownloadArtifact(artifact)} type="button">
                    <Download aria-hidden="true" size={16} />
                    Download
                  </button>
                ) : null}
              </div>
            ) : null}
          </article>
        ))}
      </div>
    </section>
  );
}

function KeyValueTable({ rows, title }: { rows: Array<[string, string]>; title: string }) {
  return (
    <section className={styles.tablePanel}>
      <h2>{title}</h2>
      <dl className={styles.keyValueGrid}>
        {rows.map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function ErrorPanel({ errors }: { errors: PipelineErrorRecord[] }) {
  if (!errors.length) {
    return null;
  }

  return (
    <section className={styles.errorPanel}>
      <ShieldAlert aria-hidden="true" size={28} />
      <div>
        <strong>Pipeline Error Details</strong>
        <FailureLogList errors={errors} />
      </div>
    </section>
  );
}

function messageForPipelineDetail(pipeline: Pipeline) {
  if (pipeline.status === 'completed' || pipeline.backendStatus === 'COMPLETED') {
    return 'Pipeline completed successfully.';
  }

  if (pipeline.status === 'failed' || pipeline.status === 'blocked') {
    return pipeline.errors?.[0]
      ? safePipelineErrorMessage(pipeline.errors[0])
      : 'Pipeline execution stopped. Open the backend logs for diagnostics.';
  }

  if (pipeline.status === 'review') {
    return safeHitlMessage(pipeline.hitl) ?? 'Human review is waiting. Submit a review decision to continue.';
  }

  return pipeline.message ?? 'Analyse Code Agent and Document Code Agent run through the backend pipeline API. Downstream agents show their backend state when available.';
}

function visiblePipelineErrors(pipeline: Pipeline): PipelineErrorRecord[] {
  if (pipeline.status === 'completed' || pipeline.backendStatus === 'COMPLETED') {
    return [];
  }

  return pipeline.errors ?? [];
}

function phaseExecutionSummary(
  phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>,
  pipeline: Pipeline,
  events: PipelineRunEvent[],
  artifactRefs: Array<[string, string]>,
): PhaseExecutionSummary {
  const stage = stageForPhase(phase);
  const nodeName = stage?.nodeName ?? stage?.id ?? null;
  const nodeEvents = nodeName ? events.filter((event) => event.node_name === nodeName) : [];
  const latestEvent = latestRunEvent(nodeEvents);
  const completed = stage ? isStageCompleted(stage, pipeline, events) : Boolean(artifactRefs.length);
  const review = phaseHasPendingHitl(phase, pipeline);
  const activeErrors = visiblePipelineErrors(pipeline);
  const nodeErrors = errorsForNode(activeErrors, nodeName);
  const running = isPhaseRunning(phase, nodeName, pipeline, nodeEvents);
  const failed =
    !running &&
    !completed &&
    (latestEvent?.status === 'FAILED' ||
      (pipeline.backendStatus === 'FAILED' && Boolean(nodeErrors.length || !nodeName || runningNodeByStatus[pipeline.backendStatus] === nodeName)));

  const state: PhaseExecutionState = running
    ? 'running'
    : failed
      ? 'failed'
      : review
        ? 'review'
        : completed || artifactRefs.length
          ? 'ready'
          : 'not-started';

  return {
    artifactCount: artifactRefs.length,
    completed,
    errors: nodeErrors,
    events: nodeEvents,
    latestEvent,
    nodeName,
    phase,
    state,
  };
}

function phaseToneForExecution(execution: PhaseExecutionSummary): PhaseTone {
  if (execution.state === 'failed') {
    return 'terminated';
  }

  if (execution.state === 'review') {
    return 'hitl';
  }

  if (execution.state === 'running') {
    return 'running';
  }

  if (execution.state === 'ready') {
    return 'completed';
  }

  return 'idle';
}

function phaseToneLabel(tone: PhaseTone, pipeline: Pipeline) {
  if (tone === 'terminated') {
    return pipeline.status === 'blocked' || pipeline.backendStatus === 'BLOCKED' ? 'Blocked' : 'Terminated';
  }

  if (tone === 'hitl') {
    return 'HITL Review';
  }

  if (tone === 'running') {
    return pipeline.statusLabel || 'Running';
  }

  if (tone === 'completed') {
    return 'Completed';
  }

  return pipeline.status === 'draft' ? 'Not Started' : 'Yet to run';
}

function phaseHasPendingHitl(phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>, pipeline: Pipeline) {
  if (phase === 'analysis') {
    return false;
  }

  if (!pipeline.hitl?.pending && pipeline.backendStatus !== 'PENDING_REVIEW') {
    return false;
  }

  const gateId = pipeline.hitl?.gate_id;
  const reviewPhase = currentReviewPhase(pipeline);

  if (gateId === 'human_gateway') {
    return phase === 'documentation';
  }

  if (gateId === 'macro_review_gateway') {
    if (reviewPhase === 'FUTURE_STATE') {
      return phase === 'future-state';
    }

    if (reviewPhase === 'ARCHITECTURE') {
      return phase === 'migration-plan';
    }

    if (reviewPhase === 'IMPLEMENTATION') {
      return phase === 'artifacts';
    }
  }

  if (gateId === 'agent_4_review') {
    return phase === 'migration-plan';
  }

  return pipeline.status === 'review';
}

function activeReviewGateForPhase(phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>, pipeline: Pipeline) {
  if (phase === 'migration-plan' && pipeline.hitl?.pending && pipeline.hitl.gate_id === 'agent_4_review') {
    return 'agent_4_review';
  }

  return 'macro_review_gateway';
}

function runningStatusesForPhase(phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>) {
  const statuses: Partial<Record<Exclude<PipelinePhase, 'review-gate' | 'workflow'>, RunStatus[]>> = {
    analysis: ['ANALYSING'],
    artifacts: ['GENERATING'],
    documentation: ['DOCUMENTING'],
    'future-state': ['DESIGNING'],
    ingestion: ['INITIALISED', 'INGESTING'],
    'migration-plan': ['PLANNING'],
  };

  return statuses[phase] ?? [];
}

function isPhaseRunning(
  phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>,
  nodeName: string | null,
  pipeline: Pipeline,
  events: PipelineRunEvent[],
) {
  if (pipeline.backendStatus && runningStatusesForPhase(phase).includes(pipeline.backendStatus)) {
    return true;
  }

  if (!nodeName) {
    return false;
  }

  const latestStart = latestRunEvent(events.filter((event) => event.status === 'STARTED'));
  const latestTerminal = latestRunEvent(events.filter((event) => isTerminalNodeStatus(event.status)));

  return Boolean(latestStart && (!latestTerminal || timestampMs(latestStart.timestamp) > timestampMs(latestTerminal.timestamp)));
}

function stageForPhase(phase: Exclude<PipelinePhase, 'review-gate' | 'workflow'>) {
  const stageIds: Partial<Record<Exclude<PipelinePhase, 'review-gate' | 'workflow'>, string>> = {
    analysis: 'agent_1',
    artifacts: 'agent_5',
    documentation: 'agent_2',
    'future-state': 'agent_3',
    ingestion: 'ingestion',
    'migration-plan': 'agent_4',
  };
  const stageId = stageIds[phase];

  return stageId ? stageOrder.find((stage) => stage.id === stageId) ?? null : null;
}

function analysisMetricsForPipeline(
  pipeline: Pipeline,
  artifactRefs: Array<[string, string]>,
  runHistory: PipelineRunEvent[],
): Array<[string, string]> {
  const reviewCount = visibleReviewArtifacts(pipeline.hitl?.review_artifacts).length;
  const errorCount = pipeline.errors?.length ?? 0;

  return [
    ['Artifact refs', String(artifactRefs.length)],
    ['Run events', String(runHistory.length)],
    ['Review items', String(reviewCount)],
    ['Backend errors', String(errorCount)],
  ];
}

function analysisFindingsForPipeline(pipeline: Pipeline): AnalysisFinding[] {
  const errors = pipeline.errors ?? [];

  if (!errors.length) {
    return analysisFindings.map((finding) => ({
      ...finding,
      sources: finding.sources === 'daily_aggregations' ? sourceLabelForPipeline(pipeline) : finding.sources,
      targets: finding.targets === 'daily_summary' ? targetLabelForPipeline(pipeline) : finding.targets,
    }));
  }

  return errors.map((error, index) => ({
    actions: ['View logs'],
    confidence: 'LOW',
    description: safePipelineErrorMessage(error),
    file: error.node_name ?? 'backend pipeline',
    id: `backend-error-${index}`,
    kind: safePipelineErrorTitle(error),
    reviewNote: isAgent5SnapshotInterruption(error)
      ? 'Generated artifacts available; resume Agent 5 for final validation'
      : error.recoverable === false
        ? 'Non-recoverable backend issue'
        : 'Backend issue needs review',
    sources: sourceLabelForPipeline(pipeline),
    targets: targetLabelForPipeline(pipeline),
  }));
}

function analysisMetricsForReport(
  report: Record<string, unknown>,
  pipeline: Pipeline,
): Array<[string, string]> {
  const sourceIngestion = recordField(report, 'source_ingestion');
  const transformations = recordArrayField(report, 'transformation_steps');
  const businessRuleCount = recordArrayField(report, 'business_rules').length + recordArrayField(report, 'low_confidence_business_rules').length;
  const legacySourceCount = recordArrayField(report, 'legacy_sources').length;
  const filesScanned = numberField(sourceIngestion, 'files_scanned') ?? legacySourceCount;

  return [
    ['Files scanned', formatMetricNumber(filesScanned)],
    ['Transformations', formatMetricNumber(transformations.length)],
    ['Business rules', formatMetricNumber(businessRuleCount)],
  ].map(([label, value]) => [label, value || pipeline.statusLabel] as [string, string]);
}

function analysisFindingsForReport(report: Record<string, unknown>, pipeline: Pipeline): AnalysisFinding[] {
  const sourcesById = sourceFileMapForReport(report);
  const transformationFindings = recordArrayField(report, 'transformation_steps').map((step, index) => {
    const evidence = recordField(step, 'evidence');
    const stepId = stringField(step, 'step_id') || `step-${index + 1}`;
    const sourceFileId = stringField(step, 'source_file_id');
    const sourceRef = stringField(evidence, 'source_ref');
    const sourceRange = sourceRangeFromRef(sourceRef, sourceFileId);
    const file = sourceLocationLabel(sourceRef || sourceFileId, sourcesById) || 'legacy source';
    const confidence = confidenceFromValue(stringField(evidence, 'confidence'));
    const operationType = stringField(step, 'operation_type') || 'transformation';
    const operationLabel = lineageOperationLabel(operationType.toLowerCase());
    const confidenceReason = stringField(evidence, 'confidence_reason');

    return {
      actions: ['View code'],
      columns: columnsForStep(report, stepId),
      confidence,
      description: stringField(step, 'description') || stringField(step, 'pseudocode') || 'Transformation detected by Analyse Code Agent.',
      endLine: sourceRange.endLine,
      evidence: [
        ['Step ID', stepId],
        ['Source', sourceLocationLabel(sourceRef || sourceFileId, sourcesById) || 'n/a'],
        ['Confidence reason', confidenceReason || 'n/a'],
      ] as Array<[string, string]>,
      file,
      id: stepId,
      kind: operationLabel,
      pseudocode: stringField(step, 'pseudocode'),
      reviewNote: confidence === 'LOW' ? confidenceReason || 'Requires business confirmation' : undefined,
      sourceFileId: sourceRange.fileId,
      startLine: sourceRange.startLine,
      sources: joinStringList(step.source_tables) || sourceLabelForPipeline(pipeline),
      targets: joinStringList(step.target_tables) || targetLabelForPipeline(pipeline),
    };
  });

  const lowRuleFindings = recordArrayField(report, 'low_confidence_business_rules').map((rule, index) => {
    const citation = recordField(rule, 'citation');
    const sourceRef = stringField(rule, 'source_ref') || sourceRefFromCitation(citation);
    const sourceRange = sourceRangeFromRef(sourceRef);

    return {
      actions: ['View code'],
      confidence: confidenceFromValue(stringField(rule, 'confidence')),
      description: stringField(rule, 'description') || 'Low-confidence business rule candidate.',
      endLine: sourceRange.endLine,
      evidence: [
        ['Rule ID', stringField(rule, 'rule_id') || `low-rule-${index + 1}`],
        ['Source', sourceLocationLabel(sourceRef, sourcesById) || 'n/a'],
        ['Confidence reason', stringField(rule, 'confidence_reason') || 'n/a'],
      ] as Array<[string, string]>,
      file: sourceLocationLabel(sourceRef, sourcesById) || 'business rule evidence',
      id: stringField(rule, 'rule_id') || `low-rule-${index + 1}`,
      kind: stringField(rule, 'rule_type') || 'business_rule',
      pseudocode: stringField(rule, 'inferred_intent') || stringField(rule, 'description'),
      reviewNote: stringField(rule, 'confidence_reason') || 'Requires stakeholder review',
      sourceFileId: sourceRange.fileId,
      startLine: sourceRange.startLine,
      sources: sourceLabelForPipeline(pipeline),
      targets: targetLabelForPipeline(pipeline),
    };
  });

  const findings = [...transformationFindings, ...lowRuleFindings];
  return findings.length ? findings : analysisFindingsForPipeline(pipeline);
}

function businessRuleItemsForReport(report: Record<string, unknown>) {
  const sourcesById = sourceFileMapForReport(report);
  const rules = [...recordArrayField(report, 'business_rules'), ...recordArrayField(report, 'low_confidence_business_rules')];
  const items = rules.map((rule) => {
    const confidence = stringField(rule, 'confidence').toUpperCase();
    const description = stringField(rule, 'description');
    const sourceRef = stringField(rule, 'source_ref') || sourceRefFromCitation(recordField(rule, 'citation'));
    const reviewMarker = rule.flagged_for_review ? 'Review needed' : '';
    const sourceLocation = sourceLocationLabel(sourceRef, sourcesById);

    return [confidence, description, sourceLocation ? `(${sourceLocation})` : '', reviewMarker].filter(Boolean).join(' - ');
  });

  return items.length ? items : businessRuleItems;
}

function warningItemsForReport(report: Record<string, unknown>, pipeline: Pipeline) {
  const sourcesById = sourceFileMapForReport(report);
  const openQuestions = recordArrayField(report, 'open_questions').map((question) => {
    const severity = stringField(question, 'severity').toUpperCase();
    const category = readableLabel(stringField(question, 'category') || 'open question');
    const description = stringField(question, 'description') || stringField(question, 'suggested_clarification');

    return [severity, category, description].filter(Boolean).join(' - ');
  });
  const antiPatterns = recordArrayField(recordField(report, 'anti_patterns_summary'), 'details').map((pattern) => {
    const severity = stringField(pattern, 'severity').toUpperCase();
    const name = readableLabel(stringField(pattern, 'pattern') || 'anti pattern');
    const location = stringField(pattern, 'location');
    const note = stringField(pattern, 'note');
    const sourceLocation = sourceLocationLabel(location, sourcesById);

    return [severity, name, sourceLocation ? `at ${sourceLocation}` : '', note].filter(Boolean).join(' - ');
  });
  const acceptance = recordField(recordField(report, 'coverage_metrics'), 'phase_1_acceptance');
  const blockers = stringArrayField(acceptance, 'blockers');
  const lowRules = recordArrayField(report, 'low_confidence_business_rules').map((rule) => {
    const description = stringField(rule, 'description');

    return description ? `LOW confidence business rule - ${description}` : '';
  });
  const warnings = uniqueValues([...blockers, ...openQuestions, ...antiPatterns, ...lowRules]);

  if (warnings.length) {
    return warnings;
  }

  return pipeline.errors?.length ? pipeline.errors.map((error) => safePipelineErrorMessage(error)) : warningItems;
}

function lineagePreviewForReport(report: Record<string, unknown> | null, pipeline: Pipeline): LineagePreview {
  const fallback: LineagePreview = {
    anomalies: warningItems.slice(0, 2),
    sources: ['customers', 'orders', 'products'],
    target: 'orders_enriched',
    transforms: ['tx::join_1', 'tx::filter_2'],
  };

  if (!report) {
    return fallback;
  }

  const lineage = recordField(report, 'data_lineage');
  const nodes = recordArrayField(lineage, 'nodes');
  const edges = recordArrayField(lineage, 'edges');
  const edgeSources = uniqueValues(edges.map((edge) => stringField(edge, 'from')));
  const edgeTargets = uniqueValues(edges.map((edge) => stringField(edge, 'to')));
  const nodeSources = nodes
    .filter((node) => {
      const type = stringField(node, 'type').toLowerCase();
      return type.includes('source') || type.includes('reference');
    })
    .map((node) => stringField(node, 'id'));
  const nodeTargets = nodes
    .filter((node) => {
      const type = stringField(node, 'type').toLowerCase();
      return type.includes('target') || type.includes('sink');
    })
    .map((node) => stringField(node, 'id'));
  const transformationSteps = recordArrayField(report, 'transformation_steps');
  const stepLabelsById = new Map(
    transformationSteps
      .map((step) => [stringField(step, 'step_id'), lineageStepLabel(step)] as [string, string])
      .filter(([stepId, label]) => stepId && label),
  );
  const sourceLabels = fillToThree(uniqueValues([...nodeSources, ...edgeSources]).map(compactLineageLabel), fallback.sources);
  const targetLabel = compactLineageLabel(uniqueValues([...nodeTargets, ...edgeTargets]).at(-1) || targetLabelForPipeline(pipeline));
  const transformLabels = fillToTwo(
    uniqueValues(
      edges
        .map((edge) => {
          const viaStep = stringField(edge, 'via_step');

          return (viaStep && stepLabelsById.get(viaStep)) || stringField(edge, 'transformation_type');
        })
        .concat(transformationSteps.map(lineageStepLabel)),
    ).map(compactLineageTransformLabel),
    fallback.transforms,
  );

  return {
    anomalies: lineageAnomaliesForReport(report, edges),
    sources: sourceLabels,
    target: targetLabel || fallback.target,
    transforms: transformLabels,
  };
}

function sourceLabelForPipeline(pipeline: Pipeline) {
  const source = pipeline.targetConfig.source;

  if (source.repo_url) {
    return source.repo_url;
  }

  if (source.bucket) {
    return [source.bucket, source.prefix].filter(Boolean).join('/') || source.bucket;
  }

  if (source.path) {
    return source.path;
  }

  return pipeline.targetConfig.source_system || `${source.type} source`;
}

function targetLabelForPipeline(pipeline: Pipeline) {
  return pipeline.targetConfig.target_platform || pipeline.platform || 'Target platform';
}

function targetPlatformKey(pipeline: Pipeline) {
  const value = targetLabelForPipeline(pipeline).toLowerCase();

  if (value.includes('databricks')) {
    return 'databricks';
  }

  if (value.includes('snowflake')) {
    return 'snowflake';
  }

  if (value.includes('local')) {
    return 'local';
  }

  return 'gcp';
}

function targetOptionsForFutureStateBrief(brief: Record<string, unknown>) {
  const targetOptions = recordField(brief, 'target_options_ranked');

  return recordArrayField(targetOptions, 'options')
    .map((option, index) => {
      const services = stringArrayField(option, 'services');

      return {
        optionName: stringField(option, 'option_name'),
        rank: stringField(option, 'rank') || String(index + 1),
        rationale: stringField(option, 'rationale') || joinStringList(option.best_fit_for),
        services: services.length ? services.join(', ') : '-',
      };
    })
    .filter((option) => option.optionName);
}

function sizingEstimatesForFutureStateBrief(brief: Record<string, unknown>) {
  const sizing = recordField(brief, 'sizing_cost_assumptions');
  const recommendedInputs = recordField(brief, 'recommended_architecture_inputs');
  const assumptions = recordArrayField(sizing, 'assumptions').map((assumption) => {
    const title = stringField(assumption, 'title');
    const value = stringField(assumption, 'value');
    const rationale = stringField(assumption, 'rationale');

    return [title && value ? `${title}: ${value}` : title || value, rationale].filter(Boolean).join(' - ');
  });
  const validations = stringArrayField(recommendedInputs, 'sizing_assumptions_to_validate').map((item) => `Validate: ${item}`);
  const caveats = stringArrayField(sizing, 'cost_caveats').map((item) => `Caveat: ${item}`);

  return uniqueValues([...assumptions, ...validations, ...caveats]);
}

function redesignItemsForFutureStateBrief(brief: Record<string, unknown>): Array<[string, string]> {
  const riskRegister = recordField(brief, 'risk_redesign_register');

  return recordArrayField(riskRegister, 'risks')
    .map((risk) => {
      const title = stringField(risk, 'title');
      const recommendation = stringField(risk, 'redesign_recommendation') || stringField(risk, 'mitigation');

      return [title, recommendation] as [string, string];
    })
    .filter(([title, recommendation]) => title && recommendation);
}

function riskRegisterForFutureStateBrief(brief: Record<string, unknown>): Array<[AnalysisConfidence, string]> {
  const riskRegister = recordField(brief, 'risk_redesign_register');

  return recordArrayField(riskRegister, 'risks')
    .map((risk) => {
      const riskId = stringField(risk, 'risk_id');
      const title = stringField(risk, 'title');
      const description = stringField(risk, 'description');
      const mitigation = stringField(risk, 'mitigation');
      const summary = [riskId ? `${riskId}: ${title}` : title, description, mitigation ? `Mitigation: ${mitigation}` : '']
        .filter(Boolean)
        .join(' - ');

      return [confidenceFromValue(stringField(risk, 'severity')), summary] as [AnalysisConfidence, string];
    })
    .filter(([, summary]) => summary);
}

function agent4DraftManifestRows(manifest: Record<string, unknown>): Array<[string, string]> {
  const preHitlCritique = recordField(manifest, 'pre_hitl_critique');
  const sourceArtifacts = recordField(manifest, 'source_artifacts');
  const rows: Array<[string, string]> = [
    ['Status', stringField(manifest, 'status') || 'pending_review'],
    ['Review iteration', stringField(manifest, 'review_iteration') || '0'],
    ['Created at', stringField(manifest, 'created_at')],
    ['Draft plan', stringField(manifest, 'draft_plan_path')],
    ['Review sections', stringArrayField(manifest, 'review_sections').join(', ')],
    ['Pre-HITL critique', stringField(preHitlCritique, 'decision') || 'not recorded'],
    ['Pre-HITL iteration', stringField(preHitlCritique, 'iteration')],
    ['Source fragments', sourceArtifacts ? String(Object.keys(sourceArtifacts).length) : '0'],
  ];

  return rows.filter(([, value]) => value);
}

function roadmapForPipeline(pipeline: Pipeline) {
  const diagram = architectureDiagramForPipeline(pipeline);

  return roadmapPhases.map((phaseItem, index) => {
    if (index === 0) {
      return { ...phaseItem, items: [`Connect ${sourceLabelForPipeline(pipeline)}`, `Prepare ${diagram.landing}`, 'Validate raw data parity'] };
    }

    if (index === 1) {
      return { ...phaseItem, items: [`Deploy jobs to ${diagram.compute}`, 'Migrate transformation logic', 'Run shadow-mode comparison'] };
    }

    if (index === 2) {
      return { ...phaseItem, items: [`Build ${diagram.warehouse} outputs`, 'Apply curated data contracts'] };
    }

    return { ...phaseItem, items: [`Deploy ${diagram.orchestration}`, 'Enable monitoring and alerts', 'Production cutover'] };
  });
}

function architectureDiagramForPipeline(pipeline: Pipeline) {
  const source = pipeline.targetConfig.source.type === 'local' ? 'Local Source' : 'Source DB';
  const diagrams: Record<string, { compute: string; landing: string; orchestration: string; source: string; warehouse: string }> = {
    databricks: {
      compute: 'Databricks Jobs',
      landing: 'Delta Landing',
      orchestration: 'Databricks Workflow',
      source,
      warehouse: 'Databricks SQL',
    },
    gcp: {
      compute: 'Dataproc',
      landing: 'GCS Landing',
      orchestration: 'Cloud Composer DAG',
      source,
      warehouse: 'BigQuery',
    },
    local: {
      compute: 'Local Runner',
      landing: 'Workspace Input',
      orchestration: 'Run Script',
      source,
      warehouse: 'Output Directory',
    },
    snowflake: {
      compute: 'Snowpark',
      landing: 'Snowflake Stage',
      orchestration: 'Tasks and Streams',
      source,
      warehouse: 'Snowflake',
    },
  };

  return diagrams[targetPlatformKey(pipeline)] ?? diagrams.gcp;
}

function generatedArtifactPreviews(
  rows: Array<[string, string]>,
  pipeline: Pipeline,
  agent5Manifest?: Record<string, unknown> | null,
): GeneratedArtifactPreview[] {
  const manifestArtifacts = agent5GeneratedArtifactPreviews(agent5Manifest, pipeline);
  const refArtifacts = rows.map(([key, ref]) => generatedArtifactPreviewFromRef(key, ref, pipeline));

  if (manifestArtifacts.length) {
    const manifestRefs = new Set(manifestArtifacts.map((artifact) => artifact.artifactRef).filter(Boolean));
    const supplementalRefs = refArtifacts.filter((artifact) => !artifact.artifactRef || !manifestRefs.has(artifact.artifactRef));

    return [...manifestArtifacts, ...supplementalRefs];
  }

  return refArtifacts;
}

function agent5GeneratedArtifactPreviews(
  agent5Manifest: Record<string, unknown> | null | undefined,
  pipeline: Pipeline,
): GeneratedArtifactPreview[] {
  const artifacts = agent5Manifest?.artifacts;

  if (!Array.isArray(artifacts)) {
    return [];
  }

  return artifacts.filter(isRecord).map((artifact, index) => {
    const artifactRef = stringField(artifact, 'path') || stringField(artifact, 'artifact_ref') || stringField(artifact, 'file_path');
    const artifactType = stringField(artifact, 'artifact_type') || 'generated_artifact';
    const status = stringField(artifact, 'status').toLowerCase();

    return {
      artifactKey: artifactType,
      artifactRef,
      artifactType,
      content: [
        `Artifact type: ${readableLabel(artifactType)}`,
        `Backend ref: ${artifactRef || 'missing'}`,
        '',
        'Preview loads the generated file from the backend artifact reference.',
      ].join('\n'),
      group: artifactGroupForAgent5Artifact(artifactType, artifactRef),
      id: artifactRef ? `agent5:${artifactRef}` : `agent5:${artifactType}:${index}`,
      name: artifactNameFromRef(artifactType, artifactRef || artifactType),
      status: status.includes('warning') || status.includes('failed') || status.includes('error') ? 'warning' : 'complete',
      traceability: [
        `Pipeline: ${pipeline.name}`,
        `Artifact type: ${artifactType}`,
        `Backend ref: ${artifactRef || 'missing'}`,
        `Status: ${status || 'generated'}`,
      ],
    };
  });
}

function generatedArtifactPreviewFromRef(key: string, ref: string, pipeline: Pipeline): GeneratedArtifactPreview {
  return {
    artifactKey: key,
    artifactRef: ref,
    content: [
      `Artifact key: ${key}`,
      `Backend ref: ${ref}`,
      '',
      'Preview is linked to the backend artifact reference.',
      'Download or open the artifact from the generated output location to inspect the full file.',
    ].join('\n'),
    group: artifactGroupForKey(key),
    id: key,
    name: artifactNameFromRef(key, ref),
    status: key.toLowerCase().includes('warning') ? 'warning' : 'complete',
    traceability: [`Pipeline: ${pipeline.name}`, `Artifact key: ${key}`, `Backend ref: ${ref}`],
  };
}

function artifactGroupForAgent5Artifact(artifactType: string, artifactRef: string) {
  const normalized = `${artifactType} ${artifactRef}`.toLowerCase();

  if (normalized.includes('pyspark') || normalized.includes('/pyspark/') || normalized.includes('\\pyspark\\')) {
    return 'pyspark';
  }

  if (normalized.includes('airflow') || normalized.includes('dag') || normalized.includes('/dags/') || normalized.includes('\\dags\\')) {
    return 'dags';
  }

  if (normalized.includes('terraform') || normalized.endsWith('.tf')) {
    return 'terraform';
  }

  if (normalized.includes('test') || normalized.includes('/tests/') || normalized.includes('\\tests\\')) {
    return 'tests';
  }

  if (normalized.includes('manifest')) {
    return 'manifest';
  }

  if (normalized.includes('log')) {
    return 'logs';
  }

  return artifactGroupForKey(artifactType);
}

function previewTextForArtifactContent(artifact: PipelineArtifactContent) {
  const rawContent = typeof artifact.content === 'string' ? artifact.content : JSON.stringify(artifact.content, null, 2);

  if (rawContent.length <= modalTextPreviewLimit) {
    return rawContent;
  }

  return `${rawContent.slice(0, modalTextPreviewLimit)}\n\n... Preview truncated at ${formatDataSize(modalTextPreviewLimit)}. Download or open the artifact for the full file.`;
}

function groupGeneratedArtifacts(artifacts: GeneratedArtifactPreview[]) {
  const groups = new Map<string, GeneratedArtifactPreview[]>();

  for (const artifact of artifacts) {
    const current = groups.get(artifact.group) ?? [];

    current.push(artifact);
    groups.set(artifact.group, current);
  }

  const preferredOrder = ['pyspark', 'dags', 'terraform', 'tests', 'manifest', 'logs', 'package', 'architecture', 'docs', 'analysis', 'root'];

  return [...groups.entries()].sort(([left], [right]) => {
    const leftIndex = preferredOrder.indexOf(left);
    const rightIndex = preferredOrder.indexOf(right);

    return (leftIndex === -1 ? 999 : leftIndex) - (rightIndex === -1 ? 999 : rightIndex);
  });
}

function artifactGroupForKey(key: string) {
  const normalized = key.toLowerCase();

  if (normalized.includes('final')) {
    return 'package';
  }

  if (normalized.includes('build') || normalized.includes('migration') || normalized.includes('adr') || normalized.includes('diagram')) {
    return 'architecture';
  }

  if (normalized.includes('spec') || normalized.includes('sidecar')) {
    return 'docs';
  }

  if (normalized.includes('analysis')) {
    return 'analysis';
  }

  if (normalized.includes('manifest')) {
    return 'manifest';
  }

  return 'root';
}

function artifactNameFromRef(key: string, ref: string) {
  const pathName = ref.split(/[\\/]/).filter(Boolean).pop();

  return pathName || key.replaceAll('_', '-');
}

function downloadArtifact(artifact: PipelineArtifactContent, fallbackName: string) {
  const isJson = artifact.content_type === 'json';
  const rawContent = typeof artifact.content === 'string' ? artifact.content : JSON.stringify(artifact.content, null, 2);
  const content = isMarkdownArtifact(artifact) ? humanizeGeneratedTimestamps(rawContent) : rawContent;
  downloadTextFile(
    artifactNameFromRef(artifact.artifact_key, artifact.artifact_ref) || fallbackName,
    content,
    isJson ? 'application/json;charset=utf-8' : 'text/markdown;charset=utf-8',
  );
}

function artifactExtensionForRef(ref: string, contentType: string) {
  const extension = ref.split(/[\\/]/).filter(Boolean).pop()?.split('.').pop();

  if (extension && /^[a-z0-9]+$/i.test(extension)) {
    return extension;
  }

  return contentType === 'json' ? 'json' : 'md';
}

function downloadTextFile(filename: string, content: string, type: string) {
  const blob = new Blob([content], { type });
  downloadBlobFile(filename, blob);
}

function downloadBlobFile(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');

  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

function mermaidForLineage(preview: LineagePreview) {
  return [
    'flowchart LR',
    `  S1["${escapeMermaid(preview.sources[0])}"] --> T1["${escapeMermaid(preview.transforms[0])}"]`,
    `  S2["${escapeMermaid(preview.sources[1])}"] --> T1`,
    `  S3["${escapeMermaid(preview.sources[2])}"] --> T2["${escapeMermaid(preview.transforms[1])}"]`,
    `  T1 --> O["${escapeMermaid(preview.target)}"]`,
    '  T2 --> O',
  ].join('\n');
}

function mermaidForReport(report: Record<string, unknown> | null, preview: LineagePreview) {
  const steps = recordArrayField(report, 'transformation_steps');

  if (!steps.length) {
    return mermaidForLineage(preview);
  }

  const sourceLabel = `Input datasets: ${summarizeList(lineageSourcesForSteps(steps), 3)}`;
  const operationLabels = lineageOperationLabels(steps);
  const outputLabels = lineageOutputLabels(steps);
  const lines = ['flowchart LR', '  classDef source fill:#eff6ff,stroke:#2563eb,color:#0f172a;', '  classDef transform fill:#f5f3ff,stroke:#7c3aed,color:#0f172a;', '  classDef target fill:#ecfdf5,stroke:#16a34a,color:#0f172a;'];
  let previousId = 'Input';

  if (operationLabels.length) {
    lines.push(`  Input["${escapeMermaid(sourceLabel)}"] --> Step1["${escapeMermaid(operationLabels[0])}"]`);
    lines.push('  class Input source;');
    lines.push('  class Step1 transform;');

    for (let index = 1; index < operationLabels.length; index += 1) {
      const stepId = `Step${index + 1}`;
      lines.push(`  ${previousId === 'Input' ? 'Step1' : previousId} --> ${stepId}["${escapeMermaid(operationLabels[index])}"]`);
      lines.push(`  class ${stepId} transform;`);
      previousId = stepId;
    }

    previousId = operationLabels.length === 1 ? 'Step1' : `Step${operationLabels.length}`;
  } else {
    lines.push(`  Input["${escapeMermaid(sourceLabel)}"]`);
    lines.push('  class Input source;');
  }

  outputLabels.forEach((label, index) => {
    const outputId = `Output${index + 1}`;
    lines.push(`  ${previousId} --> ${outputId}["${escapeMermaid(label)}"]`);
    lines.push(`  class ${outputId} target;`);
  });

  if (!outputLabels.length) {
    lines.push(`  ${previousId} --> Output1["${escapeMermaid(preview.target)}"]`);
    lines.push('  class Output1 target;');
  }

  return lines.join('\n');
}

function lineageSourcesForSteps(steps: Record<string, unknown>[]) {
  const rawSources = steps.flatMap((step) => stringArrayField(step, 'source_tables'));
  const simplified = rawSources
    .map(readableLineageName)
    .filter((name) => !name.toLowerCase().startsWith('sq '))
    .filter(Boolean);

  return uniqueValues(simplified.length ? simplified : rawSources.map(readableLineageName));
}

function lineageOperationLabels(steps: Record<string, unknown>[]) {
  const labels = uniqueValues(steps.map(lineageStepLabel).filter(Boolean));

  return labels.length ? labels.slice(0, 6) : ['Transform data'];
}

function lineageStepDetailsForReport(report: Record<string, unknown> | null): LineageStepDetail[] {
  return recordArrayField(report, 'transformation_steps')
    .map((step, index) => {
      const sources = lineageTablesForStep(step, 'source_tables');
      const targets = lineageTablesForStep(step, 'target_tables');
      const operation = lineageOperationLabel(stringField(step, 'operation_type').toLowerCase());
      const logic = lineageStepLogicSummary(step) || lineageStepUnavailableSummary(sources, targets);

      return {
        id: stringField(step, 'step_id') || `step-${index + 1}`,
        logic,
        operation,
        source: summarizeList(sources, 3) || 'Source data',
        target: summarizeList(targets, 3) || 'Output data',
      };
    })
    .filter((step) => step.logic);
}

function lineageStepLabel(step: Record<string, unknown>) {
  const operation = stringField(step, 'operation_type').toLowerCase();
  const sources = lineageTablesForStep(step, 'source_tables');
  const targets = lineageTablesForStep(step, 'target_tables');
  const sourceText = summarizeList(sources, 2);
  const targetText = summarizeList(targets, 2);
  const logicSummary = lineageStepLogicSummary(step);

  if (logicSummary) {
    return compactMermaidLabel(logicSummary);
  }

  if (operation === 'custom' || operation === 'mapping') {
    if (sourceText && targetText) {
      return compactMermaidLabel(`Rule not extracted: ${sourceText} to ${targetText}`);
    }

    if (targetText) {
      return compactMermaidLabel(`Rule not extracted for ${targetText}`);
    }

    if (sourceText) {
      return compactMermaidLabel(`Rule not extracted from ${sourceText}`);
    }

    return 'Transformation rule not extracted';
  }

  if (operation === 'extract' && sourceText) {
    return compactMermaidLabel(`Read ${sourceText}`);
  }

  if (operation === 'load' && targetText) {
    return compactMermaidLabel(`Write ${targetText}`);
  }

  if (operation === 'join' && sources.length > 1) {
    return compactMermaidLabel(`Join ${summarizeList(sources, 3)}`);
  }

  if (operation === 'filter' && sourceText) {
    return compactMermaidLabel(`Filter ${sourceText}`);
  }

  if (operation === 'lookup' && sourceText) {
    return compactMermaidLabel(`Lookup ${sourceText}`);
  }

  if (operation === 'aggregation' && targetText) {
    return compactMermaidLabel(`Aggregate into ${targetText}`);
  }

  if (operation === 'sort' && targetText) {
    return compactMermaidLabel(`Sort for ${targetText}`);
  }

  if (sourceText && targetText) {
    return compactMermaidLabel(`${lineageOperationLabel(operation)}: ${sourceText} to ${targetText}`);
  }

  return lineageOperationLabel(operation);
}

function lineageStepLogicSummary(step: Record<string, unknown>) {
  const filters = compactLogicList(stringArrayField(step, 'filter_predicates'));
  const joins = compactLogicList(stringArrayField(step, 'join_conditions'));
  const aggregations = compactLogicList(stringArrayField(step, 'aggregations'));
  const detailSummary = lineageOperationDetailsSummary(recordField(step, 'operation_details'));
  const pseudocode = cleanLogicText(stringField(step, 'pseudocode'));
  const description = cleanLogicText(stringField(step, 'description'));

  if (filters.length) {
    return compactMermaidLabel(`Filter rows where ${summarizeList(filters, 2)}`);
  }

  if (joins.length) {
    return compactMermaidLabel(`Join records on ${summarizeList(joins, 2)}`);
  }

  if (aggregations.length) {
    return compactMermaidLabel(`Aggregate using ${summarizeList(aggregations, 2)}`);
  }

  if (detailSummary) {
    return compactMermaidLabel(detailSummary);
  }

  if (pseudocode && !isGenericLineageText(pseudocode)) {
    return compactMermaidLabel(pseudocode);
  }

  if (description && !isGenericLineageText(description)) {
    return compactMermaidLabel(description);
  }

  return '';
}

function lineageStepUnavailableSummary(sources: string[], targets: string[]) {
  const sourceText = summarizeList(sources, 3) || 'source data';
  const targetText = summarizeList(targets, 3) || 'output data';

  return `Exact transformation rule not extracted; only lineage hop ${sourceText} to ${targetText} is available.`;
}

function lineageOperationDetailsSummary(details: Record<string, unknown> | null) {
  const semantics = cleanLogicText(stringField(details, 'semantics'));

  if (semantics) {
    return `Rank ${semantics}`;
  }

  const sortKeys = compactLogicList(stringArrayField(details, 'sort_keys'));

  if (sortKeys.length) {
    return `Sort rows by ${summarizeList(sortKeys, 3)}`;
  }

  const startValue = stringField(details, 'start_value');
  const incrementBy = stringField(details, 'increment_by');

  if (startValue || incrementBy) {
    return ['Generate sequence', startValue ? `start ${startValue}` : '', incrementBy ? `increment ${incrementBy}` : '']
      .filter(Boolean)
      .join(' - ');
  }

  return '';
}

function compactLogicList(items: string[]) {
  return uniqueValues(items.map(cleanLogicText).filter(Boolean));
}

function cleanLogicText(value: string) {
  return value
    .replace(/\s+/g, ' ')
    .replace(/^[-:;,\s]+/, '')
    .replace(/[-:;,\s]+$/, '')
    .trim();
}

function isGenericLineageText(value: string) {
  const normalized = value.toLowerCase();

  return (
    normalized.includes('parser-extracted lineage connectors') ||
    normalized.includes('parser-detected source tables') ||
    normalized.includes('mapping pipeline')
  );
}

function lineageTablesForStep(step: Record<string, unknown>, key: string) {
  return uniqueValues(stringArrayField(step, key).map(readableLineageName).filter(Boolean));
}

function compactMermaidLabel(label: string) {
  return label.length > 118 ? `${label.slice(0, 115)}...` : label;
}

function lineageOperationLabel(operation: string) {
  const labels: Record<string, string> = {
    aggregation: 'Aggregate records',
    custom: 'Lineage hop',
    extract: 'Read source files',
    filter: 'Route / filter records',
    join: 'Join records',
    load: 'Write migrated output',
    lookup: 'Lookup reference data',
    mapping: 'Lineage hop',
    sort: 'Sort records',
  };

  return labels[operation] ?? readableLabel(operation || 'Transform records');
}

function lineageOutputLabels(steps: Record<string, unknown>[]) {
  const targets = uniqueValues(steps.flatMap((step) => stringArrayField(step, 'target_tables')).map(readableLineageName));
  const queryOutputs = targets.filter((target) => /^Q\d+$/i.test(target));
  const ageOutputs = targets.filter((target) => target.toLowerCase().includes('age grouping'));
  const preparedOutputs = targets.filter((target) => !queryOutputs.includes(target) && !ageOutputs.includes(target));
  const labels: string[] = [];

  if (queryOutputs.length) {
    labels.push(`Query outputs: ${summarizeList(queryOutputs, 3)}`);
  }

  if (ageOutputs.length) {
    labels.push(`Age grouping outputs (${ageOutputs.length})`);
  }

  if (preparedOutputs.length) {
    labels.push(`Prepared outputs: ${summarizeList(preparedOutputs, 3)}`);
  }

  return labels;
}

function summarizeList(items: string[], visibleCount: number) {
  const compact = uniqueValues(items).slice(0, Math.max(1, visibleCount));
  const remaining = Math.max(0, uniqueValues(items).length - compact.length);

  return remaining ? `${compact.join(', ')} + ${remaining} more` : compact.join(', ');
}

function readableLineageName(value: string) {
  const normalized = value
    .replace(/^sq_/i, '')
    .replace(/groupping/gi, 'grouping')
    .replace(/^aggtrans\d*$/i, 'aggregate output')
    .replace(/^srttrans\d*$/i, 'sorted output')
    .replace(/^q(\d+)$/i, 'Q$1')
    .replace(/_/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();

  if (!normalized) {
    return '';
  }

  return normalized
    .split(' ')
    .map((word) => (/^q\d+$/i.test(word) ? word.toUpperCase() : `${word.slice(0, 1).toUpperCase()}${word.slice(1)}`))
    .join(' ');
}

function exportMermaidPng(mermaidSource: string, pipelineName: string) {
  const graph = graphFromMermaid(mermaidSource);

  if (!graph.nodes.size || !graph.edges.length) {
    exportTextAsPng(mermaidSource, `${pipelineName}-lineage.png`);
    return;
  }

  const levels = layoutGraphLevels(graph);
  const maxRows = Math.max(...levels.map((level) => level.length), 1);
  const canvas = document.createElement('canvas');
  const context = canvas.getContext('2d');
  const columnGap = 280;
  const rowGap = 104;
  const nodeWidth = 210;
  const nodeHeight = 58;
  const marginX = 52;
  const marginY = 88;

  canvas.width = Math.max(1100, marginX * 2 + levels.length * columnGap);
  canvas.height = Math.max(560, marginY + maxRows * rowGap + 80);

  if (!context) {
    return;
  }

  context.fillStyle = '#ffffff';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = '#0f172a';
  context.font = '700 28px Arial';
  context.fillText('Data Lineage Graph', 48, 54);

  const positions = new Map<string, { x: number; y: number }>();

  levels.forEach((level, levelIndex) => {
    const startY = marginY + Math.max(0, (maxRows - level.length) * rowGap) / 2;

    level.forEach((nodeId, rowIndex) => {
      positions.set(nodeId, {
        x: marginX + levelIndex * columnGap,
        y: startY + rowIndex * rowGap,
      });
    });
  });

  context.strokeStyle = '#64748b';
  context.fillStyle = '#64748b';
  context.lineWidth = 2;

  for (const edge of graph.edges) {
    const from = positions.get(edge.from);
    const to = positions.get(edge.to);

    if (!from || !to) {
      continue;
    }

    drawCanvasArrow(context, from.x + nodeWidth, from.y + nodeHeight / 2, to.x, to.y + nodeHeight / 2);
  }

  for (const [nodeId, position] of positions.entries()) {
    const label = graph.nodes.get(nodeId) ?? nodeId;
    const incoming = graph.edges.some((edge) => edge.to === nodeId);
    const outgoing = graph.edges.some((edge) => edge.from === nodeId);
    const color = incoming && !outgoing ? '#16a34a' : incoming && outgoing ? '#7c3aed' : '#2563eb';

    context.fillStyle = '#ffffff';
    context.strokeStyle = color;
    context.lineWidth = 2;
    context.roundRect(position.x, position.y, nodeWidth, nodeHeight, 8);
    context.fill();
    context.stroke();
    context.fillStyle = '#0f172a';
    context.font = '700 16px Arial';
    wrapCanvasText(context, label, position.x + 14, position.y + 24, nodeWidth - 28, 18, 2);
  }

  downloadCanvas(canvas, `${pipelineName}-lineage.png`);
}

function exportTextAsPng(content: string, filename: string) {
  const lines = content.split('\n');
  const canvas = document.createElement('canvas');
  const context = canvas.getContext('2d');

  canvas.width = 1400;
  canvas.height = Math.max(520, lines.length * 24 + 120);

  if (!context) {
    return;
  }

  context.fillStyle = '#ffffff';
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = '#0f172a';
  context.font = '700 28px Arial';
  context.fillText('Data Lineage Mermaid', 48, 54);
  context.font = '16px Consolas, monospace';

  lines.forEach((line, index) => {
    context.fillText(line.slice(0, 150), 48, 100 + index * 24);
  });

  downloadCanvas(canvas, filename);
}

function downloadCanvas(canvas: HTMLCanvasElement, filename: string) {
  try {
    canvas.toBlob((blob) => {
      if (!blob) {
        return;
      }
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');

      link.href = url;
      link.download = filename;
      document.body.append(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    }, 'image/png');
  } catch {
    const link = document.createElement('a');

    link.href = canvas.toDataURL('image/png');
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
  }
}

function graphFromMermaid(mermaidSource: string) {
  const nodes = new Map<string, string>();
  const edges: Array<{ from: string; to: string }> = [];
  const edgePattern = /^\s*([A-Za-z0-9_]+)(?:\["([^"]+)"\])?\s*-->\s*([A-Za-z0-9_]+)(?:\["([^"]+)"\])?/;

  for (const line of mermaidSource.split('\n')) {
    const match = edgePattern.exec(line);

    if (!match) {
      continue;
    }

    const [, fromId, fromLabel, toId, toLabel] = match;

    nodes.set(fromId, fromLabel || nodes.get(fromId) || fromId);
    nodes.set(toId, toLabel || nodes.get(toId) || toId);
    edges.push({ from: fromId, to: toId });
  }

  return { edges, nodes };
}

function layoutGraphLevels(graph: { edges: Array<{ from: string; to: string }>; nodes: Map<string, string> }) {
  const incoming = new Map<string, number>();
  const outgoing = new Map<string, string[]>();

  for (const nodeId of graph.nodes.keys()) {
    incoming.set(nodeId, 0);
    outgoing.set(nodeId, []);
  }

  for (const edge of graph.edges) {
    incoming.set(edge.to, (incoming.get(edge.to) ?? 0) + 1);
    outgoing.set(edge.from, [...(outgoing.get(edge.from) ?? []), edge.to]);
  }

  const levels = new Map<string, number>();
  const queue = [...graph.nodes.keys()].filter((nodeId) => (incoming.get(nodeId) ?? 0) === 0);

  for (const nodeId of queue) {
    levels.set(nodeId, 0);
  }

  while (queue.length) {
    const nodeId = queue.shift() as string;
    const currentLevel = levels.get(nodeId) ?? 0;

    for (const childId of outgoing.get(nodeId) ?? []) {
      const nextLevel = Math.max(levels.get(childId) ?? 0, currentLevel + 1);
      levels.set(childId, nextLevel);
      incoming.set(childId, Math.max(0, (incoming.get(childId) ?? 0) - 1));

      if (incoming.get(childId) === 0) {
        queue.push(childId);
      }
    }
  }

  for (const nodeId of graph.nodes.keys()) {
    if (!levels.has(nodeId)) {
      levels.set(nodeId, 0);
    }
  }

  const grouped = new Map<number, string[]>();

  for (const [nodeId, level] of levels.entries()) {
    grouped.set(level, [...(grouped.get(level) ?? []), nodeId]);
  }

  return [...grouped.entries()]
    .sort(([left], [right]) => left - right)
    .map(([, nodeIds]) => nodeIds.sort((left, right) => (graph.nodes.get(left) ?? left).localeCompare(graph.nodes.get(right) ?? right)));
}

function drawCanvasArrow(context: CanvasRenderingContext2D, fromX: number, fromY: number, toX: number, toY: number) {
  const angle = Math.atan2(toY - fromY, toX - fromX);

  context.beginPath();
  context.moveTo(fromX, fromY);
  context.bezierCurveTo(fromX + 48, fromY, toX - 48, toY, toX, toY);
  context.stroke();
  context.beginPath();
  context.moveTo(toX, toY);
  context.lineTo(toX - 12 * Math.cos(angle - Math.PI / 6), toY - 12 * Math.sin(angle - Math.PI / 6));
  context.lineTo(toX - 12 * Math.cos(angle + Math.PI / 6), toY - 12 * Math.sin(angle + Math.PI / 6));
  context.closePath();
  context.fill();
}

function wrapCanvasText(
  context: CanvasRenderingContext2D,
  text: string,
  x: number,
  y: number,
  maxWidth: number,
  lineHeight: number,
  maxLines: number,
) {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let line = '';

  for (const word of words) {
    const testLine = line ? `${line} ${word}` : word;

    if (context.measureText(testLine).width > maxWidth && line) {
      lines.push(line);
      line = word;
    } else {
      line = testLine;
    }
  }

  if (line) {
    lines.push(line);
  }

  lines.slice(0, maxLines).forEach((lineText, index) => {
    const suffix = index === maxLines - 1 && lines.length > maxLines ? '...' : '';
    context.fillText(`${lineText.slice(0, suffix ? Math.max(0, lineText.length - 3) : lineText.length)}${suffix}`, x, y + index * lineHeight);
  });
}

function escapeMermaid(value: string) {
  return value.replaceAll('"', "'").replaceAll('\n', ' ');
}

function hashString(value: string) {
  return [...value].reduce((hash, character) => (hash * 31 + character.charCodeAt(0)) | 0, 0);
}

function recordField(record: Record<string, unknown> | null | undefined, key: string) {
  const value = record?.[key];

  return isRecord(value) ? value : null;
}

function recordArrayField(record: Record<string, unknown> | null | undefined, key: string) {
  const value = record?.[key];

  return Array.isArray(value) ? value.filter(isRecord) : [];
}

function stringArrayField(record: Record<string, unknown> | null | undefined, key: string) {
  const value = record?.[key];

  return Array.isArray(value)
    ? value
        .map((item) => (typeof item === 'string' || typeof item === 'number' ? String(item) : ''))
        .filter(Boolean)
    : [];
}

function stringField(record: Record<string, unknown> | null | undefined, key: string) {
  const value = record?.[key];

  if (typeof value === 'string') {
    return value;
  }

  if (typeof value === 'number' || typeof value === 'boolean') {
    return String(value);
  }

  return '';
}

function numberField(record: Record<string, unknown> | null | undefined, key: string) {
  const value = record?.[key];

  if (typeof value === 'number' && Number.isFinite(value)) {
    return value;
  }

  if (typeof value === 'string' && value.trim()) {
    const parsed = Number(value);

    return Number.isFinite(parsed) ? parsed : null;
  }

  return null;
}

function sourceFileMapForReport(report: Record<string, unknown>) {
  const sourceMap = new Map<string, string>();

  for (const source of recordArrayField(report, 'legacy_sources')) {
    const fileId = stringField(source, 'file_id');
    const filePath = stringField(source, 'file_path');

    if (fileId && filePath) {
      sourceMap.set(fileId, filePath);
    }
  }

  for (const source of recordArrayField(recordField(report, 'repository_metadata'), 'file_inventory')) {
    const fileId = stringField(source, 'file_id');
    const filePath = stringField(source, 'file_path') || stringField(source, 'relative_path');

    if (fileId && filePath && !sourceMap.has(fileId)) {
      sourceMap.set(fileId, filePath);
    }
  }

  return sourceMap;
}

function columnsForStep(report: Record<string, unknown>, stepId: string) {
  const columns = recordArrayField(report, 'column_lineage')
    .filter((row) => stringField(row, 'via_step') === stepId)
    .flatMap((row) => [stringField(row, 'target_column'), ...stringArrayField(row, 'source_columns')]);
  const compactColumns = uniqueValues(columns).slice(0, 8);

  return compactColumns.length ? compactColumns.join(', ') : undefined;
}

function confidenceFromValue(value: string): AnalysisConfidence {
  const normalized = value.trim().toUpperCase();

  if (normalized === 'LOW' || normalized === 'MEDIUM' || normalized === 'HIGH') {
    return normalized;
  }

  return 'MEDIUM';
}

function joinStringList(value: unknown) {
  if (!Array.isArray(value)) {
    return '';
  }

  return value
    .map((item) => (typeof item === 'string' || typeof item === 'number' ? String(item) : ''))
    .filter(Boolean)
    .join(', ');
}

function sourceRefFromCitation(citation: Record<string, unknown> | null) {
  const fileId = stringField(citation, 'file_id');
  const line = numberField(citation, 'line');

  if (!fileId) {
    return '';
  }

  return line ? `${fileId}#L${line}` : fileId;
}

function sourceRangeFromRef(sourceRef: string, fallbackFileId = '') {
  const [filePart, linePart] = sourceRef.split('#L');
  const lineRange = linePart?.split(/-L?/i) ?? [];
  const startLine = Number(lineRange[0]);
  const endLine = Number(lineRange[1] ?? lineRange[0]);

  return {
    endLine: Number.isFinite(endLine) && endLine > 0 ? endLine : undefined,
    fileId: filePart || fallbackFileId || undefined,
    startLine: Number.isFinite(startLine) && startLine > 0 ? startLine : undefined,
  };
}

function sourceLocationLabel(sourceRef: string, sourcesById: Map<string, string>) {
  if (!sourceRef) {
    return '';
  }

  const sourceRange = sourceRangeFromRef(sourceRef);
  const sourceName = sourceRange.fileId ? sourcesById.get(sourceRange.fileId) || sourceRange.fileId : sourceRef;
  const lineLabel = sourceLineLabel(sourceRange.startLine, sourceRange.endLine);

  return lineLabel ? `${sourceName}, ${lineLabel}` : sourceName;
}

function sourceLineLabel(startLine?: number, endLine?: number) {
  if (!startLine) {
    return '';
  }

  if (endLine && endLine !== startLine) {
    return `lines ${startLine}-${endLine}`;
  }

  return `line ${startLine}`;
}

function findingDetailModal(finding: AnalysisFinding): DetailModalContent {
  return {
    body: [
      `Description: ${finding.description}`,
      `Sources: ${finding.sources}`,
      `Targets: ${finding.targets}`,
      finding.columns ? `Columns: ${finding.columns}` : '',
      finding.pseudocode ? ['', 'Extracted logic:', finding.pseudocode].join('\n') : '',
      finding.reviewNote ? ['', 'Review note:', finding.reviewNote].join('\n') : '',
    ]
      .filter(Boolean)
      .join('\n'),
    meta: finding.evidence,
    title: `${finding.kind} - ${finding.file}`,
  };
}

function uniqueValues(values: string[]) {
  return [...new Set(values.map((value) => value.trim()).filter(Boolean))];
}

function baseFileName(value: string) {
  const withoutLine = value.split('#')[0].replace(/:L\d+.*/, '');
  const name = withoutLine.split(/[\\/]/).filter(Boolean).pop();

  return name || withoutLine || value;
}

function formatMetricNumber(value: number) {
  return Number.isFinite(value) ? value.toLocaleString() : '0';
}

function formatDataSize(charCount: number) {
  if (charCount < 1024) {
    return `${charCount} B`;
  }

  if (charCount < 1024 * 1024) {
    return `${Math.round(charCount / 1024)} KB`;
  }

  return `${(charCount / (1024 * 1024)).toFixed(1)} MB`;
}

function readableLabel(value: string) {
  return value.replaceAll('_', ' ').replace(/\s+/g, ' ').trim();
}

function displayNodeLabel(value?: string | null) {
  if (!value) {
    return '';
  }

  const labels: Record<string, string> = {
    agent_1: 'Analyse Code Agent',
    agent_2: 'Document Code Agent',
    agent_3: 'Business Analysis & Future-State Agent',
    agent_4: 'Architecture Agent',
    agent_4_review: 'Architecture Agent Draft Review',
    agent_5: 'ETL Developer Agent',
    analyse_code_agent: 'Analyse Code Agent',
    document_code_agent: 'Document Code Agent',
    business_analysis_agent: 'Business Analysis & Future-State Agent',
    architecture_agent: 'Architecture Agent',
    etl_developer_agent: 'ETL Developer Agent',
    human_gateway: 'Human Gateway',
    macro_review_gateway: 'Macro Review Gateway',
    orchestrator: 'Orchestrator',
    bootstrap: 'Bootstrap',
  };

  return labels[value] ?? readableLabel(value);
}

function displayStreamTitle(event: PipelineStreamEvent) {
  const source = displayNodeLabel(event.source);
  const rawTitle = event.title;
  const terminalStatus = terminalStatusFromStreamEvent(event);

  if (event.category === 'trace') {
    return displayTraceTitle(event);
  }

  if (/^Live stream paused$/i.test(rawTitle) && terminalStatus) {
    return `Run ${displayRunStatusLabel(terminalStatus)}`;
  }

  const pipelineStatusMatch = rawTitle.match(/^Pipeline (.+)$/);

  if (pipelineStatusMatch) {
    return `Pipeline ${displayRunStatusLabel(pipelineStatusMatch[1])}`;
  }

  const sourceStatusMatch = rawTitle.match(/^(.+?) (INITIALISED|STARTED|COMPLETED|PENDING_REVIEW|FAILED|BLOCKED)$/);

  if (sourceStatusMatch) {
    return `${displayNodeLabel(sourceStatusMatch[1])} ${displayRunEventStatusLabel(sourceStatusMatch[2])}`;
  }

  const agentTitleMatch = rawTitle.match(/^Agent ([1-5]) (.+)$/);

  if (agentTitleMatch) {
    return `${displayNodeLabel(`agent_${agentTitleMatch[1]}`)} ${displayRunEventStatusLabel(agentTitleMatch[2])}`;
  }

  if (
    rawTitle === 'LLM call completed' ||
    /^(Started|Finished|Wrote) .+/.test(rawTitle) ||
    /^(node|llm|validation)\d*[._]/.test(rawTitle)
  ) {
    return source || 'Agent Activity';
  }

  return replaceBackendEnumLabels(rawTitle);
}

function displayStreamSource(event: PipelineStreamEvent) {
  return displayNodeLabel(event.source) || 'Agent';
}

function groupLiveOutputEvents(events: PipelineStreamEvent[]): LiveOutputEventGroup[] {
  const groupByKey = new Map<string, LiveOutputEventGroup>();
  const groups: LiveOutputEventGroup[] = [];

  for (const event of events) {
    const key = liveOutputEventKey(event);
    const existingGroup = groupByKey.get(key);

    if (existingGroup) {
      existingGroup.count += 1;
      existingGroup.event = event;
      continue;
    }

    const group = { count: 1, event };
    groupByKey.set(key, group);
    groups.push(group);
  }

  return groups.slice(-80);
}

function liveOutputEventKey(event: PipelineStreamEvent) {
  return [
    event.category,
    eventLevel(event.level),
    displayStreamSource(event),
    displayStreamTitle(event),
    safeStreamEventMessage(event),
  ].join('|');
}

function displayTraceTitle(event: PipelineStreamEvent) {
  const payload = eventPayload(event);
  const kind = stringField(payload, 'kind');
  const eventName = stringField(payload, 'event');
  const step = displayTraceStep(event);

  if (kind === 'span_start') {
    return `Started ${step}`;
  }

  if (kind === 'span_end') {
    return `Finished ${step}`;
  }

  if (eventName === 'validation.result') {
    return stringField(payload, 'passed') === 'false' ? 'Validation check failed' : 'Validation check passed';
  }

  if (eventName === 'llm.success') {
    return 'LLM call completed';
  }

  if (eventName === 'node5.write') {
    const artifact = stringField(payload, 'artifact');

    return `Wrote ${artifact ? displayTraceEventName(artifact) : 'artifact'}`;
  }

  return stripSourcePrefix(replaceBackendEnumLabels(event.title), displayStreamSource(event)) || displayTraceEventName(eventName || event.title);
}

function agentTimingRows(events: PipelineRunEvent[], pipeline: Pipeline): AgentTimingRow[] {
  const groupedEvents = new Map<string, PipelineRunEvent[]>();

  for (const event of events) {
    if (!isAgentNode(event.node_name)) {
      continue;
    }

    groupedEvents.set(event.node_name, [...(groupedEvents.get(event.node_name) ?? []), event]);
  }

  return [...groupedEvents.entries()]
    .map(([nodeName, nodeEvents]) => {
      const sortedEvents = [...nodeEvents].sort((left, right) => timestampMs(left.timestamp) - timestampMs(right.timestamp));
      const latestEvent = sortedEvents.at(-1);
      const endEvent = agentTimingEndEvent(sortedEvents, pipeline);
      const endMsForStartPairing = endEvent ? timestampMs(endEvent.timestamp) : Number.POSITIVE_INFINITY;
      const startEvent =
        latestRunEvent(
          sortedEvents.filter((event) => event.status === 'STARTED' && timestampMs(event.timestamp) <= endMsForStartPairing),
        ) ?? sortedEvents[0];
      const startMs = startEvent ? timestampMs(startEvent.timestamp) : Number.NaN;
      const endMs = endEvent ? timestampMs(endEvent.timestamp) : Number.NaN;

      return {
        duration: Number.isFinite(startMs) && Number.isFinite(endMs) ? formatDuration(endMs - startMs) : 'In progress',
        endedAt: endEvent ? formatDate(endEvent.timestamp) : 'In progress',
        nodeName,
        startedAt: startEvent ? formatDate(startEvent.timestamp) : 'Not recorded',
        status: endEvent?.status ?? latestEvent?.status ?? 'UNKNOWN',
      };
    })
    .sort((left, right) => agentNodeRank(left.nodeName) - agentNodeRank(right.nodeName));
}

function agentTimingEndEvent(sortedEvents: PipelineRunEvent[], pipeline: Pipeline) {
  const latestEvent = sortedEvents.at(-1);

  if (!latestEvent) {
    return undefined;
  }

  if ((pipeline.status === 'completed' || pipeline.backendStatus === 'COMPLETED') && latestEvent.status === 'FAILED') {
    const latestCompleted = latestRunEvent(sortedEvents.filter((event) => event.status === 'COMPLETED'));

    if (latestCompleted) {
      return latestCompleted;
    }
  }

  return isTerminalNodeStatus(latestEvent.status) ? latestEvent : undefined;
}

function timingStatusClass(status: string) {
  const normalizedStatus = status.toLowerCase();

  if (normalizedStatus === 'completed') {
    return 'timingStatusCompleted';
  }

  if (normalizedStatus === 'failed' || normalizedStatus === 'blocked') {
    return 'timingStatusFailed';
  }

  if (normalizedStatus === 'pending_review') {
    return 'timingStatusReview';
  }

  if (normalizedStatus === 'started' || normalizedStatus === 'running') {
    return 'timingStatusRunning';
  }

  return 'timingStatusIdle';
}

function isAgentNode(nodeName: string) {
  return /^agent_[1-5]$/.test(nodeName);
}

function agentNodeRank(nodeName: string) {
  const match = /^agent_(\d+)$/.exec(nodeName);

  return match ? Number(match[1]) : Number.MAX_SAFE_INTEGER;
}

function isTerminalNodeStatus(status: string) {
  return ['BLOCKED', 'COMPLETED', 'FAILED', 'PENDING_REVIEW'].includes(status);
}

function timestampMs(value: string) {
  const timestamp = new Date(value).getTime();

  return Number.isNaN(timestamp) ? Number.MAX_SAFE_INTEGER : timestamp;
}

function formatDuration(milliseconds: number) {
  if (!Number.isFinite(milliseconds) || milliseconds < 0) {
    return '-';
  }

  const totalSeconds = Math.max(0, Math.round(milliseconds / 1000));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;

  if (hours) {
    return `${hours}h ${minutes}m ${seconds}s`;
  }

  if (minutes) {
    return `${minutes}m ${seconds}s`;
  }

  return `${seconds}s`;
}

function normaliseMacroReviewPhase(value?: string | null): MacroReviewPhase | undefined {
  return value === 'ARCHITECTURE' || value === 'FUTURE_STATE' || value === 'IMPLEMENTATION' ? value : undefined;
}

function selectedReviewPhaseForGate(
  gateId?: string | null,
  selectedReviewPhase?: MacroReviewPhase,
  activeReviewPhase?: string | null,
): MacroReviewPhase | undefined {
  if (gateId === 'agent_4_review') {
    return 'ARCHITECTURE';
  }

  if (gateId === 'macro_review_gateway') {
    return selectedReviewPhase ?? normaliseMacroReviewPhase(activeReviewPhase);
  }

  return selectedReviewPhase;
}

function selectedGateMatchesHitl(
  gateId: string | null,
  reviewPhase: MacroReviewPhase | undefined,
  hitl?: HitlCurrentResponse,
) {
  if (!hitl?.pending || !gateId || hitl.gate_id !== gateId) {
    return false;
  }

  if (gateId === 'macro_review_gateway') {
    return !reviewPhase || hitl.review_phase === reviewPhase;
  }

  return true;
}

function selectedReviewGateStatus(
  pipeline: Pipeline,
  gateId?: string | null,
  reviewPhase?: MacroReviewPhase,
): { label: string; tone: 'idle' | 'success' } {
  if (!gateId) {
    return { label: 'Not selected', tone: 'idle' };
  }

  if (gateHasStatus(pipeline, gateId, reviewPhase, ['PASSED']) || hasHitlApprovalLogEntry(pipeline, gateId, reviewPhase)) {
    return { label: 'Completed', tone: 'success' };
  }

  if (gateHasReworkDecision(pipeline, gateId, reviewPhase)) {
    return { label: 'Rework requested', tone: 'idle' };
  }

  const gate = gateRecord(pipeline, gateId);

  if (gate && (!reviewPhase || gate.review_phase === reviewPhase) && typeof gate.status === 'string') {
    return { label: displayGateStatusLabel(gate.status), tone: gate.status === 'PASSED' ? 'success' : 'idle' };
  }

  return { label: 'Not reached', tone: 'idle' };
}

function selectedReviewGateMessage(
  pipeline: Pipeline,
  gateId?: string | null,
  reviewPhase?: MacroReviewPhase,
) {
  if (!gateId) {
    return 'No review gate was selected.';
  }

  if (gateHasStatus(pipeline, gateId, reviewPhase, ['PASSED']) || hasHitlApprovalLogEntry(pipeline, gateId, reviewPhase)) {
    return 'This review gate has already been approved for this run.';
  }

  if (gateHasReworkDecision(pipeline, gateId, reviewPhase)) {
    return 'This review gate requested rework. Review the workflow timeline for the routed agent.';
  }

  if (pipeline.hitl?.pending) {
    return `This review gate is not open yet. The current active gate is ${reviewGateShortLabel(
      pipeline.hitl.gate_id,
      pipeline.hitl.review_phase,
    )}.`;
  }

  return 'This review gate has not opened yet. It will become available after the upstream agent finishes and the orchestrator reaches this checkpoint.';
}

function reviewGateShortLabel(gateId?: string | null, reviewPhase?: string | null) {
  if (gateId === 'human_gateway') {
    return 'Human Gateway';
  }

  if (gateId === 'agent_4_review') {
    return 'Architecture Draft Review';
  }

  if (gateId === 'macro_review_gateway') {
    const phase = normaliseMacroReviewPhase(reviewPhase);

    return phase ? `${displayReviewPhaseLabel(phase)} Macro Review` : 'Macro Review';
  }

  return gateId ? readableLabel(gateId) : 'No gate';
}

function reviewGateTitle(gateId?: string | null, reviewPhase?: string | null) {
  if (gateId === 'human_gateway') {
    return 'Approve technical and functional specifications';
  }

  if (gateId === 'agent_4_review') {
    return 'Review Architecture Agent draft architecture';
  }

  if (gateId === 'macro_review_gateway') {
    if (reviewPhase === 'FUTURE_STATE') {
      return 'Approve future-state business analysis';
    }

    if (reviewPhase === 'ARCHITECTURE') {
      return 'Approve migration architecture';
    }

    if (reviewPhase === 'IMPLEMENTATION') {
      return 'Approve generated implementation package';
    }
  }

  return gateId ? readableLabel(gateId) : 'Review Gate';
}

function reviewPhaseLabel(reviewPhase?: string | null) {
  return reviewPhase ? displayReviewPhaseLabel(reviewPhase) : 'Human Gateway';
}

function defaultFeedbackImpact(gateId?: string | null, reviewPhase?: string | null): FeedbackImpact {
  if (gateId === 'agent_4_review' || reviewPhase === 'ARCHITECTURE') {
    return 'ARCHITECTURE';
  }

  if (reviewPhase === 'FUTURE_STATE') {
    return 'FUTURE_STATE';
  }

  if (reviewPhase === 'IMPLEMENTATION') {
    return 'IMPLEMENTATION';
  }

  return 'DOCUMENTATION';
}

function fallbackFeedbackImpacts(gateId?: string | null, reviewPhase?: string | null): FeedbackImpact[] {
  if (gateId === 'agent_4_review') {
    return ['ARCHITECTURE', 'FUTURE_STATE', 'DOCUMENTATION', 'SOURCE_ANALYSIS'];
  }

  if (reviewPhase === 'FUTURE_STATE') {
    return ['FUTURE_STATE', 'DOCUMENTATION', 'SOURCE_ANALYSIS'];
  }

  if (reviewPhase === 'ARCHITECTURE') {
    return ['ARCHITECTURE', 'FUTURE_STATE', 'DOCUMENTATION', 'SOURCE_ANALYSIS'];
  }

  if (reviewPhase === 'IMPLEMENTATION') {
    return ['IMPLEMENTATION', 'ARCHITECTURE', 'FUTURE_STATE', 'DOCUMENTATION', 'SOURCE_ANALYSIS'];
  }

  return ['DOCUMENTATION', 'SOURCE_ANALYSIS'];
}

function compactLineageLabel(value: string) {
  const label = baseFileName(value).replace(/^dbo\./i, '');

  return label.length > 30 ? `${label.slice(0, 27)}...` : label;
}

function compactLineageTransformLabel(value: string) {
  const label = compactLineageLabel(value);

  return label.toLowerCase() === 'custom' ? 'Transformation rule not extracted' : label;
}

function fillToThree(values: string[], fallback: [string, string, string]): [string, string, string] {
  return [values[0] || fallback[0], values[1] || fallback[1], values[2] || fallback[2]];
}

function fillToTwo(values: string[], fallback: [string, string]): [string, string] {
  return [values[0] || fallback[0], values[1] || fallback[1]];
}

function lineageAnomaliesForReport(report: Record<string, unknown>, edges: Array<Record<string, unknown>>) {
  const cycles = edges
    .filter((edge) => stringField(edge, 'from') && stringField(edge, 'from') === stringField(edge, 'to'))
    .map((edge) => {
      const table = stringField(edge, 'from');
      const step = stringField(edge, 'via_step') || stringField(edge, 'transformation_type') || 'transformation';

      return `Cycle: ${table} -> ${step} -> ${table}`;
    });
  const questions = recordArrayField(report, 'open_questions')
    .map((question) => stringField(question, 'description'))
    .filter(Boolean);
  const antiPatterns = recordArrayField(recordField(report, 'anti_patterns_summary'), 'details')
    .map((pattern) => {
      const name = readableLabel(stringField(pattern, 'pattern'));
      const location = stringField(pattern, 'location');

      return name ? `${name}${location ? ` at ${location}` : ''}` : '';
    })
    .filter(Boolean);
  const anomalies = uniqueValues([...cycles, ...questions, ...antiPatterns]).slice(0, 4);

  return anomalies.length ? anomalies : ['No lineage anomalies reported by Analyse Code Agent.'];
}

function buildWorkflowStages(pipeline: Pipeline, events: PipelineRunEvent[]): WorkflowStage[] {
  const pendingGate = pipeline.hitl?.pending ? pipeline.hitl.gate_id : null;
  const pendingReviewPhase = currentReviewPhase(pipeline);
  const runningNode = pipeline.backendStatus ? runningNodeByStatus[pipeline.backendStatus] : null;

  return stageOrder.map((stage) => {
    const nodeName = stage.nodeName ?? stage.id;
    const stageEvents = events.filter((event) => event.node_name === nodeName);
    const latestStageEvent = latestRunEvent(stageEvents);
    const completed = isStageCompleted(stage, pipeline, events);
    const running = runningNode === stage.id || runningNode === nodeName || (!completed && isNodeCurrentlyRunning(stageEvents));
    const failed =
      !completed &&
      (latestStageEvent?.status === 'FAILED' ||
        Boolean(stage.gateId && gateHasStatus(pipeline, stage.gateId, stage.reviewPhase, ['BLOCKED', 'FAILED'])) ||
        (pipeline.backendStatus === 'FAILED' && running));
    const review = isStagePendingReview(stage, pendingGate, pendingReviewPhase);
    const rework = Boolean(stage.gateId && gateHasReworkDecision(pipeline, stage.gateId, stage.reviewPhase));

    return {
      ...stage,
      meta: stageMeta(stage, pipeline, events),
      state: failed ? 'failed' : review || rework ? 'review' : running ? 'running' : completed ? 'complete' : 'pending',
    };
  });
}

function isStageCompleted(stage: WorkflowStageDefinition, pipeline: Pipeline, events: PipelineRunEvent[]) {
  const nodeName = stage.nodeName ?? stage.id;

  if (stage.id === 'completed') {
    return pipeline.backendStatus === 'COMPLETED' || hasNodeStatus(events, 'completed', ['COMPLETED']);
  }

  if (stage.id === 'ingestion') {
    return (
      hasAnyArtifact(pipeline, stage.artifactKeys) ||
      hasNodeStatus(events, 'ingestion', ['COMPLETED']) ||
      hasNodeStatus(events, 'agent_1', ['STARTED', 'COMPLETED'])
    );
  }

  if (stage.gateId && gateHasReworkDecision(pipeline, stage.gateId, stage.reviewPhase)) {
    return false;
  }

  if (stage.gateId === 'human_gateway') {
    return (
      gateHasStatus(pipeline, 'human_gateway', undefined, ['PASSED']) ||
      hasHitlApprovalLogEntry(pipeline, 'human_gateway') ||
      hasNodeStatus(events, 'agent_3', ['STARTED', 'COMPLETED'])
    );
  }

  if (stage.gateId === 'macro_review_gateway') {
    if (stage.reviewPhase === 'IMPLEMENTATION') {
      return hasDownstreamAfterMacroReview(stage.reviewPhase, pipeline, events);
    }

    return (
      gateHasStatus(pipeline, 'macro_review_gateway', stage.reviewPhase, ['PASSED']) ||
      hasHitlApprovalLogEntry(pipeline, 'macro_review_gateway', stage.reviewPhase) ||
      hasDownstreamAfterMacroReview(stage.reviewPhase, pipeline, events)
    );
  }

  if (stage.gateId === 'agent_4_review') {
    return (
      gateHasStatus(pipeline, 'agent_4_review', stage.reviewPhase, ['PASSED']) ||
      hasHitlApprovalLogEntry(pipeline, 'agent_4_review', stage.reviewPhase) ||
      hasAnyArtifact(pipeline, ['migration_plan_ref', 'build_spec_ref'])
    );
  }

  if (stage.id === 'agent_4' && gateRecord(pipeline, 'agent_4_review')) {
    return true;
  }

  if (stage.id === 'agent_5') {
    return hasNodeStatus(events, 'agent_5', ['COMPLETED']);
  }

  return hasNodeStatus(events, nodeName, ['COMPLETED']) || hasAnyArtifact(pipeline, stage.artifactKeys);
}

function isStagePendingReview(stage: WorkflowStageDefinition, pendingGate?: string | null, reviewPhase?: string | null) {
  if (!stage.gateId || pendingGate !== stage.gateId) {
    return false;
  }

  if (stage.gateId === 'macro_review_gateway') {
    return !stage.reviewPhase || stage.reviewPhase === reviewPhase;
  }

  return true;
}

function hasDownstreamAfterMacroReview(reviewPhase: MacroReviewPhase | undefined, pipeline: Pipeline, events: PipelineRunEvent[]) {
  if (reviewPhase === 'FUTURE_STATE') {
    return hasNodeStatus(events, 'agent_4', ['STARTED', 'COMPLETED']);
  }

  if (reviewPhase === 'ARCHITECTURE') {
    return hasNodeStatus(events, 'agent_5', ['STARTED', 'COMPLETED']);
  }

  if (reviewPhase === 'IMPLEMENTATION') {
    return pipeline.backendStatus === 'COMPLETED' || hasNodeStatus(events, 'completed', ['COMPLETED']);
  }

  return false;
}

function stageMeta(stage: WorkflowStageDefinition, pipeline: Pipeline, events: PipelineRunEvent[]) {
  if (stage.gateId && gateHasReworkDecision(pipeline, stage.gateId, stage.reviewPhase)) {
    return 'rework requested';
  }

  if (stage.gateId && isStagePendingReview(stage, pipeline.hitl?.gate_id, currentReviewPhase(pipeline))) {
    const itemCount = visibleReviewArtifacts(pipeline.hitl?.review_artifacts).length;

    return itemCount ? `${itemCount} items waiting` : 'waiting for review';
  }

  if (
    stage.gateId &&
    (gateHasStatus(pipeline, stage.gateId, stage.reviewPhase, ['PASSED']) ||
      hasHitlApprovalLogEntry(pipeline, stage.gateId, stage.reviewPhase))
  ) {
    return stage.id === 'agent_4_review' ? 'draft approved' : 'approved';
  }

  if (stage.id === 'ingestion') {
    const sourceType = pipeline.targetConfig.source.type;

    return sourceType ? `${sourceType} source` : undefined;
  }

  if (stage.id === 'agent_1' && pipeline.artifactRefs?.analysis_report_ref) {
    return 'analysis ready';
  }

  if (stage.id === 'agent_2' && (pipeline.artifactRefs?.technical_spec_ref || pipeline.artifactRefs?.functional_spec_ref)) {
    return 'docs ready';
  }

  if (stage.id === 'agent_3' && pipeline.artifactRefs?.future_state_brief_ref) {
    return 'future state';
  }

  if (stage.id === 'agent_4' && (pipeline.artifactRefs?.migration_plan_ref || pipeline.artifactRefs?.build_spec_ref)) {
    return 'plan ready';
  }

  if (stage.id === 'agent_4' && gateRecord(pipeline, 'agent_4_review')) {
    return 'draft ready';
  }

  if (stage.id === 'agent_5' && hasNodeStatus(events, 'agent_5', ['COMPLETED'])) {
    return 'code gen complete';
  }

  if (stage.id === 'completed' && pipeline.backendStatus === 'COMPLETED') {
    return 'complete';
  }

  return undefined;
}

function iconForStage(state: WorkflowStageState) {
  const icons = {
    complete: CheckCircleRoundedIcon,
    failed: CancelRoundedIcon,
    pending: AccessTimeRoundedIcon,
    review: PauseCircleOutlineRoundedIcon,
    running: AutorenewRoundedIcon,
  };

  return icons[state];
}

function actionForStage(
  stage: WorkflowStageDefinition,
  actions: Pick<
    PipelineDetailPageProps,
    | 'onOpenAnalysis'
    | 'onOpenArtifacts'
    | 'onOpenDocumentation'
    | 'onOpenFutureState'
    | 'onOpenIngestion'
    | 'onOpenMigrationPlan'
      | 'onOpenReviewGate'
  >,
) {
  if (stage.id === 'ingestion') {
    return actions.onOpenIngestion;
  }

  if (stage.id === 'agent_1') {
    return actions.onOpenAnalysis;
  }

  if (stage.id === 'agent_2') {
    return actions.onOpenDocumentation;
  }

  if (stage.gateId) {
    return () => actions.onOpenReviewGate(stage.gateId ?? 'human_gateway', stage.reviewPhase);
  }

  if (stage.id === 'agent_3') {
    return actions.onOpenFutureState;
  }

  if (stage.id === 'agent_4') {
    return actions.onOpenMigrationPlan;
  }

  if (stage.id === 'agent_5' || stage.id === 'completed') {
    return actions.onOpenArtifacts;
  }

  return undefined;
}

function currentReviewPhase(pipeline: Pipeline) {
  return pipeline.hitl?.review_phase ?? pipeline.state?.current_review_phase ?? null;
}

function reviewGateMetricTone(pipeline: Pipeline): 'success' | 'warning' | undefined {
  if (pipeline.hitl?.pending || pipeline.backendStatus === 'PENDING_REVIEW' || pipeline.status === 'review') {
    return 'warning';
  }

  if (pipeline.backendStatus === 'COMPLETED' || pipeline.status === 'completed') {
    return 'success';
  }

  return undefined;
}

function reviewGateMetricValue(pipeline: Pipeline) {
  if (pipeline.hitl?.pending) {
    return displayNodeLabel(pipeline.hitl.gate_id ?? 'pending');
  }

  if (pipeline.backendStatus === 'PENDING_REVIEW' || pipeline.status === 'review') {
    return 'Awaiting review';
  }

  return 'None pending';
}

function hasAnyArtifact(pipeline: Pipeline, keys: string[] = []) {
  return keys.some((key) => Boolean(pipeline.artifactRefs?.[key]));
}

function hasNodeStatus(events: PipelineRunEvent[], nodeName: string, statuses: string[]) {
  return events.some((event) => event.node_name === nodeName && statuses.includes(event.status));
}

function isNodeCurrentlyRunning(events: PipelineRunEvent[]) {
  const latestStart = latestRunEvent(events.filter((event) => event.status === 'STARTED'));
  const latestTerminal = latestRunEvent(events.filter((event) => isTerminalNodeStatus(event.status)));

  return Boolean(latestStart && (!latestTerminal || timestampMs(latestStart.timestamp) > timestampMs(latestTerminal.timestamp)));
}

function shouldOfferStaleResume(pipeline: Pipeline, events: PipelineRunEvent[]) {
  if (
    isRetryableAgent5EntrypointFailure(pipeline) ||
    isRetryableAgent5SnapshotFailure(pipeline) ||
    isRetryableAgent2ValidationFailure(pipeline) ||
    isRetryableAgent4ManifestFailure(pipeline) ||
    isAgent5CompletedAwaitingImplementationReview(pipeline, events)
  ) {
    return true;
  }

  if (
    pipeline.hitl?.pending ||
    pipeline.errors?.length ||
    pipeline.status === 'blocked' ||
    pipeline.status === 'completed' ||
    pipeline.status === 'failed'
  ) {
    return false;
  }

  const resumableRunningStatuses: RunStatus[] = ['ANALYSING', 'DESIGNING', 'DOCUMENTING', 'GENERATING', 'INGESTING', 'PLANNING'];

  if (!pipeline.backendStatus || !resumableRunningStatuses.includes(pipeline.backendStatus)) {
    return false;
  }

  const latestEvent = latestRunEvent(events);

  if (!latestEvent || ['BLOCKED', 'COMPLETED', 'FAILED', 'PENDING_REVIEW'].includes(latestEvent.status)) {
    return false;
  }

  const latestTimestamp = new Date(latestEvent.timestamp).getTime();

  return Number.isFinite(latestTimestamp) && Date.now() - latestTimestamp >= staleRunResumeAgeMs;
}

function isAgent5CompletedAwaitingImplementationReview(pipeline: Pipeline, events: PipelineRunEvent[]) {
  if (
    pipeline.backendStatus !== 'GENERATING' ||
    pipeline.hitl?.pending ||
    pipeline.errors?.length ||
    !pipeline.artifactRefs?.final_artifacts_ref
  ) {
    return false;
  }

  const macroGate = gateRecord(pipeline, 'macro_review_gateway');
  if (macroGate?.review_phase === 'IMPLEMENTATION') {
    return false;
  }

  const latestAgent5Event = latestRunEvent(events.filter((event) => event.node_name === 'agent_5'));

  return latestAgent5Event?.status === 'COMPLETED';
}

function isRetryableAgent5EntrypointFailure(pipeline: Pipeline) {
  if (pipeline.status !== 'failed' && pipeline.backendStatus !== 'FAILED') {
    return false;
  }

  return Boolean(
    pipeline.errors?.some(
      (error) =>
        error.node_name === 'agent_5' &&
        ((error.error_type === 'AGENT_EXECUTION_FAILED' &&
          error.message.includes('etl_developer_agent entrypoint is not wired yet')) ||
          (error.error_type === 'FileNotFoundError' && error.message.includes('.state.json.tmp'))),
    ),
  );
}

function isRetryableAgent5SnapshotFailure(pipeline: Pipeline) {
  if (pipeline.status !== 'failed' && pipeline.backendStatus !== 'FAILED') {
    return false;
  }

  return Boolean(pipeline.errors?.some((error) => isAgent5SnapshotInterruption(error)));
}

function isRetryableAgent4ManifestFailure(pipeline: Pipeline) {
  if (pipeline.status !== 'failed' && pipeline.backendStatus !== 'FAILED') {
    return false;
  }

  return Boolean(
    pipeline.errors?.some(
      (error) =>
        error.node_name === 'agent_4' &&
        error.error_type === 'AGENT_EXECUTION_FAILED' &&
        error.message.includes('Manifest must contain at least one job'),
    ),
  );
}

function isRetryableAgent2ValidationFailure(pipeline: Pipeline) {
  if (pipeline.status !== 'failed' && pipeline.backendStatus !== 'FAILED') {
    return false;
  }

  return Boolean(
    pipeline.errors?.some(
      (error) =>
        error.node_name === 'agent_2' &&
        error.error_type === 'AGENT_EXECUTION_FAILED' &&
        error.message.includes('Legacy Analysis Package failed schema validation'),
    ),
  );
}

function retryResumeLabel(pipeline: Pipeline) {
  if (isRetryableAgent4ManifestFailure(pipeline)) {
    return 'Retry Architecture Agent';
  }
  if (isRetryableAgent2ValidationFailure(pipeline)) {
    return 'Retry Document Agent';
  }
  if (isRetryableAgent5EntrypointFailure(pipeline) || isRetryableAgent5SnapshotFailure(pipeline)) {
    return 'Retry Code Gen';
  }
  return null;
}

function latestRunEvent(events: PipelineRunEvent[]) {
  return [...events].sort((left, right) => timestampMs(left.timestamp) - timestampMs(right.timestamp)).at(-1) ?? null;
}

function errorsForNode(errors: PipelineErrorRecord[], nodeName: string | null) {
  if (!nodeName) {
    return errors;
  }

  const matched = errors.filter((error) => error.node_name === nodeName);

  return matched.length ? matched : [];
}

function hasHitlApprovalLogEntry(pipeline: Pipeline, gateId: string, reviewPhase?: MacroReviewPhase) {
  return latestHitlDecision(pipeline, gateId, reviewPhase) === 'APPROVE';
}

function gateHasReworkDecision(pipeline: Pipeline, gateId: string, reviewPhase?: MacroReviewPhase) {
  const gate = gateRecord(pipeline, gateId);

  if (
    gate &&
    (!reviewPhase || gate.review_phase === reviewPhase) &&
    (gate.status === 'REWORK_REQUESTED' || gate.decision === 'REWORK')
  ) {
    return true;
  }

  return latestHitlDecision(pipeline, gateId, reviewPhase) === 'REWORK';
}

function latestHitlDecision(pipeline: Pipeline, gateId: string, reviewPhase?: MacroReviewPhase) {
  const latestEntry = latestHitlLogEntry(pipeline, gateId, reviewPhase);
  const decision = stringField(latestEntry, 'decision');

  return decision || null;
}

function latestHitlLogEntry(pipeline: Pipeline, gateId: string, reviewPhase?: MacroReviewPhase) {
  const entries = pipeline.state?.hitl_log;

  if (!Array.isArray(entries)) {
    return null;
  }

  for (const entry of [...entries].reverse()) {
    if (!isRecord(entry) || entry.gate_id !== gateId) {
      continue;
    }

    if (!reviewPhase || entry.review_phase === reviewPhase) {
      return entry;
    }
  }

  return null;
}

function gateHasStatus(pipeline: Pipeline, gateId: string, reviewPhase: MacroReviewPhase | undefined, statuses: string[]) {
  const gate = gateRecord(pipeline, gateId);

  if (!gate || typeof gate.status !== 'string' || !statuses.includes(gate.status)) {
    return false;
  }

  return !reviewPhase || gate.review_phase === reviewPhase;
}

function gateRecord(pipeline: Pipeline, gateId: string) {
  const gate = pipeline.gates?.[gateId] ?? pipeline.state?.gates?.[gateId];

  return isRecord(gate) ? gate : null;
}

function isWorkflowRowEnd(index: number) {
  return (index + 1) % 4 === 0;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return Boolean(value && typeof value === 'object' && !Array.isArray(value));
}

function artifactRows(refs: Pipeline['artifactRefs']) {
  return Object.entries(refs ?? {}).filter((entry): entry is [string, string] => Boolean(entry[1]));
}

function isMarkdownArtifactRef(key: string, ref: string) {
  const normalizedKey = key.toLowerCase();
  const normalizedRef = ref.toLowerCase();

  return (
    normalizedKey.includes('markdown') ||
    normalizedKey.includes('_md') ||
    normalizedRef.endsWith('.md') ||
    normalizedRef.endsWith('.markdown')
  );
}

function markdownArtifactRows(rows: Array<[string, string]>) {
  const seenRefs = new Set<string>();

  return rows.filter(([key, ref]) => {
    const normalizedRef = ref.toLowerCase();
    const isMarkdown = isMarkdownArtifactRef(key, ref);

    if (!isMarkdown || seenRefs.has(normalizedRef)) {
      return false;
    }

    seenRefs.add(normalizedRef);

    return true;
  });
}

function runIdFromArtifactRefs(rows: Array<[string, string]>) {
  for (const [, ref] of rows) {
    const match = /(?:^|[\\/])workspace[\\/]([^\\/]+)[\\/]/.exec(ref);

    if (match?.[1]) {
      return match[1];
    }
  }

  return null;
}

function artifactsForPhase(rows: Array<[string, string]>, phase: PipelinePhase, agent5Completed = false) {
  if (phase === 'artifacts' && !agent5Completed) {
    return [];
  }

  const keysByPhase: Partial<Record<PipelinePhase, string[]>> = {
    analysis: ['analysis_markdown_ref'],
    artifacts: ['final_artifacts_ref'],
    documentation: ['technical_spec_ref', 'functional_spec_ref', 'metadata_sidecar_ref', 'tech_function_spec_ref'],
    'future-state': ['future_state_brief_ref'],
    'migration-plan': ['adrs_ref', 'architecture_diagram_ref', 'diagram_ref', 'migration_plan_ref', 'build_spec_ref'],
  };
  const keys = keysByPhase[phase];

  return keys ? rows.filter(([key]) => keys.includes(key)) : rows;
}

function phaseHeading(phase: PipelinePhase) {
  const headings: Partial<Record<PipelinePhase, string>> = {
    analysis: 'Legacy Code Analysis Report',
    'future-state': 'Future-State Design Brief',
  };

  return headings[phase] ?? phaseTitles[phase];
}

function phaseDescription(phase: PipelinePhase, execution?: PhaseExecutionSummary) {
  const descriptions: Partial<Record<PipelinePhase, string>> = {
    artifacts: 'ETL Developer Agent generated package, including PySpark jobs, orchestration DAGs, Terraform, tests, and package metadata.',
    'future-state': 'Business Analysis & Future-State Agent produces the future-state brief and can raise SME open questions for HITL review.',
    ingestion: 'Source configuration sent to the backend pipeline start endpoint.',
    'migration-plan': 'Architecture Agent produces a draft architecture for internal review, then final migration architecture artifacts.',
  };

  if (phase === 'artifacts' && execution?.state !== 'ready' && execution?.state !== 'review') {
    return 'ETL Developer Agent artifacts will appear after architecture approval and code generation complete.';
  }

  return descriptions[phase] ?? '';
}

function emptyArtifactMessage(phase: PipelinePhase) {
  if (phase === 'future-state') {
    return 'No Business Analysis & Future-State Agent artifact ref yet. Resume through the Human Gateway to run future-state analysis.';
  }

  if (phase === 'migration-plan') {
    return 'No Architecture Agent artifact ref yet. Approve the Future-State macro review to run architecture planning.';
  }

  if (phase === 'artifacts') {
    return 'No ETL Developer Agent artifact ref yet. ETL Developer Agent is still queued behind architecture approval.';
  }

  return 'No backend artifact refs yet.';
}

function shouldRefreshPipelineFromStreamEvent(event: PipelineStreamEvent) {
  if (event.category === 'artifact') {
    return true;
  }

  if (event.category === 'status' || event.id.includes(':closed:')) {
    return true;
  }

  const payloadStatus = isRecord(event.payload) && typeof event.payload.status === 'string' ? event.payload.status : null;

  return payloadStatus === 'PENDING_REVIEW' || payloadStatus === 'COMPLETED' || payloadStatus === 'FAILED' || payloadStatus === 'BLOCKED';
}

function streamStatusLabel(status: StreamConnectionStatus, pipeline?: Pipeline) {
  const terminalStatus = status === 'closed' ? terminalStatusForPipeline(pipeline) : null;

  if (terminalStatus) {
    return displayRunStatusLabel(terminalStatus);
  }

  const labels: Record<StreamConnectionStatus, string> = {
    closed: 'Paused',
    connecting: 'Connecting',
    error: 'Reconnecting',
    idle: 'Idle',
    live: 'Live',
  };

  return labels[status];
}

function streamStatusClass(status: StreamConnectionStatus, pipeline: Pipeline) {
  if (status !== 'closed') {
    return `${status}Stream`;
  }

  const terminalStatus = terminalStatusForPipeline(pipeline);

  if (terminalStatus === 'COMPLETED') {
    return 'completedStream';
  }

  if (terminalStatus === 'FAILED') {
    return 'failedStream';
  }

  if (terminalStatus === 'BLOCKED') {
    return 'blockedStream';
  }

  if (terminalStatus === 'PENDING_REVIEW') {
    return 'reviewStream';
  }

  return 'closedStream';
}

function terminalStatusForPipeline(pipeline?: Pipeline): RunStatus | null {
  if (!pipeline) {
    return null;
  }

  if (pipeline.backendStatus && ['BLOCKED', 'COMPLETED', 'FAILED', 'PENDING_REVIEW'].includes(pipeline.backendStatus)) {
    return pipeline.backendStatus;
  }

  const statusMap: Partial<Record<Pipeline['status'], RunStatus>> = {
    blocked: 'BLOCKED',
    completed: 'COMPLETED',
    failed: 'FAILED',
    review: 'PENDING_REVIEW',
  };

  return statusMap[pipeline.status] ?? null;
}

function eventPayload(event: PipelineStreamEvent) {
  return isRecord(event.payload) ? event.payload : null;
}

function terminalStatusFromStreamEvent(event: PipelineStreamEvent): RunStatus | null {
  const payload = eventPayload(event);
  const payloadStatus = stringField(payload, 'status')?.toUpperCase();

  if (payloadStatus && ['BLOCKED', 'COMPLETED', 'FAILED', 'PENDING_REVIEW'].includes(payloadStatus)) {
    return payloadStatus as RunStatus;
  }

  const messageStatus = /Run status is ([A-Za-z_ ]+)\./i.exec(event.message || '')?.[1]?.replace(/\s+/g, '_').toUpperCase();

  if (messageStatus && ['BLOCKED', 'COMPLETED', 'FAILED', 'PENDING_REVIEW'].includes(messageStatus)) {
    return messageStatus as RunStatus;
  }

  return null;
}

function displayTraceStep(event: PipelineStreamEvent) {
  const payload = eventPayload(event);
  const rawStep =
    stringField(payload, 'node') ||
    stringField(payload, 'event') ||
    stripSourcePrefix(replaceBackendEnumLabels(event.title), displayStreamSource(event));

  return displayTraceEventName(rawStep || 'agent activity');
}

function displayTraceEventName(value: string) {
  const normalizedValue = value.replace(/\s+/g, ' ').trim();
  const labels: Record<string, string> = {
    artifact_publisher: 'artifact publishing',
    brief_synthesizer: 'future-state brief synthesis',
    business_rule_synthesizer: 'business rule synthesis',
    conditional_hitl_gate: 'conditional review gate',
    critic_evaluator: 'critic evaluation',
    functional_spec: 'functional specification',
    governance_reviewer: 'governance review',
    input_contract_normalizer: 'input contract normalization',
    metadata_sidecar: 'metadata sidecar',
    node1_input_validation: 'input validation',
    node2a_execution_order: 'execution order section',
    node2a_lineage: 'lineage section',
    node2a_low_confidence_flags: 'low-confidence flags section',
    node2a_schema_definitions: 'schema definitions section',
    node2a_tech_deterministic: 'technical deterministic pass',
    node2b_tech_llm: 'technical LLM enrichment',
    node3a_executive_summary: 'executive summary',
    node3b_func_parallel: 'functional specification generation',
    node4_cross_validation: 'cross validation',
    node4_validation_passed: 'validation pass',
    node5_versioned_output: 'versioned output',
    pattern_classifier: 'pattern classification',
    planner: 'execution planning',
    risk_redesign_register: 'risk and redesign register',
    sizing_cost_estimator: 'sizing and cost estimation',
    target_option_mapper: 'target option mapping',
    technical_spec: 'technical specification',
    workload_profiler: 'workload profiling',
  };
  const key = normalizedValue.replaceAll('.', '_').replaceAll('-', '_');

  return labels[key] ?? readableLabel(normalizedValue.replaceAll('.', ' '));
}

function stripSourcePrefix(value: string, source: string) {
  const normalizedValue = value.trim();

  if (!source || !normalizedValue.toLowerCase().startsWith(source.toLowerCase())) {
    return normalizedValue;
  }

  return normalizedValue.slice(source.length).trim();
}

function safeStreamEventMessage(event: PipelineStreamEvent) {
  if (event.category === 'trace') {
    const payload = eventPayload(event);
    const kind = stringField(payload, 'kind');
    const eventName = stringField(payload, 'event');
    const step = displayTraceStep(event);

    if (isRecoverableAgent5SnapshotStreamEvent(event, payload)) {
      return 'Generated artifacts are available; resume Agent 5 to regenerate the final validated package.';
    }

    if (eventLevel(event.level) === 'danger') {
      const message = replaceBackendEnumLabels(event.message || '');

      return message ? `${step} reported an issue: ${message}` : `${step} reported an issue. Open backend logs for diagnostics.`;
    }

    if (kind === 'span_start') {
      return `Started ${step}.`;
    }

    if (kind === 'span_end') {
      const durationMs = traceDurationMs(event.message);

      return durationMs !== null ? `Finished ${step} in ${formatTraceDuration(durationMs)}.` : `Finished ${step}.`;
    }

    if (eventName === 'validation.result') {
      const check = displayTraceEventName(stringField(payload, 'check') || 'validation check');
      const passed = stringField(payload, 'passed');

      return `${check} ${passed === 'false' ? 'failed' : 'passed'}.`;
    }

    if (eventName === 'llm.success') {
      const inputTokens = numberField(payload, 'input_tokens');
      const outputTokens = numberField(payload, 'output_tokens');
      const tokenText =
        inputTokens !== null || outputTokens !== null
          ? ` (${formatMetricNumber(inputTokens ?? 0)} input, ${formatMetricNumber(outputTokens ?? 0)} output tokens)`
          : '';

      return `Model response received${tokenText}.`;
    }

    if (eventName === 'node5.write') {
      const artifact = displayTraceEventName(stringField(payload, 'artifact') || 'artifact');
      const bytes = numberField(payload, 'bytes');

      return `Wrote ${artifact}${bytes !== null ? ` (${formatDataSize(bytes)})` : ''}.`;
    }

    return replaceBackendEnumLabels(event.message || '') || `${step} updated.`;
  }

  const message = event.message || '';
  if (isRecoverableAgent5SnapshotStreamEvent(event, eventPayload(event))) {
    return 'Generated artifacts are available; resume Agent 5 to regenerate the final validated package.';
  }

  const lowerMessage = message.toLowerCase();
  const looksTechnical =
    eventLevel(event.level) === 'danger' ||
    lowerMessage.includes('agent_execution_failed') ||
    lowerMessage.includes('completionusage') ||
    lowerMessage.includes('traceback') ||
    lowerMessage.includes('exception');

  return looksTechnical ? 'Backend execution reported an issue. Open backend logs for diagnostics.' : replaceBackendEnumLabels(message);
}

function isRecoverableAgent5SnapshotStreamEvent(event: PipelineStreamEvent, payload: Record<string, unknown> | null) {
  const safePayload = payload ?? {};
  const text = [
    event.title,
    event.message,
    stringField(safePayload, 'event'),
    stringField(safePayload, 'message'),
    stringField(safePayload, 'node_name'),
    stringField(safePayload, 'final_artifacts_ref'),
  ]
    .filter(Boolean)
    .join(' ');

  return /pipeline_error_marked_recoverable|validation worker interrupted|snapshot interruption is recoverable/i.test(text);
}

function traceDurationMs(message: string) {
  const match = /Completed in ([\d.]+) ms/i.exec(message);

  if (!match) {
    return null;
  }

  const durationMs = Number(match[1]);

  return Number.isFinite(durationMs) ? durationMs : null;
}

function formatTraceDuration(milliseconds: number) {
  if (milliseconds < 1000) {
    return `${Math.max(1, Math.round(milliseconds))} ms`;
  }

  return formatDuration(milliseconds);
}

function eventLevel(level: string) {
  if (level === 'danger' || level === 'success' || level === 'warning') {
    return level;
  }

  return 'info';
}

function formatValue(value: unknown) {
  if (Array.isArray(value)) {
    return value.join(', ');
  }

  if (value && typeof value === 'object') {
    return JSON.stringify(value);
  }

  return String(value ?? '');
}

function formatDate(value: string) {
  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(date);
}
