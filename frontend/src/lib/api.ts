import type {
  Drawing,
  DrawingListResponse,
  DrawingAnalysis,
  OCRReviewStatus,
  PreprocessingRunResponse
} from "../types/drawing";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  `${window.location.protocol}//${window.location.hostname}:8000`;

export function assetUrl(path: string | null): string | null {
  if (!path) {
    return null;
  }
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE_URL}${path}`;
}

export async function listDrawings(): Promise<Drawing[]> {
  const response = await fetch(`${API_BASE_URL}/api/v1/uploads`);
  if (!response.ok) {
    throw new Error("Could not load uploads.");
  }
  const data = (await response.json()) as DrawingListResponse;
  return data.items;
}

export function uploadDrawing(
  file: File,
  onProgress: (progress: number) => void
): Promise<Drawing> {
  const formData = new FormData();
  formData.append("file", file);

  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest();
    request.open("POST", `${API_BASE_URL}/api/v1/uploads`);
    request.responseType = "json";

    request.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        onProgress(Math.round((event.loaded / event.total) * 100));
      }
    };

    request.onload = () => {
      const body = request.response;
      if (request.status >= 200 && request.status < 300) {
        onProgress(100);
        resolve(body as Drawing);
        return;
      }
      const detail = typeof body?.detail === "string" ? body.detail : "Upload failed.";
      reject(new Error(detail));
    };

    request.onerror = () => reject(new Error("Network error during upload."));
    request.send(formData);
  });
}

export async function preprocessDrawing(drawingId: string): Promise<PreprocessingRunResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/drawings/${drawingId}/preprocessing`, {
    method: "POST"
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? "Could not preprocess drawing.");
  }
  return (await response.json()) as PreprocessingRunResponse;
}

export async function analyzeDrawing(drawingId: string): Promise<DrawingAnalysis> {
  const response = await fetch(`${API_BASE_URL}/api/v1/drawings/${drawingId}/analysis`, {
    method: "POST"
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? "Could not analyze drawing.");
  }
  return (await response.json()) as DrawingAnalysis;
}

export async function getDrawingAnalysis(drawingId: string): Promise<DrawingAnalysis> {
  const response = await fetch(`${API_BASE_URL}/api/v1/drawings/${drawingId}/analysis`);
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? "Could not load drawing analysis.");
  }
  return (await response.json()) as DrawingAnalysis;
}

export async function reviewOCRBlock(input: {
  drawingId: string;
  pageNumber: number;
  blockId: string;
  reviewStatus: OCRReviewStatus;
  reviewedText?: string;
}): Promise<DrawingAnalysis> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/drawings/${input.drawingId}/analysis/pages/${input.pageNumber}/ocr/${input.blockId}`,
    {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        review_status: input.reviewStatus,
        reviewed_text: input.reviewStatus === "corrected" ? input.reviewedText : null
      })
    }
  );
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? "Could not save OCR review.");
  }
  return (await response.json()) as DrawingAnalysis;
}

export async function addManualOCRBlock(input: {
  drawingId: string;
  pageNumber: number;
  text: string;
  polygon: [number, number][];
}): Promise<DrawingAnalysis> {
  const response = await fetch(
    `${API_BASE_URL}/api/v1/drawings/${input.drawingId}/analysis/pages/${input.pageNumber}/ocr`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: input.text, polygon: input.polygon })
    }
  );
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: string } | null;
    throw new Error(body?.detail ?? "Could not add the manual OCR region.");
  }
  return (await response.json()) as DrawingAnalysis;
}
