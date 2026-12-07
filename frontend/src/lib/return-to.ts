import { isMemberPath } from "./feature-registry";

// Redirect destinations are untrusted input, even when supplied by our own form.
export function safeReturnTo(value: string | null | undefined): string {
  if (!value || value.length > 1024 || /[\\\u0000-\u001f\u007f]/.test(value)) return "/dashboard";
  try {
    const url = new URL(value, "https://buildgen.invalid");
    if (url.origin !== "https://buildgen.invalid" || url.pathname.includes("%") || !isMemberPath(url.pathname)) {
      return "/dashboard";
    }
    return url.pathname + url.search;
  } catch {
    return "/dashboard";
  }
}
