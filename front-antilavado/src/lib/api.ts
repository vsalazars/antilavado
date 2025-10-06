// src/lib/api.ts
const RAW = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
export const API_URL = RAW.replace(/\/$/, "");

export type HealthResponse = {
  status: string;
  timestamp: string;
  message: string;
};

export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_URL}/health`, {
    // Evita cachear el health en producción
    cache: "no-store",
  });
  if (!res.ok) {
    throw new Error(`Health request failed: ${res.status} ${res.statusText}`);
  }
  return res.json();
}
