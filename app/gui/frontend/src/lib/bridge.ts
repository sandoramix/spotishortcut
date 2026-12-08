// Transport to the Python side (app/gui/api.py Bridge). The typed client
// built on it, `api`, is generated: see api.gen.ts.
import type { Message } from "./api.gen";

type Response = { ok: true; value: unknown } | { ok: false; error: Message };

declare global {
  interface Window {
    pywebview?: { api: { call(method: string, args: unknown[]): Promise<Response> } };
  }
}

/** A failed call: `message` is translatable (see i18n `tm`). */
export class ApiError extends Error {
  constructor(readonly payload: Message) {
    super(payload.code);
    this.name = "ApiError";
  }
}

// pywebview injects the bridge after the page loads and fires "pywebviewready".
const ready = new Promise<NonNullable<Window["pywebview"]>["api"]>((resolve) => {
  if (window.pywebview?.api) resolve(window.pywebview.api);
  else window.addEventListener("pywebviewready", () => resolve(window.pywebview!.api), { once: true });
});

export async function call<T>(method: string, args: unknown[]): Promise<T> {
  const res = await (await ready).call(method, args);
  if (!res.ok) throw new ApiError(res.error);
  return res.value as T;
}
