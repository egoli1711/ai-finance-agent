import type { ApiErrorDetail, ApiErrorResponse } from "@ai-finance/shared-contracts";

const DEFAULT_ERROR_MESSAGE = "İşlem sırasında beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.";

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId: string | null;
  readonly details: ApiErrorDetail[];

  constructor(options: {
    status: number;
    code: string;
    message: string;
    requestId?: string | null;
    details?: ApiErrorDetail[];
  }) {
    super(options.message);
    this.name = "ApiClientError";
    this.status = options.status;
    this.code = options.code;
    this.requestId = options.requestId ?? null;
    this.details = options.details ?? [];
  }
}

function assertRelativeBffPath(path: string): void {
  if (!path.startsWith("/api/v1/") || path.startsWith("//") || path.includes("://")) {
    throw new Error("İstemci API çağrıları yalnızca göreli /api/v1/ BFF rotasına yapılabilir.");
  }
}

async function parseErrorResponse(response: Response): Promise<ApiClientError> {
  try {
    const body = (await response.json()) as Partial<ApiErrorResponse>;
    if (body && typeof body === "object" && body.error && typeof body.error.message === "string") {
      return new ApiClientError({
        status: response.status,
        code: body.error.code ?? `HTTP_${response.status}`,
        message: body.error.message,
        requestId: body.error.request_id ?? null,
        details: Array.isArray(body.error.details) ? body.error.details : [],
      });
    }
  } catch {
    // Non-JSON error response; fall back to status-based Turkish message.
  }

  if (response.status === 401) {
    return new ApiClientError({
      status: 401,
      code: "UNAUTHORIZED",
      message: "Oturumunuzun süresi dolmuş görünüyor. Lütfen tekrar giriş yapın.",
    });
  }

  if (response.status === 503) {
    return new ApiClientError({
      status: 503,
      code: "BACKEND_UNAVAILABLE",
      message: "Arka plan analiz servisine şu an ulaşılamıyor. Lütfen servisin çalıştığından emin olun.",
    });
  }

  return new ApiClientError({
    status: response.status,
    code: `HTTP_${response.status}`,
    message: DEFAULT_ERROR_MESSAGE,
  });
}

/**
 * Typed frontend API client that strictly calls the same-origin Next.js BFF
 * (`/api/v1/...`). Never calls FastAPI or LLM providers directly from the browser.
 */
export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  assertRelativeBffPath(path);

  const headers = new Headers(init?.headers);
  if (init?.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (!headers.has("Accept")) {
    headers.set("Accept", "application/json");
  }

  const response = await fetch(path, {
    ...init,
    headers,
    cache: "no-store",
    credentials: "same-origin",
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

function extractFilename(contentDisposition: string | null): string | null {
  if (!contentDisposition) {
    return null;
  }

  const utf8Match = /filename\*=UTF-8''([^;]+)/i.exec(contentDisposition);
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim());
    } catch {
      return utf8Match[1].trim();
    }
  }

  const basicMatch = /filename="([^"]+)"/i.exec(contentDisposition);
  if (basicMatch?.[1]) {
    return basicMatch[1].trim();
  }

  const unquotedMatch = /filename=([^;]+)/i.exec(contentDisposition);
  return unquotedMatch?.[1]?.trim() ?? null;
}

/**
 * Downloads binary/JSON files (e.g. PDF reports or account export JSON) via the
 * authenticated same-origin BFF proxy.
 */
export async function apiDownloadBlob(
  path: string,
  init?: RequestInit,
): Promise<{ blob: Blob; filename: string | null }> {
  assertRelativeBffPath(path);

  const response = await fetch(path, {
    ...init,
    cache: "no-store",
    credentials: "same-origin",
  });

  if (!response.ok) {
    throw await parseErrorResponse(response);
  }

  const blob = await response.blob();
  const filename = extractFilename(response.headers.get("content-disposition"));
  return { blob, filename };
}

/**
 * Triggers a client-side file download from a Blob and cleans up the object URL.
 */
export function triggerBrowserDownload(blob: Blob, filename: string): void {
  const safeName = filename.replace(/[<>:"/\\|?*\u0000-\u001F]/g, "_").trim() || "indirilen-dosya";
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = safeName;
  anchor.rel = "noopener";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => {
    URL.revokeObjectURL(url);
  }, 1000);
}
