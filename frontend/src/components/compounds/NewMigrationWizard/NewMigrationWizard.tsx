import type { LucideIcon } from 'lucide-react';
import { ArrowLeft, ArrowRight, Check, Cloud, Code2, Folder, Info } from 'lucide-react';
import type { ChangeEvent, ComponentType, Dispatch, SetStateAction, SVGProps } from 'react';
import { useMemo, useRef, useState } from 'react';

import type { SourceConfig, TargetConfig } from '@shared/api/pipeline';
import { PipelineApiError, uploadLocalDirectory } from '@shared/api/pipeline';
import { cn } from '@shared/lib/cn';
import type { Pipeline } from '@shared/types/pipeline';

import styles from './NewMigrationWizard.module.scss';

type NewMigrationWizardProps = {
  onClose: () => void;
  onCreate: (pipeline: Pipeline) => void;
};

type SourceKind = 'cloud' | 'github' | 'local';
type TargetPlatform = 'GCP' | 'Store in Local Directory';
type TargetIconProps = SVGProps<SVGSVGElement> & { size?: number };

type SourceOption = {
  description: string;
  icon: LucideIcon;
  label: string;
  value: SourceKind;
};

type TargetOption = {
  icon: ComponentType<TargetIconProps>;
  iconClassName?: string;
  label: TargetPlatform;
};

type FormState = {
  branch: string;
  excludeGlobs: string;
  includeGlobs: string;
  localPath: string;
  owner: string;
  pipelineName: string;
  repoIsPrivate: boolean;
  repoToken: string;
  repoUrl: string;
  scaleValidation: string;
  scheduler: string;
  storageBucket: string;
  storagePrefix: string;
  storageProvider: string;
  sourceKind: SourceKind;
  targetPlatform: TargetPlatform;
};

type SourceStepProps = {
  form: FormState;
  setForm: Dispatch<SetStateAction<FormState>>;
};

type TargetStepProps = {
  form: FormState;
  setForm: Dispatch<SetStateAction<FormState>>;
};

type ReviewStepProps = {
  form: FormState;
};

type ReviewConfigSection = {
  rows: Array<[string, string]>;
  title: string;
};

const sourceOptions: SourceOption[] = [
  {
    description: 'Clone a read-only repository from the backend service.',
    icon: Code2,
    label: 'Git Repository',
    value: 'github',
  },
  {
    description: 'Use a mounted folder that contains the legacy ETL code.',
    icon: Folder,
    label: 'Local Legacy Code Folder',
    value: 'local',
  },
  {
    description: 'Read files from GCS, S3, or Azure Blob through the backend.',
    icon: Cloud,
    label: 'Load from Storage Bucket',
    value: 'cloud',
  },
];
const localDirectoryInputProps = { webkitdirectory: '' } as Record<string, string>;

function GoogleCloudIcon({ size = 42, ...props }: TargetIconProps) {
  return (
    <svg {...props} height={size} viewBox="0 0 64 64" width={size} xmlns="http://www.w3.org/2000/svg">
      <path
        d="M40.2 21.7A15.6 15.6 0 0 0 11.6 27"
        fill="none"
        stroke="#ea4335"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="6.8"
      />
      <path
        d="M11.6 27A12.4 12.4 0 0 0 16.8 50h8.7"
        fill="none"
        stroke="#34a853"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="6.8"
      />
      <path
        d="M25.5 50h21.3a10.8 10.8 0 0 0 3.5-21"
        fill="none"
        stroke="#4285f4"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="6.8"
      />
      <path
        d="M40.2 21.7A15.4 15.4 0 0 1 50.3 29"
        fill="none"
        stroke="#fbbc04"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="6.8"
      />
    </svg>
  );
}

function LocalDirectoryIcon({ size = 42, ...props }: TargetIconProps) {
  return (
    <svg {...props} height={size} viewBox="0 0 64 64" width={size} xmlns="http://www.w3.org/2000/svg">
      <path d="M7 19.5A5.5 5.5 0 0 1 12.5 14h12.4l5.7 6.1h20.9A5.5 5.5 0 0 1 57 25.6v4.1H7z" fill="#f4b400" />
      <path d="M5.7 27.5h52.6l-4.2 22.1A6 6 0 0 1 48.2 54H15.8a6 6 0 0 1-5.9-4.4z" fill="#fbbc04" />
      <path d="M32 33.2v12.6" fill="none" stroke="#0f5132" strokeLinecap="round" strokeWidth="4" />
      <path d="m25.8 39.8 6.2 6.2 6.2-6.2" fill="none" stroke="#0f5132" strokeLinecap="round" strokeLinejoin="round" strokeWidth="4" />
    </svg>
  );
}

const targetOptions: TargetOption[] = [
  { icon: GoogleCloudIcon, iconClassName: styles.gcpIcon, label: 'GCP' },
  { icon: LocalDirectoryIcon, iconClassName: styles.localDirectoryIcon, label: 'Store in Local Directory' },
];

const targetRecommendations: Record<TargetPlatform, { items: string[]; title: string }> = {
  GCP: {
    items: ['Compute: Dataproc', 'Warehouse: BigQuery', 'Storage: GCS', 'Orchestration: Cloud Composer'],
    title: 'Target context sent with the run:',
  },
  'Store in Local Directory': {
    items: ['Compute: Local runtime', 'Warehouse: Local files', 'Storage: Local directory', 'Orchestration: Manual or scheduled run'],
    title: 'Target context sent with the run:',
  },
};

const initialForm: FormState = {
  branch: 'main',
  excludeGlobs: '',
  includeGlobs: '',
  localPath: '',
  owner: 'Migration User',
  pipelineName: '',
  repoIsPrivate: false,
  repoToken: '',
  repoUrl: '',
  scaleValidation: '',
  scheduler: '',
  storageBucket: '',
  storagePrefix: '',
  storageProvider: 'gcs',
  sourceKind: 'github',
  targetPlatform: 'GCP',
};

export function NewMigrationWizard({ onClose, onCreate }: NewMigrationWizardProps) {
  const [step, setStep] = useState(1);
  const [form, setForm] = useState<FormState>(initialForm);
  const runIdSuffixRef = useRef(createRunIdSuffix());
  const resolvedRunId = useMemo(() => resolveRunId(form.pipelineName, runIdSuffixRef.current), [form.pipelineName]);
  const targetConfig = useMemo(() => buildTargetConfig(form), [form]);
  const sourceIsValid = form.pipelineName.trim().length > 0 && selectedSourceHasRequiredValue(form);
  const targetIsValid = true;

  const goBack = () => setStep((currentStep) => Math.max(1, currentStep - 1));
  const goNext = () => setStep((currentStep) => Math.min(3, currentStep + 1));
  const createPipeline = () => {
    const createdAt = formatTimestamp();

    onCreate({
      actions: [
        { label: 'Run Pipeline', variant: 'primary' },
        { label: 'View', variant: 'outline' },
      ],
      createdAt,
      environment: 'Draft',
      id: resolvedRunId,
      name: form.pipelineName.trim(),
      owner: form.owner.trim() || 'Migration User',
      platform: form.targetPlatform,
      status: 'draft',
      statusLabel: 'Ready to Run',
      targetConfig,
      updatedAt: createdAt,
    });
  };

  return (
    <section className={cn(styles.wizard, step > 1 && styles.card)}>
      <StepIndicator step={step} />
      {step === 1 ? <SourceStep form={form} setForm={setForm} /> : null}
      {step === 2 ? <TargetStep form={form} setForm={setForm} /> : null}
      {step === 3 ? <ReviewStep form={form} /> : null}
      <div className={styles.actions}>
        {step > 1 ? (
          <button className={styles.secondaryAction} onClick={goBack} type="button">
            <ArrowLeft aria-hidden="true" size={22} />
            Back
          </button>
        ) : null}
        <button className={styles.secondaryAction} onClick={onClose} type="button">
          Cancel
        </button>
        {step < 3 ? (
          <button
            className={styles.primaryAction}
            disabled={(step === 1 && !sourceIsValid) || (step === 2 && !targetIsValid)}
            onClick={goNext}
            type="button"
          >
            Next
            <ArrowRight aria-hidden="true" size={22} />
          </button>
        ) : (
          <button className={styles.primaryAction} disabled={!sourceIsValid || !targetIsValid} onClick={createPipeline} type="button">
            Create
            <ArrowRight aria-hidden="true" size={22} />
          </button>
        )}
      </div>
    </section>
  );
}

function StepIndicator({ step }: { step: number }) {
  const labels = ['Source', 'Target', 'Review'];

  return (
    <div className={cn(styles.steps, step === 1 && styles.stepsWide)}>
      {labels.map((label, index) => {
        const stepNumber = index + 1;
        const isDone = stepNumber < step;
        const isActive = stepNumber === step;

        return (
          <div className={styles.step} key={label}>
            {index > 0 ? <span className={cn(styles.line, stepNumber <= step && styles.lineActive)} /> : null}
            <span className={cn(styles.stepCircle, isActive && styles.activeCircle, isDone && styles.doneCircle)}>
              {isDone ? <Check aria-hidden="true" size={20} /> : stepNumber}
            </span>
            <strong className={isActive ? styles.activeLabel : undefined}>{label}</strong>
          </div>
        );
      })}
    </div>
  );
}

function SourceStep({ form, setForm }: SourceStepProps) {
  const localDirectoryInputRef = useRef<HTMLInputElement>(null);
  const [localUploadError, setLocalUploadError] = useState<string | null>(null);
  const [localUploadLoading, setLocalUploadLoading] = useState(false);
  const [localUploadMessage, setLocalUploadMessage] = useState<string | null>(null);
  const updateField = (field: keyof FormState, value: string) => {
    setForm((currentForm) => ({ ...currentForm, [field]: value }));
  };
  const updateBooleanField = (field: keyof Pick<FormState, 'repoIsPrivate'>, value: boolean) => {
    setForm((currentForm) => ({ ...currentForm, [field]: value }));
  };
  const openLocalFolderPicker = () => {
    localDirectoryInputRef.current?.click();
  };
  const selectSourceKind = (value: SourceKind) => {
    updateField('sourceKind', value);

    if (value === 'local') {
      openLocalFolderPicker();
    }
  };
  const handleLocalDirectoryUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const files = event.currentTarget.files;

    if (!files?.length) {
      return;
    }

    setLocalUploadError(null);
    setLocalUploadLoading(true);
    setLocalUploadMessage(null);

    try {
      const upload = await uploadLocalDirectory(files);
      setForm((currentForm) => ({
        ...currentForm,
        localPath: upload.source_path,
        pipelineName: currentForm.pipelineName.trim() ? currentForm.pipelineName : upload.display_path,
      }));
      setLocalUploadMessage(`Uploaded ${upload.file_count} files from ${upload.display_path}.`);
    } catch (error) {
      setLocalUploadError(localDirectoryUploadErrorMessage(error));
    } finally {
      setLocalUploadLoading(false);
      event.currentTarget.value = '';
    }
  };

  return (
    <div className={styles.form}>
      <input
        aria-hidden="true"
        className={styles.hiddenDirectoryInput}
        multiple
        onChange={handleLocalDirectoryUpload}
        ref={localDirectoryInputRef}
        tabIndex={-1}
        type="file"
        {...localDirectoryInputProps}
      />
      <p className={styles.stepNote}>Step 1 of 3</p>
      <label className={styles.field}>
        <span>
          Pipeline Name <em>*</em>
        </span>
        <input onChange={(event) => updateField('pipelineName', event.target.value)} value={form.pipelineName} />
      </label>
      <div className={styles.group}>
        <h2>Select Source</h2>
        <div className={styles.sourceGrid}>
          {sourceOptions.map((option) => {
            const Icon = option.icon;
            const selected = option.value === form.sourceKind;

            return (
              <button
                aria-pressed={selected}
                className={cn(styles.optionCard, selected && styles.selectedCard)}
                key={option.value}
                onClick={() => selectSourceKind(option.value)}
                type="button"
              >
                <span className={cn(styles.radio, selected && styles.radioSelected)} />
                <Icon aria-hidden="true" size={50} />
                <strong>{option.label}</strong>
                <p>{option.description}</p>
              </button>
            );
          })}
        </div>
      </div>
      {form.sourceKind === 'github' ? (
        <>
          <div className={styles.splitFields}>
            <label className={styles.field}>
              <span>
                Repository URL <em>*</em>
              </span>
              <input onChange={(event) => updateField('repoUrl', event.target.value)} type="url" value={form.repoUrl} />
              {form.repoUrl.trim() && !isLikelyRepositoryUrl(form.repoUrl) ? (
                <small>Enter a valid Git URL, for example https://github.com/org/repo.git.</small>
              ) : null}
            </label>
            <label className={styles.field}>
              <span>Branch</span>
              <input onChange={(event) => updateField('branch', event.target.value)} value={form.branch} />
            </label>
          </div>
          <label className={styles.checkboxField}>
            <input
              checked={form.repoIsPrivate}
              onChange={(event) => updateBooleanField('repoIsPrivate', event.target.checked)}
              type="checkbox"
            />
            <span>Private repository</span>
          </label>
          {form.repoIsPrivate ? (
            <label className={styles.field}>
              <span>
                GitHub access token <em>*</em>
              </span>
              <input
                autoComplete="off"
                onChange={(event) => updateField('repoToken', event.target.value)}
                placeholder="Token with read access to this repository"
                type="password"
                value={form.repoToken}
              />
              <small>The token is used only for the backend clone request and is not shown in the review preview.</small>
            </label>
          ) : null}
        </>
      ) : null}
      {form.sourceKind === 'local' ? (
        <label className={styles.field}>
          <span>
            Local Legacy Code Folder <em>*</em>
          </span>
          <div className={styles.pathPickerRow}>
            <input onChange={(event) => updateField('localPath', event.target.value)} value={form.localPath} />
            <button disabled={localUploadLoading} onClick={openLocalFolderPicker} type="button">
              {localUploadLoading ? 'Uploading...' : 'Choose Folder'}
            </button>
          </div>
          <small>Choose a folder from this laptop. Files are uploaded to the backend workspace for ingestion.</small>
          {localUploadMessage ? <p className={styles.uploadStatus}>{localUploadMessage}</p> : null}
          {localUploadError ? <p className={styles.uploadError}>{localUploadError}</p> : null}
        </label>
      ) : null}
      {form.sourceKind === 'cloud' ? (
        <div className={styles.splitFields}>
          <label className={styles.field}>
            <span>
              Provider <em>*</em>
            </span>
            <select onChange={(event) => updateField('storageProvider', event.target.value)} value={form.storageProvider}>
              <option value="gcs">GCS</option>
              <option value="s3">S3</option>
              <option value="azure_blob">Azure Blob</option>
            </select>
          </label>
          <label className={styles.field}>
            <span>
              Bucket <em>*</em>
            </span>
            <input onChange={(event) => updateField('storageBucket', event.target.value)} placeholder="bucket-name" value={form.storageBucket} />
          </label>
          <label className={styles.field}>
            <span>Prefix</span>
            <input onChange={(event) => updateField('storagePrefix', event.target.value)} placeholder="folder/path" value={form.storagePrefix} />
          </label>
        </div>
      ) : null}
    </div>
  );
}

function TargetStep({ form, setForm }: TargetStepProps) {
  const recommendation = targetRecommendations[form.targetPlatform];
  const showTargetPlanningFields = form.targetPlatform !== 'Store in Local Directory';
  const updateField = (field: keyof FormState, value: string) => {
    setForm((currentForm) => ({ ...currentForm, [field]: value }));
  };

  return (
    <div className={styles.form}>
      <div className={styles.centerTitle}>
        <p>Step 2 of 3</p>
        <h2>Select Target Platform</h2>
      </div>
      <div className={styles.group}>
        <h2>
          Target Cloud Platform <em>*</em>
        </h2>
        <div className={styles.targetGrid}>
          {targetOptions.map((option) => {
            const selected = option.label === form.targetPlatform;
            const Icon = option.icon;

            return (
              <button
                aria-pressed={selected}
                className={cn(styles.targetCard, selected && styles.selectedCard)}
                key={option.label}
                onClick={() => updateField('targetPlatform', option.label)}
                type="button"
              >
                <span className={cn(styles.radio, selected && styles.radioSelected)} />
                <Icon aria-hidden="true" className={option.iconClassName} size={42} />
                <strong>{option.label}</strong>
              </button>
            );
          })}
        </div>
      </div>
      {showTargetPlanningFields ? (
        <div className={styles.splitFields}>
          <label className={styles.field}>
            <span>Scheduler</span>
            <input onChange={(event) => updateField('scheduler', event.target.value)} placeholder="Cloud Composer, Airflow..." value={form.scheduler} />
          </label>
          <label className={styles.field}>
            <span>Scale Validation</span>
            <input onChange={(event) => updateField('scaleValidation', event.target.value)} placeholder="Peak rows, backfill window, SLA assumptions..." value={form.scaleValidation} />
          </label>
        </div>
      ) : null}
      <div className={styles.recommendation}>
        <Info aria-hidden="true" size={22} />
        <div>
          <strong>{recommendation.title}</strong>
          <ul>
            {recommendation.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}

function ReviewStep({ form }: ReviewStepProps) {
  return (
    <div className={styles.review}>
      <div className={styles.centerTitle}>
        <p>Step 3 of 3</p>
        <h2>Review &amp; Launch</h2>
      </div>
      <div className={styles.summaryBlock}>
        <span>Pipeline</span>
        <strong>{compactReviewValue(form.pipelineName, 'Untitled migration')}</strong>
      </div>
      <div className={styles.configPreview}>
        <div className={styles.configPreviewHeader}>
          <strong>Launch Details</strong>
        </div>
        <div className={styles.configGrid}>
          {reviewConfigSections(form).map((section) => (
            <section className={styles.configSection} key={section.title}>
              <h3>{section.title}</h3>
              <dl>
                {section.rows.map(([label, value]) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
        </div>
      </div>
      
    </div>
  );
}

function reviewConfigSections(form: FormState): ReviewConfigSection[] {
  const sourceRows: Array<[string, string]> = [['Source type', sourceTypeLabel(form.sourceKind)]];

  if (form.sourceKind === 'github') {
    sourceRows.push(['Repository', reviewRepositoryValue(form.repoUrl)]);
    sourceRows.push(['Branch', compactReviewValue(form.branch, 'main')]);
    sourceRows.push(['Visibility', form.repoIsPrivate ? 'Private repository' : 'Public repository']);
  }

  if (form.sourceKind === 'cloud') {
    sourceRows.push(['Provider', compactReviewValue(form.storageProvider, 'gcs')]);
    sourceRows.push(['Bucket', compactReviewValue(form.storageBucket)]);
    sourceRows.push(['Prefix', compactReviewValue(form.storagePrefix)]);
  }

  if (form.sourceKind === 'local') {
    sourceRows.push(['Folder path', compactReviewValue(form.localPath)]);
  }

  if (form.includeGlobs.trim()) {
    sourceRows.push(['Include patterns', compactReviewValue(parseList(form.includeGlobs).join(', '))]);
  }

  if (form.excludeGlobs.trim()) {
    sourceRows.push(['Exclude patterns', compactReviewValue(parseList(form.excludeGlobs).join(', '))]);
  }

  const deliveryRows: Array<[string, string]> = [
    ['Target platform', form.targetPlatform],
    ['Output mode', form.targetPlatform === 'Store in Local Directory' ? 'Local file output' : 'Cloud-managed output'],
  ];

  if (form.targetPlatform !== 'Store in Local Directory') {
    deliveryRows.push(['Scheduler', compactReviewValue(form.scheduler)]);
    deliveryRows.push(['Scale validation', compactReviewValue(form.scaleValidation)]);
  }

  return [
    { rows: sourceRows, title: 'Source' },
    { rows: deliveryRows, title: 'Delivery' },
  ];
}

function buildTargetConfig(form: FormState): TargetConfig {
  const source: SourceConfig = buildSourceConfig(form);
  const includeGlobs = parseList(form.includeGlobs);
  const excludeGlobs = parseList(form.excludeGlobs);
  const targetConfig: TargetConfig = {
    output:
      form.targetPlatform === 'Store in Local Directory'
        ? {
            type: 'local',
          }
        : undefined,
    pipeline_name: form.pipelineName.trim(),
    source,
    target_platform: form.targetPlatform,
  };

  if (includeGlobs.length) {
    source.include_globs = includeGlobs;
  }

  if (excludeGlobs.length) {
    source.exclude_globs = excludeGlobs;
  }

  if (form.targetPlatform !== 'Store in Local Directory') {
    targetConfig.scale_validation = form.scaleValidation.trim() || undefined;
    targetConfig.scheduler = form.scheduler.trim() || undefined;
  }

  return targetConfig;
}

function buildSourceConfig(form: FormState): SourceConfig {
  if (form.sourceKind === 'github') {
    const source: SourceConfig = {
      branch: form.branch.trim() || 'main',
      repo_url: form.repoUrl.trim(),
      type: 'github',
    };

    if (form.repoIsPrivate) {
      source.is_private = true;
      source.credentials = { token: form.repoToken.trim() };
    }

    return source;
  }

  if (form.sourceKind === 'cloud') {
    return {
      bucket: form.storageBucket.trim(),
      prefix: form.storagePrefix.trim() || undefined,
      provider: form.storageProvider.trim() || 'gcs',
      type: 'cloud',
    };
  }

  return {
    path: form.localPath.trim(),
    type: 'local',
  };
}

function selectedSourceHasRequiredValue(form: FormState) {
  if (form.sourceKind === 'github') {
    return isLikelyRepositoryUrl(form.repoUrl) && (!form.repoIsPrivate || form.repoToken.trim().length > 0);
  }

  if (form.sourceKind === 'cloud') {
    return form.storageBucket.trim().length > 0;
  }

  return form.localPath.trim().length > 0;
}

function sourceTypeLabel(sourceKind: SourceKind) {
  const labels: Record<SourceKind, string> = {
    cloud: 'Storage bucket',
    github: 'Git repository',
    local: 'Local folder',
  };

  return labels[sourceKind];
}

function reviewRepositoryValue(value: string) {
  const compactValue = compactReviewValue(value);

  if (compactValue === 'Not specified') {
    return compactValue;
  }

  return isLikelyRepositoryUrl(value) ? compactValue : 'Needs a valid repository URL';
}

function compactReviewValue(value: string, fallback = 'Not specified') {
  const normalized = value.trim().replace(/\s+/g, ' ');

  if (!normalized) {
    return fallback;
  }

  return normalized.length > 84 ? `${normalized.slice(0, 81)}...` : normalized;
}

function isLikelyRepositoryUrl(value: string) {
  const normalized = value.trim();

  if (/\s/.test(normalized)) {
    return false;
  }

  if (/^git@[\w.-]+:[\w./-]+(?:\.git)?$/i.test(normalized)) {
    return true;
  }

  try {
    const url = new URL(normalized);

    return ['http:', 'https:', 'ssh:', 'git:'].includes(url.protocol);
  } catch {
    return false;
  }
}

function localDirectoryUploadErrorMessage(error: unknown) {
  if (error instanceof PipelineApiError && error.status === 404) {
    return 'Local folder upload is not available. Restart or rebuild the FastAPI backend so /filesystem/uploads/directory is loaded.';
  }

  if (error instanceof Error) {
    return error.message;
  }

  return 'Unable to upload the selected folder.';
}

function parseList(value: string) {
  return value
    .split(/[\n,]/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function resolveRunId(pipelineName: string, suffix: string) {
  const nameSlug = sanitizeRunId(pipelineName).slice(0, 56).replace(/-+$/g, '');
  return `${nameSlug || 'migration'}-${suffix}`;
}

function sanitizeRunId(value: string) {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, '-')
    .replace(/^-+|-+$/g, '');
}

function createRunIdSuffix(date = new Date()) {
  return [
    date.getFullYear(),
    String(date.getMonth() + 1).padStart(2, '0'),
    String(date.getDate()).padStart(2, '0'),
    '-',
    String(date.getHours()).padStart(2, '0'),
    String(date.getMinutes()).padStart(2, '0'),
    String(date.getSeconds()).padStart(2, '0'),
  ].join('');
}

function formatTimestamp() {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date());
}
