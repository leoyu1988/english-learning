export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiRequest<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  const body = await response.json();

  if (!response.ok) {
    throw new ApiError(
      body.error?.code ?? "request_failed",
      body.error?.message ?? "操作失败，请重试。",
      response.status,
    );
  }

  return body as T;
}
