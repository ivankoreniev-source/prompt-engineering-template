import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function getApiErrorMessage(err: unknown, fallback: string): string {
  if (typeof err === "object" && err !== null && "data" in err) {
    const data = (err as { data?: unknown }).data;
    if (typeof data === "object" && data !== null && "detail" in data) {
      const detail = (data as { detail?: unknown }).detail;
      if (typeof detail === "string" && detail.trim()) {
        return detail;
      }
      if (Array.isArray(detail) && detail.length > 0) {
        const messages = detail
          .map((item) => {
            if (typeof item === "string") return item;
            if (typeof item === "object" && item !== null && "msg" in item) {
              const msg = String((item as { msg: unknown }).msg);
              const loc = Array.isArray((item as { loc?: unknown }).loc)
                ? (item as { loc: unknown[] }).loc
                    .filter((part) => part !== "body")
                    .join(".")
                : "";
              return loc ? `${loc}: ${msg}` : msg;
            }
            return null;
          })
          .filter((m): m is string => Boolean(m));
        if (messages.length > 0) {
          return messages.join("; ");
        }
      }
    }
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}
