// src/lib/http.ts
export async function apiFetch(input: string, init: RequestInit = {}) {
  // Siempre enviar cookies
  const res = await fetch(input, {
    ...init,
    credentials: "include",
    headers: {
      "Content-Type": "application/json",
      ...(init.headers || {}),
    },
  });
  return res;
}
