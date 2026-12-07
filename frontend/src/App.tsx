import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  Check,
  Download,
  Eye,
  FileImage,
  FileText,
  FolderOpen,
  HardDrive,
  LoaderCircle,
  Ruler,
  Search,
  ScanLine,
  Shapes,
  Square,
  TextSearch,
  RefreshCw,
  X
} from "lucide-react";
import {
  addManualOCRBlock, assetUrl, getAnalysisJob, getDrawingAnalysis, listDrawings,
  reviewOCRBlock, startAnalysisJob, stopAnalysisJob, uploadDrawing
} from "./lib/api";
import type { AnalysisJob, AnalysisPage, Drawing, DrawingAnalysis, OCRReviewStatus } from "./types/drawing";

type UploadState = {
  id: string;
  file: File;
  progress: number;
  status: "queued" | "uploading" | "complete" | "error";
  error?: string;
};

const ACCEPTED_TYPES = ".pdf,.png,.jpg,.jpeg,.tif,.tiff";
const ANALYSIS_JOB_KEY = ["analysis-job"] as const;

function isActiveJob(job?: AnalysisJob | null) {
  return job?.phase === "preparing" || job?.phase === "analyzing" || job?.phase === "saving";
}

function formatBytes(bytes: number): string {
  if (bytes === 0) {
    return "0 B";
  }
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[exponent]}`;
}

function formatDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.valueOf())
    ? "Date unknown"
    : date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function fileIcon(extension: string) {
  return extension === "pdf" ? <FileText size={18} /> : <FileImage size={18} />;
}

export default function App() {
  const [queue, setQueue] = useState<UploadState[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [selectedDrawingId, setSelectedDrawingId] = useState<string | null>(
    () => new URLSearchParams(window.location.search).get("drawing")
  );
  const [manualSaveVersion, setManualSaveVersion] = useState(0);
  const [dismissedJob, setDismissedJob] = useState<string>();
  const inputRef = useRef<HTMLInputElement>(null);
  const lastCompletedJob = useRef<string>();
  const queryClient = useQueryClient();

  const drawingsQuery = useQuery({
    queryKey: ["drawings"],
    queryFn: listDrawings
  });

  const uploadMutation = useMutation({
    mutationFn: async (uploads: Array<{ id: string; file: File }>) => {
      for (const upload of uploads) {
        setQueue((items) =>
          items.map((item) =>
            item.id === upload.id ? { ...item, status: "uploading", progress: 1, error: undefined } : item
          )
        );
        try {
          await uploadDrawing(upload.file, (progress) => {
            setQueue((items) =>
              items.map((item) => (item.id === upload.id ? { ...item, progress } : item))
            );
          });
          setQueue((items) =>
            items.map((item) =>
              item.id === upload.id ? { ...item, status: "complete", progress: 100 } : item
            )
          );
        } catch (error) {
          setQueue((items) =>
            items.map((item) =>
              item.id === upload.id
                ? {
                    ...item,
                    status: "error",
                    error: error instanceof Error ? error.message : "Upload failed."
                  }
                : item
            )
          );
        }
      }
    },
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["drawings"] });
    }
  });

  const jobQuery = useQuery({
    queryKey: ANALYSIS_JOB_KEY,
    queryFn: ({ signal }) => getAnalysisJob(signal),
    refetchInterval: (query) => isActiveJob(query.state.data) ? 800 : 3000
  });
  async function cacheJob(job: AnalysisJob) {
    await queryClient.cancelQueries({ queryKey: ANALYSIS_JOB_KEY });
    queryClient.setQueryData(ANALYSIS_JOB_KEY, job);
    void queryClient.invalidateQueries({ queryKey: ANALYSIS_JOB_KEY });
  }
  const analysisMutation = useMutation({
    mutationFn: startAnalysisJob,
    onSuccess: cacheJob
  });
  const stopMutation = useMutation({
    mutationFn: stopAnalysisJob,
    onSuccess: cacheJob,
    onError: () => { void queryClient.invalidateQueries({ queryKey: ANALYSIS_JOB_KEY }); }
  });
  const job = jobQuery.data;
  const workId = analysisMutation.isPending ? analysisMutation.variables.drawingId
    : isActiveJob(job) ? job?.drawing_id : undefined;

  useEffect(() => {
    if (job?.phase !== "completed" || lastCompletedJob.current === job.id) return;
    lastCompletedJob.current = job.id;
    void queryClient.invalidateQueries({ queryKey: ["drawing-analysis", job.drawing_id] });
    void queryClient.invalidateQueries({ queryKey: ["drawings"] });
  }, [job, queryClient]);
  const reviewMutation = useMutation({
    mutationFn: reviewOCRBlock,
    onSuccess: (result) => {
      queryClient.setQueryData(["drawing-analysis", result.drawing_id], result);
    }
  });
  const manualBlockMutation = useMutation({
    mutationFn: addManualOCRBlock,
    onSuccess: (result) => {
      queryClient.setQueryData(["drawing-analysis", result.drawing_id], result);
      setManualSaveVersion((version) => version + 1);
    }
  });
  const analysisQuery = useQuery({
    queryKey: ["drawing-analysis", selectedDrawingId],
    queryFn: () => getDrawingAnalysis(selectedDrawingId as string),
    enabled: selectedDrawingId !== null
  });

  useEffect(() => {
    const url = new URL(window.location.href);
    if (selectedDrawingId) url.searchParams.set("drawing", selectedDrawingId);
    else url.searchParams.delete("drawing");
    window.history.replaceState(null, "", url);
  }, [selectedDrawingId]);

  const stats = useMemo(() => {
    const drawings = drawingsQuery.data ?? [];
    const imageCount = drawings.filter((drawing) => drawing.file_extension !== "pdf").length;
    return {
      pdfs: drawings.length - imageCount,
      images: imageCount
    };
  }, [drawingsQuery.data]);

  function enqueue(files: FileList | File[]) {
    const accepted = Array.from(files).filter((file) => {
      const name = file.name.toLowerCase();
      return ACCEPTED_TYPES.split(",").some((extension) => name.endsWith(extension));
    });
    if (accepted.length === 0) {
      return;
    }
    const uploads = accepted.map((file) => ({ id: crypto.randomUUID(), file }));
    setQueue((items) => [
      ...uploads.map(({ id, file }) => ({ id, file, progress: 0, status: "queued" as const })),
      ...items
    ]);
    uploadMutation.mutate(uploads);
  }

  function retryUpload(item: UploadState) {
    setQueue((items) => items.map((entry) => entry.id === item.id
      ? { ...entry, status: "queued", progress: 0, error: undefined }
      : entry));
    uploadMutation.mutate([{ id: item.id, file: item.file }]);
  }

  function removeFinished() {
    setQueue((items) => items.filter((item) => item.status === "uploading" || item.status === "queued"));
  }

  function analyze(drawing: Drawing) {
    if (workId) return;
    if (drawing.has_analysis && !window.confirm("Run analysis again? A successful run will replace saved results, including any manual reviews.")) {
      return;
    }
    stopMutation.reset();
    setSelectedDrawingId(drawing.id);
    analysisMutation.mutate({ drawingId: drawing.id, replaceReviewed: drawing.has_analysis });
  }

  return (
    <main className="min-h-screen bg-panel text-ink">
      <header className="border-b border-line bg-[#eef2f6]">
        <div className="mx-auto flex min-h-14 w-full max-w-[1480px] items-center justify-between gap-3 px-4 sm:px-7 lg:px-9">
          <div className="flex min-w-0 items-center gap-3">
            <ScanLine size={20} strokeWidth={1.8} className="shrink-0 text-accent" aria-hidden />
            <h1 className="truncate text-base font-semibold">ForgeSight</h1>
            <span className="hidden border-l border-[#c8d0d8] pl-3 text-xs text-slate-600 sm:inline">Drawing workspace</span>
          </div>
          <span className="inline-flex shrink-0 items-center gap-1.5 text-xs text-slate-600"><HardDrive size={14} aria-hidden /> On this device</span>
        </div>
      </header>
      <div className="mx-auto w-full max-w-[1480px]">
        <div className="space-y-5 px-4 pb-10 pt-4 sm:px-7 lg:px-9">
          <section
            aria-label="Drawing commands"
            onDragOver={(event) => { if (event.dataTransfer.types.includes("Files")) { event.preventDefault(); setIsDragging(true); } }}
            onDragLeave={(event) => {
              if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setIsDragging(false);
            }}
            onDrop={(event) => { event.preventDefault(); setIsDragging(false); enqueue(event.dataTransfer.files); }}
            className={`flex min-h-14 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-y px-2.5 py-2 sm:px-3 ${isDragging ? "border-accent bg-[#eaf3ff]" : "border-line bg-white"}`}
          >
            <div className="flex items-center gap-2">
              <button type="button" onClick={() => inputRef.current?.click()} className="inline-flex h-9 items-center justify-center gap-2 rounded-md bg-accent px-3 text-sm font-medium text-white hover:bg-[#004e8c]" title="Add PDF, PNG, JPEG or TIFF drawings">
                <FolderOpen size={16} aria-hidden /> Add drawings
              </button>
              <span className="mx-1 h-6 border-l border-line" aria-hidden />
              <button type="button" onClick={() => void drawingsQuery.refetch()} className="inline-flex h-9 items-center justify-center gap-2 rounded-md px-2 text-sm text-slate-700 hover:bg-panel" title="Refresh drawings" aria-label="Refresh drawings">
                <RefreshCw size={16} aria-hidden /><span className="hidden sm:inline">Refresh</span>
              </button>
            </div>
            <span className="text-xs tabular-nums text-slate-600">{isDragging ? "Drop to add" : `${stats.pdfs} PDF · ${stats.images} ${stats.images === 1 ? "image" : "images"}`}</span>
            <input ref={inputRef} type="file" multiple accept={ACCEPTED_TYPES} onChange={(event) => { if (event.target.files) { enqueue(event.target.files); event.target.value = ""; } }} className="hidden" />
          </section>

          {queue.length > 0 && <UploadQueue items={queue} onRetry={retryUpload} onClear={removeFinished} />}

          {(job && job.id !== dismissedJob || analysisMutation.isError) && (
            <AnalysisJobStatus
              job={job?.id !== dismissedJob ? job ?? undefined : undefined}
              isStopping={stopMutation.isPending}
              statusUnavailable={jobQuery.isError}
              error={analysisMutation.error?.message ?? (stopMutation.variables === job?.id ? stopMutation.error?.message : undefined)}
              onStop={(id) => stopMutation.mutate(id)}
              onReview={(id) => {
                setSelectedDrawingId(id);
                requestAnimationFrame(() => document.getElementById("analysis-title")?.scrollIntoView({ block: "start" }));
              }}
              onDismiss={() => {
                if (job) setDismissedJob(job.id);
                analysisMutation.reset();
              }}
            />
          )}

          <RecentDrawings
            drawings={drawingsQuery.data ?? []}
            isLoading={drawingsQuery.isLoading}
            isError={drawingsQuery.isError}
            analyzingDrawingId={workId}
            selectedDrawingId={selectedDrawingId}
            onAnalyze={analyze}
            onReview={setSelectedDrawingId}
          />

          <AnalysisPanel
            drawingName={drawingsQuery.data?.find((drawing) => drawing.id === selectedDrawingId)?.original_filename ?? "Drawing analysis"}
            analysis={analysisQuery.data}
            isLoading={analysisQuery.isLoading}
            isAnalyzing={workId === selectedDrawingId}
            error={analysisQuery.isError ? analysisQuery.error.message : undefined}
            savingReviewId={reviewMutation.isPending ? `${reviewMutation.variables.pageNumber}:${reviewMutation.variables.blockId}` : undefined}
            isAddingManualBlock={manualBlockMutation.isPending}
            manualAddError={manualBlockMutation.isError ? manualBlockMutation.error.message : undefined}
            manualSaveVersion={manualSaveVersion}
            onReviewBlock={(input) => reviewMutation.mutate(input)}
            onAddManualBlock={(input) => manualBlockMutation.mutate(input)}
            onClose={() => setSelectedDrawingId(null)}
          />
        </div>
      </div>
    </main>
  );
}

function AnalysisJobStatus({ job, isStopping, statusUnavailable, error, onStop, onReview, onDismiss }: {
  job?: AnalysisJob;
  isStopping: boolean;
  statusUnavailable: boolean;
  error?: string;
  onStop: (id: string) => void;
  onReview: (drawingId: string) => void;
  onDismiss: () => void;
}) {
  const active = isActiveJob(job);
  const phase = !job ? "Could not start analysis" : job.cancel_requested && active ? "Stopping after the current step" : {
    preparing: "Preparing pages",
    analyzing: `Analyzing page ${job.pages_completed + 1} of ${job.pages_total}`,
    saving: "Saving results",
    completed: "Analysis complete",
    cancelled: "Analysis stopped",
    failed: "Analysis failed"
  }[job.phase];
  const message = error ?? job?.error ?? (statusUnavailable && active ? "Live status unavailable. Reconnecting..." : undefined);

  return (
    <section aria-label="Analysis job" className="border-y border-line bg-white px-3 py-3 sm:px-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div role="status" className="flex min-w-0 flex-1 items-center gap-3">
          {active ? <LoaderCircle size={18} className="shrink-0 text-accent motion-safe:animate-spin" aria-hidden /> :
            job?.phase === "completed" ? <CheckCircle2 size={18} className="shrink-0 text-emerald-800" aria-hidden /> :
            job?.phase === "cancelled" ? <Square size={16} className="shrink-0 text-slate-500" aria-hidden /> :
            <AlertTriangle size={18} className="shrink-0 text-red-700" aria-hidden />}
          <div className="min-w-0">
            <p className="break-words text-sm font-semibold tabular-nums">{phase}</p>
            {job && <p className="truncate text-xs text-slate-600" title={job.filename}>{job.filename}</p>}
          </div>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {job && active && job.phase !== "saving" && (
            <button type="button" onClick={() => onStop(job.id)} disabled={isStopping || job.cancel_requested}
              className="inline-flex h-9 items-center gap-1.5 rounded-md border border-line px-2.5 text-xs font-medium hover:border-slate-500 disabled:opacity-50">
              <Square size={13} aria-hidden /> Stop
            </button>
          )}
          {job?.phase === "completed" && (
            <button type="button" onClick={() => onReview(job.drawing_id)} className="inline-flex h-9 items-center gap-1.5 rounded-md border border-line px-2.5 text-xs font-medium hover:border-slate-500">
              <Eye size={14} aria-hidden /> Review
            </button>
          )}
          {!active && <button type="button" onClick={onDismiss} aria-label="Dismiss analysis status" title="Dismiss analysis status"
            className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-line text-slate-600 hover:border-slate-500"><X size={15} /></button>}
        </div>
      </div>
      {active && job?.pages_total && (
        <progress aria-label="Pages analyzed" value={job.pages_completed} max={job.pages_total}
          className="analysis-progress mt-2 block h-1 w-full" />
      )}
      {message && <p role="alert" className="mt-2 break-words text-xs text-red-700">{message}</p>}
    </section>
  );
}

function UploadQueue({ items, onRetry, onClear }: {
  items: UploadState[];
  onRetry: (item: UploadState) => void;
  onClear: () => void;
}) {
  const canClear = items.some((item) => item.status === "complete" || item.status === "error");
  return (
    <section aria-label="Upload activity" className="border-y border-line bg-white px-3 sm:px-4">
      <div className="flex min-h-11 items-center justify-between gap-3 border-b border-line">
        <h2 className="text-sm font-semibold">Upload activity <span className="ml-1 font-normal text-slate-500">{items.length}</span></h2>
        {canClear && <button type="button" onClick={onClear} className="text-xs text-slate-500 underline decoration-transparent underline-offset-2 hover:text-ink hover:decoration-current">Clear finished</button>}
      </div>
      <div className="divide-y divide-line">
        {items.map((item) => (
          <div key={item.id} className="grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 py-2 sm:grid-cols-[minmax(180px,1fr)_minmax(100px,220px)_90px_auto]">
            <div className="min-w-0"><p className="truncate text-xs font-medium">{item.file.name}</p><p className="text-[11px] text-slate-500">{formatBytes(item.file.size)}{item.error ? ` · ${item.error}` : ""}</p></div>
            {item.status !== "error" && <div className="col-span-2 h-1.5 overflow-hidden rounded-full bg-[#e6e8eb] sm:col-span-1"><div className="h-full bg-[#2459a8] transition-[width]" style={{ width: `${item.progress}%` }} /></div>}
            <StatusBadge status={item.status} />
            {item.status === "error" && <button type="button" onClick={() => onRetry(item)} className="inline-flex h-8 items-center gap-1.5 rounded border border-line px-2 text-xs font-medium hover:border-slate-500" title={`Retry ${item.file.name}`}><RefreshCw size={13} />Retry</button>}
            {item.status === "complete" && <span className="text-xs text-slate-500">Uploaded</span>}
            {item.status === "uploading" && <span className="text-right text-xs tabular-nums text-slate-500">{item.progress}%</span>}
            {item.status === "queued" && <span className="text-xs text-slate-500">Queued</span>}
          </div>
        ))}
      </div>
    </section>
  );
}

function StatusBadge({ status }: { status: UploadState["status"] }) {
  const styles = {
    queued: "text-slate-500",
    uploading: "text-[#2459a8]",
    complete: "text-emerald-800",
    error: "text-red-700"
  };
  return (
    <span className={`shrink-0 text-xs font-medium ${styles[status]}`}>
      {status}
    </span>
  );
}

function RecentDrawings({
  drawings,
  isLoading,
  isError,
  analyzingDrawingId,
  selectedDrawingId,
  onAnalyze,
  onReview
}: {
  drawings: Drawing[];
  isLoading: boolean;
  isError: boolean;
  analyzingDrawingId: string | undefined;
  selectedDrawingId: string | null;
  onAnalyze: (drawing: Drawing) => void;
  onReview: (drawingId: string) => void;
}) {
  const [search, setSearch] = useState("");
  const [fileType, setFileType] = useState<"all" | "pdf" | "image">("all");
  const [analysisFilter, setAnalysisFilter] = useState<"all" | "needed" | "analyzed">("all");
  const visibleDrawings = drawings.filter((drawing) => {
    const matchesSearch = drawing.original_filename.toLowerCase().includes(search.trim().toLowerCase());
    const matchesType = fileType === "all"
      || (fileType === "pdf" ? drawing.file_extension === "pdf" : drawing.file_extension !== "pdf");
    const matchesAnalysis = analysisFilter === "all"
      || (analysisFilter === "analyzed" ? drawing.has_analysis : !drawing.has_analysis);
    return matchesSearch && matchesType && matchesAnalysis;
  });

  return (
    <section id="drawing-library" className="min-w-0 scroll-mt-4">
      <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2 border-b border-[#cfd4da] pb-3">
        <div>
          <h2 className="text-lg font-semibold">Drawings</h2>
          <p className="mt-1 text-xs text-slate-500">{visibleDrawings.length} shown · {drawings.length} stored · {drawings.filter((drawing) => !drawing.has_analysis).length} pending</p>
        </div>
        {isError && (
          <span className="inline-flex items-center gap-1 text-sm text-red-700">
            <AlertTriangle size={15} />
            Could not refresh
          </span>
        )}
      </div>
      <div className="flex flex-col gap-3 border-b border-line py-3 lg:flex-row lg:items-center lg:justify-between">
        <label className="relative min-w-0 lg:max-w-[340px] lg:flex-1">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search drawings by filename"
            aria-label="Search drawings by filename"
            className="h-9 w-full rounded-md border border-line bg-white pl-9 pr-3 text-sm outline-none transition placeholder:text-slate-400 focus:border-[#2459a8] focus:ring-2 focus:ring-[#dbe5f4]"
          />
        </label>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <div className="flex shrink-0 gap-3" role="group" aria-label="Filter drawing type">
          {(["all", "pdf", "image"] as const).map((type) => (
            <button
              key={type}
              type="button"
              aria-pressed={fileType === type}
              onClick={() => setFileType(type)}
              className={`h-8 border-b-2 px-1 text-xs font-medium capitalize transition ${fileType === type ? "border-ink text-ink" : "border-transparent text-slate-500 hover:text-ink"}`}
            >
              {type === "image" ? "Images" : type === "pdf" ? "PDFs" : "All"}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-xs text-slate-500">
          <span>Analysis</span>
          <select value={analysisFilter} onChange={(event) => setAnalysisFilter(event.target.value as typeof analysisFilter)} aria-label="Filter by analysis status" className="h-8 rounded-md border border-line bg-white px-2 text-xs text-ink outline-none focus:border-[#2459a8]">
            <option value="all">All</option>
            <option value="needed">Needs analysis</option>
            <option value="analyzed">Analyzed</option>
          </select>
        </label>
        </div>
      </div>
      {visibleDrawings.length > 0 && <div aria-hidden className="hidden grid-cols-[72px_minmax(0,1fr)_70px_112px_168px] gap-3 border-b border-line bg-[#edf0f2] px-3 py-2 text-xs font-medium text-slate-600 sm:grid lg:grid-cols-[72px_minmax(0,1fr)_100px_128px_168px]">
        <span className="col-span-2">Name</span><span>Type</span><span>Analysis</span><span className="text-right">Actions</span>
      </div>}
      <div role="list" aria-label="Stored drawings" tabIndex={selectedDrawingId && visibleDrawings.length > 3 ? 0 : undefined}
        className={`divide-y divide-line border-b border-line bg-white ${selectedDrawingId ? "max-h-[16rem] overflow-y-auto" : ""}`}>
        {isLoading ? (
          Array.from({ length: 4 }).map((_, index) => <div key={index} className="h-[76px] animate-pulse bg-white" />)
        ) : drawings.length === 0 ? (
          <EmptyState label="No drawings stored" />
        ) : visibleDrawings.length === 0 ? (
          <EmptyState label="No drawings match these filters" />
        ) : (
          visibleDrawings.map((drawing) => <DrawingRow
            key={drawing.id}
            drawing={drawing}
            isAnalyzing={analyzingDrawingId === drawing.id}
            analysisBusy={analyzingDrawingId !== undefined}
            isSelected={selectedDrawingId === drawing.id}
            onAnalyze={() => onAnalyze(drawing)}
            onReview={() => onReview(drawing.id)}
          />)
        )}
      </div>
    </section>
  );
}

function DrawingRow({
  drawing,
  isAnalyzing,
  analysisBusy,
  isSelected,
  onAnalyze,
  onReview
}: {
  drawing: Drawing;
  isAnalyzing: boolean;
  analysisBusy: boolean;
  isSelected: boolean;
  onAnalyze: () => void;
  onReview: () => void;
}) {
  const thumbnailUrl = assetUrl(drawing.thumbnail_url);
  const downloadUrl = assetUrl(drawing.download_url);

  return (
    <article role="listitem" className={`grid min-w-0 grid-cols-[46px_minmax(0,1fr)_auto] items-center gap-3 px-2 py-2 sm:grid-cols-[72px_minmax(0,1fr)_70px_112px_168px] sm:px-3 lg:grid-cols-[72px_minmax(0,1fr)_100px_128px_168px] ${isSelected ? "bg-[#eaf3ff]" : "hover:bg-[#f7f8fa]"}`}>
      <div className="flex aspect-[4/3] items-center justify-center overflow-hidden rounded border border-line bg-white">
        {thumbnailUrl ? (
          <img
            src={thumbnailUrl}
            alt={`${drawing.original_filename} thumbnail`}
            className="h-full w-full object-contain"
          />
        ) : (
          fileIcon(drawing.file_extension)
        )}
      </div>
      <div className="min-w-0">
        <p className="truncate text-sm font-medium" title={drawing.original_filename}>{drawing.original_filename}</p>
        <p className="mt-1 text-xs text-slate-500 sm:hidden">{drawing.file_extension.toUpperCase()} · {formatBytes(drawing.file_size_bytes)} · {formatDate(drawing.created_at)}</p>
        <p className="mt-1 hidden text-xs text-slate-500 sm:block">{formatBytes(drawing.file_size_bytes)} · Added {formatDate(drawing.created_at)}</p>
      </div>
      <span className="hidden text-xs text-slate-500 sm:block">{drawing.file_extension.toUpperCase()}</span>
      <span className={`hidden items-center gap-1.5 text-xs sm:inline-flex ${isAnalyzing ? "text-accent" : drawing.has_analysis ? "text-emerald-800" : "text-slate-500"}`}>
        {drawing.has_analysis && !isAnalyzing && <CheckCircle2 size={13} aria-hidden />}
        {isAnalyzing ? "Analyzing" : drawing.has_analysis ? "Analyzed" : "Needs analysis"}
      </span>
      <div className="flex items-center justify-end gap-1.5">
        <a href={downloadUrl ?? "#"} aria-label={`Open ${drawing.original_filename}`} title="Open source file" className="hidden h-9 w-9 items-center justify-center rounded-md border border-line bg-white text-slate-600 hover:border-slate-500 hover:text-ink sm:inline-flex"><Eye size={15} /></a>
        <button type="button" onClick={drawing.has_analysis ? onReview : onAnalyze} disabled={isAnalyzing || (!drawing.has_analysis && analysisBusy)} className="inline-flex h-9 min-w-[76px] items-center justify-center gap-1.5 rounded-md border border-line bg-white px-2.5 text-xs font-medium text-accent hover:border-[#b7cee5] hover:bg-[#f5faff] disabled:opacity-60">
          {isAnalyzing ? <LoaderCircle size={14} className="animate-spin" /> : drawing.has_analysis ? <Eye size={14} /> : <ScanLine size={14} />}
          <span>{isAnalyzing ? "Working" : drawing.has_analysis ? "Review" : "Analyze"}</span>
        </button>
        {drawing.has_analysis && <button type="button" onClick={onAnalyze} disabled={analysisBusy} aria-label={`Re-analyze ${drawing.original_filename}`} title="Re-analyze drawing" className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-line bg-white text-slate-600 hover:border-slate-500 hover:text-ink disabled:opacity-50"><RefreshCw size={14} /></button>}
      </div>
    </article>
  );
}

function AnalysisPanel({
  drawingName,
  analysis,
  isLoading,
  isAnalyzing,
  error,
  savingReviewId,
  onReviewBlock,
  isAddingManualBlock,
  manualAddError,
  manualSaveVersion,
  onAddManualBlock,
  onClose
}: {
  drawingName: string;
  analysis?: DrawingAnalysis;
  isLoading: boolean;
  isAnalyzing: boolean;
  error?: string;
  savingReviewId?: string;
  isAddingManualBlock: boolean;
  manualAddError?: string;
  manualSaveVersion: number;
  onReviewBlock: (input: {
    drawingId: string;
    pageNumber: number;
    blockId: string;
    reviewStatus: OCRReviewStatus;
    reviewedText?: string;
  }) => void;
  onAddManualBlock: (input: {
    drawingId: string;
    pageNumber: number;
    text: string;
    polygon: [number, number][];
  }) => void;
  onClose: () => void;
}) {
  const [pageIndex, setPageIndex] = useState(0);
  const [showText, setShowText] = useState(true);
  const [showDimensions, setShowDimensions] = useState(true);
  const [showGeometry, setShowGeometry] = useState(false);

  useEffect(() => setPageIndex(0), [analysis?.drawing_id]);

  if (isAnalyzing || (!analysis && !isLoading && !error)) return null;
  const page = analysis?.pages[pageIndex];

  return (
    <section className="overflow-hidden rounded-lg border border-line bg-white" aria-labelledby="analysis-title">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3 sm:px-5">
        <div className="min-w-0">
          <h2 id="analysis-title" className="text-base font-semibold">Drawing review</h2>
          <p className="truncate text-xs text-slate-600" title={drawingName}>{drawingName}</p>
        </div>
        <div className="flex items-center gap-2">
          {page && <span className="rounded border border-line px-2 py-1 text-[11px] font-medium text-slate-600">Scale unknown · units unverified</span>}
          <button type="button" onClick={onClose} className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-line text-slate-600 hover:border-accent hover:text-accent" title="Close results" aria-label="Close results"><X size={16} /></button>
        </div>
      </div>
      {error ? (
        <div role="alert" className="m-4 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div>
      ) : isLoading ? (
        <div className="flex min-h-24 items-center justify-center gap-3 text-sm text-slate-600"><LoaderCircle size={18} className="motion-safe:animate-spin text-accent" />Loading saved results...</div>
      ) : analysis?.pages.length === 0 ? (
        <div className="p-6"><EmptyState label="No saved analysis for this drawing" /></div>
      ) : page ? (
        <AnalysisPageView
          analysis={analysis as DrawingAnalysis}
          page={page}
          pageIndex={pageIndex}
          onPageChange={setPageIndex}
          showText={showText}
          showDimensions={showDimensions}
          showGeometry={showGeometry}
          onShowText={setShowText}
          onShowDimensions={setShowDimensions}
          onShowGeometry={setShowGeometry}
          savingReviewId={savingReviewId}
          onReviewBlock={(input) => onReviewBlock({ drawingId: analysis.drawing_id, ...input })}
          isAddingManualBlock={isAddingManualBlock}
          manualAddError={manualAddError}
          manualSaveVersion={manualSaveVersion}
          onAddManualBlock={(input) => onAddManualBlock({ drawingId: analysis.drawing_id, ...input })}
        />
      ) : null}
    </section>
  );
}

function AnalysisPageView({
  analysis,
  page,
  pageIndex,
  onPageChange,
  showText,
  showDimensions,
  showGeometry,
  onShowText,
  onShowDimensions,
  onShowGeometry,
  savingReviewId,
  onReviewBlock,
  isAddingManualBlock,
  manualAddError,
  manualSaveVersion,
  onAddManualBlock
}: {
  analysis: DrawingAnalysis;
  page: AnalysisPage;
  pageIndex: number;
  onPageChange: (index: number) => void;
  showText: boolean;
  showDimensions: boolean;
  showGeometry: boolean;
  onShowText: (value: boolean) => void;
  onShowDimensions: (value: boolean) => void;
  onShowGeometry: (value: boolean) => void;
  savingReviewId?: string;
  isAddingManualBlock: boolean;
  manualAddError?: string;
  manualSaveVersion: number;
  onReviewBlock: (input: {
    pageNumber: number;
    blockId: string;
    reviewStatus: OCRReviewStatus;
    reviewedText?: string;
  }) => void;
  onAddManualBlock: (input: { pageNumber: number; text: string; polygon: [number, number][] }) => void;
}) {
  const [selectedBlockId, setSelectedBlockId] = useState<string | null>(null);
  const [confidenceFloor, setConfidenceFloor] = useState("0");
  const [reviewFilter, setReviewFilter] = useState<"all" | "pending" | "reviewed" | "rejected">("all");
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [zoomPercent, setZoomPercent] = useState(100);
  const [manualMode, setManualMode] = useState(false);
  const [dragStart, setDragStart] = useState<[number, number] | null>(null);
  const [manualSelection, setManualSelection] = useState<[number, number][] | null>(null);
  const [manualText, setManualText] = useState("");
  const blockRefs = useRef<Record<string, HTMLDivElement | null>>({});
  const drawingStageRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    setSelectedBlockId(null);
    setDrafts({});
  }, [page.id]);

  useEffect(() => {
    if (manualSaveVersion > 0) {
      setManualSelection(null);
      setManualText("");
      setManualMode(false);
    }
  }, [manualSaveVersion]);

  const imageUrl = assetUrl(page.processed_image_url);
  const dimensionBlockIds = new Set(page.dimension_candidates.map((item) => item.id.split("-dim-")[0]));
  const reviewedCount = page.ocr_blocks.filter((block) => block.review_status !== "pending").length;
  const visibleText = page.ocr_blocks.filter((block) =>
    ((showDimensions && dimensionBlockIds.has(block.id)) || (showText && !dimensionBlockIds.has(block.id)))
      || block.id === selectedBlockId
  );
  const visibleBlocks = page.ocr_blocks.filter((block) => {
    if (reviewFilter === "pending" && block.review_status !== "pending") return false;
    if (reviewFilter === "reviewed" && !["accepted", "corrected"].includes(block.review_status)) return false;
    if (reviewFilter === "rejected" && block.review_status !== "rejected") return false;
    return block.confidence >= Number(confidenceFloor);
  });

  function focusBlock(blockId: string) {
    setSelectedBlockId(blockId);
    setReviewFilter("all");
    requestAnimationFrame(() => blockRefs.current[blockId]?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }

  function drawingPoint(event: React.PointerEvent<HTMLDivElement>): [number, number] {
    const bounds = drawingStageRef.current?.getBoundingClientRect();
    if (!bounds) return [0, 0];
    return [
      Math.max(0, Math.min(page.image_width, ((event.clientX - bounds.left) / bounds.width) * page.image_width)),
      Math.max(0, Math.min(page.image_height, ((event.clientY - bounds.top) / bounds.height) * page.image_height))
    ];
  }

  function manualPolygon(start: [number, number], end: [number, number]): [number, number][] {
    const left = Math.min(start[0], end[0]);
    const top = Math.min(start[1], end[1]);
    const right = Math.max(start[0], end[0]);
    const bottom = Math.max(start[1], end[1]);
    return [[left, top], [right, top], [right, bottom], [left, bottom]];
  }

  function handlePointerDown(event: React.PointerEvent<HTMLDivElement>) {
    if (!manualMode || isAddingManualBlock || event.button !== 0) return;
    event.preventDefault();
    event.currentTarget.setPointerCapture(event.pointerId);
    const point = drawingPoint(event);
    setDragStart(point);
    setManualSelection(manualPolygon(point, point));
  }

  function handlePointerMove(event: React.PointerEvent<HTMLDivElement>) {
    if (!manualMode || isAddingManualBlock || !dragStart) return;
    setManualSelection(manualPolygon(dragStart, drawingPoint(event)));
  }

  function handlePointerUp(event: React.PointerEvent<HTMLDivElement>) {
    if (!manualMode || isAddingManualBlock || !dragStart) return;
    const polygon = manualPolygon(dragStart, drawingPoint(event));
    setDragStart(null);
    if (polygon[1][0] - polygon[0][0] < 4 || polygon[2][1] - polygon[1][1] < 4) {
      setManualSelection(null);
      return;
    }
    setManualSelection(polygon);
  }

  function downloadJson() {
    const blob = new Blob([JSON.stringify(analysis, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `drawing-analysis-${analysis.drawing_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-600">
          <span className="inline-flex items-center gap-1.5"><TextSearch size={14} />{page.ocr_blocks.length} text regions</span>
          <span className="inline-flex items-center gap-1.5"><Ruler size={14} />{page.dimension_candidates.length} candidates</span>
          <span className="inline-flex items-center gap-1.5"><Shapes size={14} />{page.geometry_primitives.length} primitives</span>
          <span className="text-slate-500">{reviewedCount}/{page.ocr_blocks.length} reviewed</span>
        </div>
        <div className="flex items-center gap-2">
          {analysis.pages.length > 1 && <>
            <button type="button" disabled={pageIndex === 0} onClick={() => onPageChange(pageIndex - 1)} className="inline-flex h-8 w-8 items-center justify-center rounded border border-line disabled:opacity-40" title="Previous page" aria-label="Previous page"><ChevronLeft size={16} /></button>
            <span className="text-xs tabular-nums text-slate-600">{pageIndex + 1} / {analysis.pages.length}</span>
            <button type="button" disabled={pageIndex === analysis.pages.length - 1} onClick={() => onPageChange(pageIndex + 1)} className="inline-flex h-8 w-8 items-center justify-center rounded border border-line disabled:opacity-40" title="Next page" aria-label="Next page"><ChevronRight size={16} /></button>
          </>}
          <button type="button" onClick={downloadJson} className="inline-flex h-8 items-center gap-2 rounded border border-line px-2.5 text-xs font-medium hover:border-accent hover:text-accent" title="Download analysis JSON"><Download size={14} />JSON</button>
        </div>
      </div>
      <div className="grid min-w-0 lg:grid-cols-[minmax(0,1.5fr)_minmax(340px,0.85fr)]">
        <div className="min-w-0 border-b border-line p-3 sm:p-4 lg:border-b-0 lg:border-r">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-x-4 gap-y-2 text-xs">
              <OverlayToggle label="Text" checked={showText} onChange={onShowText} color="#2459a8" />
              <OverlayToggle label="Dimensions" checked={showDimensions} onChange={onShowDimensions} color="#b26a00" />
              <OverlayToggle label="Geometry" checked={showGeometry} onChange={onShowGeometry} color="#16805d" />
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" aria-pressed={manualMode} disabled={isAddingManualBlock} onClick={() => { setManualMode((value) => !value); setDragStart(null); setManualSelection(null); setManualText(""); }} className={`inline-flex h-8 items-center gap-1.5 rounded border px-2.5 text-xs font-medium disabled:opacity-50 ${manualMode ? "border-[#2459a8] bg-[#e9f0fb] text-[#2459a8]" : "border-line text-slate-700 hover:border-slate-500"}`}>
                <TextSearch size={14} />Add missed text
              </button>
              <label className="flex items-center gap-2 text-[11px] text-slate-500">
                <span>Zoom</span>
                <input aria-label="Drawing zoom" type="range" min="50" max="200" step="10" value={zoomPercent} onChange={(event) => setZoomPercent(Number(event.target.value))} className="w-20 accent-[#2459a8]" />
                <span className="w-9 text-right tabular-nums">{zoomPercent}%</span>
              </label>
            </div>
          </div>
          <div className="max-h-[72vh] w-full overflow-auto bg-[#e9edf1]">
            <div ref={drawingStageRef} onPointerDown={handlePointerDown} onPointerMove={handlePointerMove} onPointerUp={handlePointerUp} onPointerCancel={() => { setDragStart(null); setManualSelection(null); }} className={`relative select-none ${manualMode ? "cursor-crosshair touch-none" : ""}`} style={{ width: `${zoomPercent}%`, aspectRatio: `${page.image_width} / ${page.image_height}` }}>
            {imageUrl && <img src={imageUrl} alt={`Processed page ${page.page_number}`} className="absolute inset-0 h-full w-full object-fill" />}
            <svg className="absolute inset-0 h-full w-full" viewBox={`0 0 ${page.image_width} ${page.image_height}`} role="img" aria-label="Detected text and geometry overlay" preserveAspectRatio="none">
              {showGeometry && page.geometry_primitives.map((primitive) => primitive.kind === "line" ? (
                <line key={primitive.id} x1={primitive.points[0]?.[0]} y1={primitive.points[0]?.[1]} x2={primitive.points[1]?.[0]} y2={primitive.points[1]?.[1]} stroke="#059669" strokeWidth={Math.max(3, page.image_width / 1000)} vectorEffect="non-scaling-stroke" opacity="0.72" />
              ) : primitive.center && primitive.radius ? (
                <circle key={primitive.id} cx={primitive.center[0]} cy={primitive.center[1]} r={primitive.radius} fill="none" stroke="#059669" strokeWidth={Math.max(3, page.image_width / 1000)} vectorEffect="non-scaling-stroke" opacity="0.72" />
              ) : null)}
              {visibleText.map((block) => {
                const isDimension = dimensionBlockIds.has(block.id);
                const selected = block.id === selectedBlockId;
                const rejected = block.review_status === "rejected";
                return <polygon key={block.id} points={block.polygon.map((point) => point.join(",")).join(" ")} fill={selected ? "rgba(190,45,35,0.18)" : rejected ? "rgba(100,100,100,0.06)" : isDimension ? "rgba(217,119,6,0.12)" : "rgba(8,145,178,0.10)"} stroke={selected ? "#b42318" : rejected ? "#7b8188" : isDimension ? "#b26a00" : "#2459a8"} strokeWidth={selected ? Math.max(5, page.image_width / 700) : Math.max(3, page.image_width / 1000)} strokeDasharray={rejected ? "8 6" : undefined} vectorEffect="non-scaling-stroke"><title>{block.reviewed_text ?? block.text} · {Math.round(block.confidence * 100)}% · {block.review_status}</title></polygon>;
              })}
              {manualSelection && <polygon points={manualSelection.map((point) => point.join(",")).join(" ")} fill="rgba(36,89,168,0.12)" stroke="#2459a8" strokeWidth={Math.max(4, page.image_width / 900)} strokeDasharray="10 6" vectorEffect="non-scaling-stroke" />}
            </svg>
            </div>
          </div>
          {manualMode && manualSelection && !dragStart && (
            <form className="mt-3 flex flex-col gap-2 border-y border-line py-3 sm:flex-row" onSubmit={(event) => { event.preventDefault(); if (!manualText.trim() || isAddingManualBlock) return; onAddManualBlock({ pageNumber: page.page_number, text: manualText.trim(), polygon: manualSelection }); }}>
              <input autoFocus type="text" maxLength={500} value={manualText} onChange={(event) => setManualText(event.target.value)} placeholder="Enter the callout text" aria-label="Text for missed drawing callout" className="h-9 min-w-0 flex-1 rounded border border-line bg-white px-2.5 text-sm outline-none focus:border-[#2459a8]" />
              <button type="submit" disabled={!manualText.trim() || isAddingManualBlock} className="inline-flex h-9 items-center justify-center gap-2 rounded bg-accent px-3 text-xs font-medium text-white hover:bg-[#004e8c] disabled:opacity-50">{isAddingManualBlock ? <LoaderCircle size={14} className="animate-spin" /> : <Check size={14} />}Add region</button>
              <button type="button" disabled={isAddingManualBlock} onClick={() => { setManualSelection(null); setManualText(""); }} className="h-9 rounded border border-line px-3 text-xs font-medium text-slate-600 hover:border-slate-500 disabled:opacity-50">Cancel</button>
              {manualAddError && <p role="alert" className="basis-full text-xs text-red-700">{manualAddError}</p>}
            </form>
          )}
          <p className="mt-2 text-[11px] text-slate-500">{page.image_width} × {page.image_height}px · {page.pipeline_version}</p>
        </div>
        <div className="grid min-w-0 content-start gap-5 p-4">
          <div>
            <div className="mb-2 flex items-center justify-between gap-2"><h3 className="text-sm font-semibold">Dimension candidates</h3><span title="OCR model score, not a probability that a parsed dimension is correct" className="text-xs text-slate-500">OCR score</span></div>
            <div className="max-h-56 overflow-auto border-y border-line">
              {page.dimension_candidates.length === 0 ? <p className="p-3 text-xs text-slate-500">No dimension candidates detected.</p> : page.dimension_candidates.map((item) => {
                const blockId = item.id.split("-dim-")[0];
                const source = page.ocr_blocks.find((block) => block.id === blockId)?.source ?? "model";
                return <button key={item.id} type="button" aria-pressed={selectedBlockId === blockId} onClick={() => focusBlock(blockId)} className={`grid w-full grid-cols-[minmax(0,1fr)_auto] items-center gap-3 border-b border-line px-2 py-2 text-left last:border-b-0 hover:bg-[#f2f4f6] ${selectedBlockId === blockId ? "bg-[#f2f4f6]" : ""}`}>
                  <div className="min-w-0">
                    <p className="break-words text-sm font-medium tabular-nums">{item.value}</p>
                    <p className="mt-0.5 truncate text-xs text-slate-600" title={item.raw_text}>
                      <span className="capitalize">{item.kind.replace(/_/g, " ")}</span>{item.unit ? ` · ${item.unit}` : " · Unit unknown"}
                      {item.raw_text !== item.value && ` · ${item.raw_text}`}
                    </p>
                  </div>
                  <span title={source === "manual" ? "Entered and verified by a reviewer" : "OCR model score"} className="text-xs tabular-nums text-slate-600">{source === "manual" ? "Manual" : `${Math.round(item.confidence * 100)}%`}</span>
                </button>;
              })}
            </div>
          </div>
          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">OCR review</h3>
              <span className="text-xs text-slate-500">{reviewedCount} of {page.ocr_blocks.length} reviewed</span>
            </div>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <select aria-label="Filter OCR review status" value={reviewFilter} onChange={(event) => setReviewFilter(event.target.value as typeof reviewFilter)} className="h-8 rounded border border-line bg-white px-2 text-xs outline-none focus:border-[#2459a8]">
                <option value="all">All regions</option><option value="pending">Needs review</option><option value="reviewed">Verified or corrected</option><option value="rejected">Rejected</option>
              </select>
              <select aria-label="Minimum OCR score" value={confidenceFloor} onChange={(event) => setConfidenceFloor(event.target.value)} className="h-8 rounded border border-line bg-white px-2 text-xs outline-none focus:border-[#2459a8]">
                <option value="0">Any OCR score</option><option value="0.5">50%+</option><option value="0.7">70%+</option><option value="0.85">85%+</option>
              </select>
              <span className="ml-auto text-[11px] tabular-nums text-slate-500">{visibleBlocks.length} shown</span>
            </div>
            <div className="max-h-[440px] overflow-auto border-y border-line">
              {visibleBlocks.length === 0 ? <p className="p-3 text-xs text-slate-500">No OCR regions match these filters.</p> : visibleBlocks.map((block) => (
                <OCRReviewRow
                  key={block.id}
                  block={block}
                  draft={drafts[block.id] ?? block.reviewed_text ?? block.text}
                  isSelected={selectedBlockId === block.id}
                  isSaving={savingReviewId === `${page.page_number}:${block.id}`}
                  onFocus={() => focusBlock(block.id)}
                  onDraft={(text) => setDrafts((current) => ({ ...current, [block.id]: text }))}
                  onReview={(reviewStatus, reviewedText) => onReviewBlock({ pageNumber: page.page_number, blockId: block.id, reviewStatus, reviewedText })}
                  refCallback={(element) => { blockRefs.current[block.id] = element; }}
                />
              ))}
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

function OverlayToggle({ label, checked, onChange, color }: { label: string; checked: boolean; onChange: (value: boolean) => void; color: string }) {
  return <label className="inline-flex cursor-pointer items-center gap-1.5 text-slate-700"><input type="checkbox" checked={checked} onChange={(event) => onChange(event.target.checked)} style={{ accentColor: color }} className="h-3.5 w-3.5" />{label}</label>;
}

function OCRReviewRow({
  block,
  draft,
  isSelected,
  isSaving,
  onFocus,
  onDraft,
  onReview,
  refCallback
}: {
  block: AnalysisPage["ocr_blocks"][number];
  draft: string;
  isSelected: boolean;
  isSaving: boolean;
  onFocus: () => void;
  onDraft: (text: string) => void;
  onReview: (status: OCRReviewStatus, reviewedText?: string) => void;
  refCallback: (element: HTMLDivElement | null) => void;
}) {
  const previousText = block.reviewed_text ?? block.text;
  const changed = draft.trim() !== previousText.trim();
  const rejected = block.review_status === "rejected";
  const alreadyReviewed = ["accepted", "corrected"].includes(block.review_status) && !changed;

  return (
    <div ref={refCallback} className={`border-b border-line px-2.5 py-2.5 last:border-b-0 ${isSelected ? "bg-[#f2f4f6]" : ""}`}>
      <div className="mb-1.5 flex items-center justify-between gap-2">
        <button type="button" onClick={onFocus} className="min-w-0 truncate text-left text-[11px] text-slate-500 hover:text-ink" title="Highlight this region on the drawing">
          {block.source === "manual" ? "Manual · verified" : block.review_status === "pending" ? "Needs review" : block.review_status === "accepted" ? "Verified" : block.review_status === "corrected" ? "Corrected" : "Rejected"}
          {block.source === "model" && <span className="ml-2 tabular-nums">{Math.round(block.confidence * 100)}% OCR score</span>}
        </button>
        <button type="button" onClick={onFocus} aria-label="Highlight OCR region on drawing" title="Highlight on drawing" className="shrink-0 text-[11px] tabular-nums text-slate-500 hover:text-ink">{block.id}</button>
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-2">
        <input
          type="text"
          value={draft}
          maxLength={500}
          aria-label={`Reviewed text for ${block.text}`}
          onFocus={onFocus}
          onChange={(event) => onDraft(event.target.value)}
          className={`h-9 min-w-0 rounded border bg-white px-2 text-sm outline-none focus:border-[#2459a8] focus:ring-2 focus:ring-[#dbe5f4] ${rejected ? "text-slate-400 line-through" : "border-line text-ink"}`}
        />
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => onReview(changed ? "corrected" : "accepted", changed ? draft.trim() : undefined)}
            disabled={isSaving || (!changed && alreadyReviewed) || !draft.trim()}
            aria-label={changed ? "Save corrected OCR text" : alreadyReviewed ? "Reviewed text saved" : "Verify OCR text"}
            title={changed ? "Save correction" : alreadyReviewed ? "Reviewed text saved" : "Verify text"}
            className="inline-flex h-8 w-8 items-center justify-center rounded border border-line text-emerald-800 hover:bg-emerald-50 disabled:cursor-default disabled:opacity-50"
          >
            {isSaving ? <LoaderCircle size={14} className="animate-spin" /> : changed ? <Check size={15} /> : <CheckCircle2 size={15} />}
          </button>
          <button
            type="button"
            onClick={() => onReview(rejected ? "accepted" : "rejected")}
            disabled={isSaving}
            aria-label={rejected ? "Restore OCR region" : "Reject false OCR region"}
            title={rejected ? "Restore region" : "Reject false detection"}
            className="inline-flex h-8 w-8 items-center justify-center rounded border border-line text-slate-500 hover:bg-slate-100 disabled:opacity-50"
          >
            {rejected ? <Check size={14} /> : <X size={14} />}
          </button>
        </div>
      </div>
    </div>
  );
}

function EmptyState({ label }: { label: string }) {
  return (
    <div className="flex min-h-32 items-center justify-center rounded-md border border-dashed border-line bg-panel p-6 text-sm text-slate-500">
      {label}
    </div>
  );
}
