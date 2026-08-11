/**
 * API client.
 *
 * Auth rides on httpOnly cookies, so every request sends credentials and
 * mutations carry the double-submit CSRF token read from the readable cookie.
 * A 401 triggers exactly one silent refresh before giving up, which keeps the
 * 15-minute access-token window invisible to the user.
 */

import type { ApiErrorBody } from './types';

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';
const PREFIX = '/api/v1';
const CSRF_COOKIE = 'ad_csrf';
const CSRF_HEADER = 'X-CSRF-Token';

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details?: Record<string, unknown>,
  ) {
    super(message);
    this.name = 'ApiError';
  }

  /** Field-level messages, when the server rejected a form. */
  get fieldErrors(): Record<string, string> {
    if (this.code !== 'validation_error' || !this.details) return {};
    return this.details as Record<string, string>;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === 'undefined') return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

interface RequestOptions extends Omit<RequestInit, 'body'> {
  body?: unknown;
  query?: Record<string, unknown>;
  /** Internal: prevents an infinite refresh loop. */
  _retried?: boolean;
}

function buildUrl(path: string, query?: Record<string, unknown>): string {
  const url = new URL(`${API_URL}${PREFIX}${path}`);
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue;
      if (Array.isArray(value)) {
        value.forEach((entry) => url.searchParams.append(key, String(entry)));
      } else {
        url.searchParams.set(key, String(value));
      }
    }
  }
  return url.toString();
}

async function refreshSession(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}${PREFIX}/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
    });
    return response.ok;
  } catch {
    return false;
  }
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, query, headers, _retried, ...rest } = options;
  const method = (rest.method ?? 'GET').toUpperCase();

  const finalHeaders: Record<string, string> = {
    Accept: 'application/json',
    ...((headers as Record<string, string>) ?? {}),
  };

  if (body !== undefined && !(body instanceof FormData)) {
    finalHeaders['Content-Type'] = 'application/json';
  }

  if (['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
    const csrf = readCookie(CSRF_COOKIE);
    if (csrf) finalHeaders[CSRF_HEADER] = csrf;
  }

  const response = await fetch(buildUrl(path, query), {
    ...rest,
    method,
    credentials: 'include',
    headers: finalHeaders,
    body:
      body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
  });

  // One transparent refresh attempt, then surface the error.
  if (response.status === 401 && !_retried && !path.startsWith('/auth/')) {
    if (await refreshSession()) {
      return request<T>(path, { ...options, _retried: true });
    }
  }

  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get('content-type') ?? '';
  const isJson = contentType.includes('application/json');
  const payload = isJson ? await response.json().catch(() => null) : await response.text();

  if (!response.ok) {
    const errorBody = payload as ApiErrorBody | null;
    throw new ApiError(
      response.status,
      errorBody?.error?.code ?? `http_${response.status}`,
      errorBody?.error?.message ?? 'Se ha producido un error inesperado.',
      errorBody?.error?.details,
    );
  }

  return payload as T;
}

export const api = {
  get: <T>(path: string, query?: Record<string, unknown>) => request<T>(path, { query }),
  post: <T>(path: string, body?: unknown, query?: Record<string, unknown>) =>
    request<T>(path, { method: 'POST', body, query }),
  patch: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PATCH', body }),
  put: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PUT', body }),
  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
};

/** SWR fetcher: accepts either a path or a [path, query] tuple. */
export const fetcher = <T>(key: string | [string, Record<string, unknown>]): Promise<T> =>
  Array.isArray(key) ? api.get<T>(key[0], key[1]) : api.get<T>(key);

/**
 * Server-side fetch for the marketing pages. Uses the internal service URL when
 * running inside the container network, and never forwards cookies.
 */
export async function serverFetch<T>(
  path: string,
  init?: RequestInit & { revalidate?: number },
): Promise<T | null> {
  const base = process.env.INTERNAL_API_URL ?? API_URL;
  try {
    const response = await fetch(`${base}${PREFIX}${path}`, {
      ...init,
      next: { revalidate: init?.revalidate ?? 300 },
    });
    if (!response.ok) return null;
    return (await response.json()) as T;
  } catch {
    // The site must still render if the API is briefly unavailable.
    return null;
  }
}

/** Absolute URL for an endpoint that streams a file (export, certificate). */
export function downloadUrl(path: string, query?: Record<string, unknown>): string {
  return buildUrl(path, query);
}

/** Upload a file: presign, PUT to storage, return the stored key. */
export async function uploadFile(file: File, scope: string): Promise<string> {
  const presigned = await api.post<{
    upload_url: string;
    file_key: string;
    method: string;
  }>('/uploads/presign', {
    filename: file.name,
    content_type: file.type || 'application/octet-stream',
    size_bytes: file.size,
    scope,
  });

  const target = presigned.upload_url.startsWith('http')
    ? presigned.upload_url
    : `${API_URL}${presigned.upload_url}`;

  const response = await fetch(target, {
    method: presigned.method || 'PUT',
    body: file,
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
    credentials: presigned.upload_url.startsWith('http') ? 'omit' : 'include',
  });

  if (!response.ok) {
    throw new ApiError(response.status, 'upload_failed', 'No se ha podido subir el archivo.');
  }
  return presigned.file_key;
}
