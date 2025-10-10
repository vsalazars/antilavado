// src/lib/api.ts
const RAW = process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000";
export const API_URL = RAW.replace(/\/$/, "");

/* ------------ Tipos compartidos ------------ */
export type UserRole = "administrador" | "cliente";
export type DocType = "norma" | "lineamiento" | "guia" | "manual" | "procedimiento";

export type HealthResponse = {
  status: string;
  timestamp: string;
  message: string;
};

/* === ASK (IA) === */
export type AskCitation = {
  chunk_id: number;
  doc_id: number;
  page: number;
  start_offset: number;
  end_offset: number;
  score: number;
  snippet: string;
  url?: string | null;
  note?: string | null;
  title?: string | null;          // <— NUEVO
  tipo?: DocType | string | null; // <— NUEVO
  nombre_archivo?: string | null; // <— NUEVO
};


export type AskApiResponse = {
  answer: string;
  citations: AskCitation[];
  usage?: Record<string, any>;
  debug?: Record<string, any>;
};

type AskParams = {
  qtext: string;
  k?: number; // default 8
  diversity_by_doc?: boolean; // default true
};

/**
 * Llama al backend vía proxy Next: /api/cliente/ask
 * Ventajas: mismo origen (sin CORS), reenvío de cookies, cache: no-store.
 */
export async function askCliente(params: AskParams): Promise<AskApiResponse> {
  const res = await fetch(`/api/cliente/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    credentials: "include",
    cache: "no-store",
    body: JSON.stringify({
      qtext: params.qtext,
      k: params.k ?? 8,
      diversity_by_doc: params.diversity_by_doc ?? true,
    }),
  });
  if (!res.ok) {
    const msg =
      res.status === 401 ? "No autenticado" :
      res.status === 403 ? "Scope insuficiente" :
      res.status === 404 ? "Ruta no encontrada (revisa el proxy /api/cliente/ask)" :
      `Error ${res.status}`;
    throw new Error(msg);
  }
  return res.json();
}

/* === Health directo al back (puede quedarse así) === */
export async function getHealth(): Promise<HealthResponse> {
  const res = await fetch(`${API_URL}/health`, { cache: "no-store" });
  if (!res.ok) {
    throw new Error(`Health request failed: ${res.status} ${res.statusText}`);
  }
  return res.json();
}
