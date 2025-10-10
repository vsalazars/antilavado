// src/app/cliente/dashboard/page.tsx
"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Switch } from "@/components/ui/switch";

import {
  ChevronDown,
  ChevronRight,
  FileText,
  Folder,
  FileType,
  Search,
  X,
  Highlighter,
  CalendarDays,
} from "lucide-react";

import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";

import { askCliente, type AskApiResponse, type AskCitation as AskCitationBase } from "@/lib/api";

/* -------------------- Tipos -------------------- */
type UserRole = "administrador" | "cliente";
type User = { id: number; nombre: string; apellidos: string; correo: string; rol: UserRole };
type DocType = "norma" | "lineamiento" | "guia" | "manual" | "procedimiento";
type MetaPdf = {
  title?: string | null; author?: string | null; subject?: string | null; keywords?: string | null;
  creator?: string | null; producer?: string | null; creation_date?: string | null; mod_date?: string | null;
  raw?: Record<string, any>;
} | null;
type Documento = {
  id: number; tipo: DocType; titulo: string; descripcion?: string | null; nombre_archivo: string;
  ruta_relativa: string; mime_type: string; size_bytes: number; sha256: string; subido_por: number;
  created_at: string; updated_at: string; num_paginas?: number | null; meta_pdf?: MetaPdf;
};
type SearchResult = {
  doc_id: number; chunk_id: number; pagina: number; titulo: string; tipo: DocType;
  nombre_archivo: string; ruta_relativa: string; size_bytes: number; num_paginas: number | null;
  score: number | null; snippet: string; page_text?: string; // opcional si el backend lo envía
};
type Facet = { tipo: DocType; c: number };
type Engine = "web" | "phrase" | "prox" | "trgm" | "hybrid";
type SearchResponse = {
  query: string; engine: Engine; count: number; results: SearchResult[]; facets?: Facet[];
};

// Extiende el tipo de cita del back para poder mostrar nombre del documento si viene/lo derivamos
type AskCitation = AskCitationBase & {
  title?: string | null;
  tipo?: DocType | null;
  nombre_archivo?: string | null;
};

const DOC_TYPES: DocType[] = ["norma", "lineamiento", "guia", "manual", "procedimiento"];

/* -------------------- Helpers -------------------- */
function humanSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(2)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}
function escapeHtml(s: string) {
  return s
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
function highlightClient(text: string, term: string) {
  if (!text || !term.trim()) return escapeHtml(text);
  try {
    const pattern = term.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+");
    const re = new RegExp(`(${pattern})`, "gi");
    return escapeHtml(text).replace(re, "<mark>$1</mark>");
  } catch {
    return escapeHtml(text);
  }
}

/** Construye URL absoluta al PDF con fragmento #page=N (visor nativo) */
function buildNativePdfUrl(filePath: string, page?: number, zoom?: string) {
  const origin = typeof window !== "undefined" ? window.location.origin : "";
  const absoluteFile = new URL(filePath, origin).toString();
  const hash = new URLSearchParams();
  if (page && page > 0) hash.set("page", String(page));
  if (zoom) hash.set("zoom", zoom);
  const h = hash.toString();
  return h ? `${absoluteFile}#${h}` : absoluteFile;
}

/* --- Resaltado inteligente (acentos + stopwords + multi-término) para Búsqueda --- */
const ES_STOPWORDS = new Set([
  "el","la","los","las","un","una","unos","unas","de","del","al","a","ante","bajo","cabe","con","contra",
  "desde","durante","en","entre","hacia","hasta","mediante","para","por","según","sin","so","sobre","tras",
  "y","o","u","ni","que","como","cual","cuál","cuales","cuáles","quien","quién","quienes","quiénes","cuyo",
  "cuyos","cuyas","cuando","cuándo","donde","dónde","qué","se","su","sus","mi","mis","tu","tus","le","les",
  "lo","nos","os","ya","no","sí","más","menos","muy","también","solo","sólo","esto","esta","este","estos",
  "estas","eso","esa","ese","esos","esas","aquel","aquella","aquellos","aquellas","al","del","me","te"
]);
function stripDiacritics(s: string) {
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}
function accentClass(ch: string) {
  const map: Record<string, string> = {
    a: "aáàäâãå",
    e: "eéèëê",
    i: "iíìïî",
    o: "oóòöôõ",
    u: "uúùüû",
    n: "nñ",
    c: "cç",
  };
  const lower = ch.toLowerCase();
  const set = map[lower];
  if (!set) return ch.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const cls = Array.from(new Set(set + set.toUpperCase())).join("");
  return `[${cls}]`;
}
function tokenToAccentRegex(token: string) {
  const safe = token.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  return safe.replace(/./g, (c) => accentClass(c));
}
function highlightSmart(text: string, query: string) {
  const raw = (query || "").toLowerCase();
  const tokens = (stripDiacritics(raw).match(/[a-z0-9áéíóúüñ]+/gi) || [])
    .filter((t) => t.length >= 3 && !ES_STOPWORDS.has(t));
  if (tokens.length === 0) return escapeHtml(text);
  const parts = tokens.map(tokenToAccentRegex);
  const re = new RegExp(`(${parts.join("|")})`, "gi");
  const safeHtml = escapeHtml(text);
  return safeHtml.replace(re, "<mark>$1</mark>");
}

/* -------------------- Página -------------------- */
export default function ClienteDashboardPage() {
  const router = useRouter();

  // Auth
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);

  // Documentos
  const [docs, setDocs] = useState<Documento[]>([]);
  const [docsLoading, setDocsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Árbol
  const [expanded, setExpanded] = useState<Record<DocType, boolean>>({
    norma: true, lineamiento: true, guia: true, manual: true, procedimiento: true,
  });
  const [selectedDoc, setSelectedDoc] = useState<Documento | null>(null);
  const [selectedPage, setSelectedPage] = useState<number | null>(null);

  // Búsqueda avanzada
  const [q, setQ] = useState("");
  const [searchQ, setSearchQ] = useState("");
  const [engine, setEngine] = useState<Engine>("hybrid");
  const [filterTipo, setFilterTipo] = useState<DocType | null>(null);
  const [searchBusy, setSearchBusy] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [searchData, setSearchData] = useState<SearchResponse | null>(null);

  // PDF (Sheet)
  const [pdfOpen, setPdfOpen] = useState(false);

  // “Ver página completa” (solo resultados de búsqueda)
  const [showFullPage, setShowFullPage] = useState(true);

  /* === Ask (IA) === */
  const [askQ, setAskQ] = useState("");
  const [askK, setAskK] = useState(8);
  const [askDiversity, setAskDiversity] = useState(true);
  const [askLoading, setAskLoading] = useState(false);
  const [askError, setAskError] = useState<string | null>(null);
  const [askAnswer, setAskAnswer] = useState<string | null>(null);
  const [askCitations, setAskCitations] = useState<AskCitation[] | null>(null);

  // Sesión
  useEffect(() => {
    fetch("/api/auth/me", { credentials: "include", cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null))
      .then((u: User | null) => {
        if (!u || u.rol !== "cliente") router.replace("/");
        else setUser(u);
      })
      .finally(() => setAuthLoading(false));
  }, [router]);

  // Documentos
  useEffect(() => {
    let cancel = false;
    (async () => {
      setDocsLoading(true);
      setErrorMsg(null);
      try {
        const all: Documento[] = [];
        for (const tipo of DOC_TYPES) {
          const res = await fetch(`/api/cliente/documentos?tipo=${tipo}`, {
            credentials: "include", cache: "no-store",
          });
          if (!res.ok) throw new Error(`Error (${res.status}) al listar ${tipo}`);
          const arr = (await res.json()) as Documento[];
          all.push(...arr);
        }
        if (!cancel) setDocs(all);
      } catch (e: any) {
        if (!cancel) setErrorMsg(e?.message || "No fue posible cargar documentos.");
      } finally {
        if (!cancel) setDocsLoading(false);
      }
    })();
    return () => { cancel = true; };
  }, []);

  // Índices y árbol filtrado
  const byId = useMemo(() => {
    const m = new Map<number, Documento>();
    for (const d of docs) m.set(d.id, d);
    return m;
  }, [docs]);

  const tree = useMemo(() => {
    const byType: Record<DocType, Documento[]> = { norma: [], lineamiento: [], guia: [], manual: [], procedimiento: [] };
    for (const d of docs) byType[d.tipo].push(d);
    for (const t of DOC_TYPES) byType[t].sort((a, b) => a.titulo.localeCompare(b.titulo));
    return byType;
  }, [docs]);

  const filteredTree = useMemo(() => {
    const qlc = q.trim().toLowerCase();
    if (!qlc) return tree;
    const r: Record<DocType, Documento[]> = { norma: [], lineamiento: [], guia: [], manual: [], procedimiento: [] };
    for (const t of DOC_TYPES) {
      r[t] = tree[t].filter(
        (d) =>
          d.titulo.toLowerCase().includes(qlc) ||
          (d.descripcion ?? "").toLowerCase().includes(qlc) ||
          d.nombre_archivo.toLowerCase().includes(qlc)
      );
    }
    return r;
  }, [q, tree]);

  // Construir URL de búsqueda (usa /cliente/buscar2)
  function buildSearchUrl(qs: string) {
    const p = new URLSearchParams({ q: qs, limit: "20", offset: "0", engine });
    if (filterTipo) p.set("tipo", filterTipo);
    if (showFullPage) p.set("full_page", "true");
    return `/api/cliente/buscar2?${p.toString()}`;
  }

  // Ejecutar búsqueda (debounce)
  useEffect(() => {
    const qs = searchQ.trim();
    setSearchError(null);
    if (!qs) { setSearchData(null); return; }
    let cancel = false;
    const t = setTimeout(async () => {
      setSearchBusy(true);
      try {
        const res = await fetch(buildSearchUrl(qs), { credentials: "include", cache: "no-store" });
        if (!res.ok) throw new Error(`Error de búsqueda (${res.status})`);
        const data = (await res.json()) as SearchResponse;
        if (!cancel) setSearchData(data);
      } catch (e: any) {
        if (!cancel) { setSearchError(e?.message || "No fue posible buscar."); setSearchData(null); }
      } finally {
        if (!cancel) setSearchBusy(false);
      }
    }, 300);
    return () => { cancel = true; clearTimeout(t); };
  }, [searchQ, engine, filterTipo, showFullPage]);

  // Abrir PDF
  function openPdfFromResult(r: SearchResult) {
    const d = byId.get(r.doc_id) || null;
    setSelectedDoc(d);
    setSelectedPage(r.pagina > 0 ? r.pagina : 1);
    setPdfOpen(true);
  }
  function openPdfFromTree(d: Documento) {
    setSelectedDoc(d);
    setSelectedPage(1);
    setPdfOpen(true);
  }
  function openPdfFromCitation(c: AskCitation) {
    const d = byId.get(c.doc_id) || null;
    if (!d) return;
    setSelectedDoc(d);
    setSelectedPage(c.page > 0 ? c.page : 1);
    setPdfOpen(true);
  }

  // Ask (IA)
  async function callAsk() {
    const q = askQ.trim();
    if (!q) {
      setAskError("Escribe una pregunta.");
      return;
    }
    setAskLoading(true);
    setAskError(null);
    setAskAnswer(null);
    setAskCitations(null);
    try {
      const data = await askCliente({ qtext: q, k: askK, diversity_by_doc: askDiversity });
      setAskAnswer(data.answer);
      setAskCitations((data.citations || []) as AskCitation[]);
    } catch (e: any) {
      setAskError(e?.message || "No fue posible obtener la respuesta.");
    } finally {
      setAskLoading(false);
    }
  }

  // Texto mostrado en el estado según motor simple
  const ENGINE_SIMPLE_LABEL = {
    hybrid: "Tipo Google",
    phrase: "Coincidencia exacta",
  } as const;

  return (
    <main className="mx-auto max-w-screen-2xl px-4 py-6 space-y-6">
      {/* Header */}
      <header className="flex items-center justify-between">
        <h1 className="text-xl sm:text-2xl font-semibold">Almacén de información en materia de antilavado de dinero</h1>
        <form action="/api/auth/logout" method="post">
          <button className="inline-flex items-center rounded-md border px-3 py-2 text-sm">Cerrar sesión</button>
        </form>
      </header>

      {authLoading ? (
        <div className="text-sm text-muted-foreground">Verificando sesión…</div>
      ) : !user ? (
        <div className="text-sm text-muted-foreground">Redirigiendo…</div>
      ) : (
        <>
          {/* Bienvenida compacta */}
          <Card>
            <CardContent className="py-3 text-sm text-muted-foreground">
              Sesión: <b>{user.nombre} {user.apellidos}</b> ({user.correo})
            </CardContent>
          </Card>

          {/* === 2 COLUMNAS: Árbol | Resultados === */}
          <section className="grid gap-4 lg:grid-cols-[320px_1fr]">
            {/* Col 1: Árbol */}
            <Card className="overflow-hidden">
              <CardHeader className="border-b">
                <CardTitle className="text-base">Explorar</CardTitle>
                <div className="mt-2">
                  <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filtrar por título o archivo…" />
                </div>
              </CardHeader>
              <CardContent className="p-0">
                {docsLoading ? (
                  <div className="p-4 space-y-2">
                    <Skeleton className="h-4 w-48" />
                    <Skeleton className="h-4 w-60" />
                    <Skeleton className="h-4 w-40" />
                  </div>
                ) : errorMsg ? (
                  <div className="p-4 text-sm text-red-600">{errorMsg}</div>
                ) : (
                  <ScrollArea className="h-[75vh]">
                    <ul className="p-3 space-y-2">
                      {DOC_TYPES.map((t) => {
                        const opened = expanded[t];
                        const items = filteredTree[t];
                        return (
                          <li key={t}>
                            <button
                              type="button"
                              className="w-full flex items-center gap-2 text-left py-1"
                              onClick={() => setExpanded((prev) => ({ ...prev, [t]: !prev[t] }))}
                            >
                              {opened ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                              <Folder size={16} />
                              <span className="font-medium capitalize">{t}</span>
                              <span className="ml-auto text-xs text-muted-foreground">{items.length}</span>
                            </button>

                            {opened && (
                              <ul className="ml-6 mt-1 space-y-1">
                                {items.length === 0 ? (
                                  <li className="text-xs text-muted-foreground">(Vacío)</li>
                                ) : (
                                  items.map((d) => (
                                    <li key={d.id}>
                                      <button
                                        type="button"
                                        className={`w-full flex items-center gap-2 rounded px-2 py-1 text-left hover:bg-muted ${selectedDoc?.id === d.id ? "bg-muted" : ""}`}
                                        onClick={() => openPdfFromTree(d)}
                                      >
                                        <FileText size={14} />
                                        <span className="truncate">{d.titulo}</span>
                                      </button>
                                    </li>
                                  ))
                                )}
                              </ul>
                            )}
                          </li>
                        );
                      })}
                    </ul>
                  </ScrollArea>
                )}
              </CardContent>
            </Card>

            {/* Col 2: Preguntar (IA) + Búsqueda */}
            <div className="space-y-4">
              {/* === Ask (IA) === */}
              <Card className="overflow-hidden">
                <CardHeader className="border-b">
                  <CardTitle className="text-base flex items-center gap-2">
                    <Search className="h-4 w-4" /> Preguntar (IA) sobre el contenido
                  </CardTitle>

                  <div className="mt-2 flex items-center gap-2 flex-wrap">
                    <Input
                      value={askQ}
                      onChange={(e) => setAskQ(e.target.value)}
                      placeholder='Ej. "¿Cuál es el umbral de aviso para operaciones en efectivo?"'
                      className="max-w-xl"
                    />
                    <Button type="button" onClick={callAsk} disabled={askLoading}>
                      {askLoading ? "Consultando…" : "Preguntar"}
                    </Button>

                    <div className="flex items-center gap-3 text-xs text-muted-foreground">
                      <label className="flex items-center gap-2">
                        Top-K:
                        <Input
                          type="number"
                          min={1}
                          max={20}
                          value={askK}
                          onChange={(e) => setAskK(Math.max(1, Math.min(20, Number(e.target.value) || 1)))}
                          className="w-16 h-8"
                        />
                      </label>
                      <label className="flex items-center gap-2">
                        Diversificar por documento
                        <Switch checked={askDiversity} onCheckedChange={setAskDiversity} />
                      </label>
                    </div>

                    {askError && <div className="text-sm text-red-600 mt-1">{askError}</div>}
                  </div>
                </CardHeader>

                <CardContent className="p-0">
                  <div className="p-4 space-y-3">
                    {askAnswer ? (
                      <>
                        {/* Respuesta breve de la IA (si el modelo devuelve viñetas, se muestran tal cual) */}
                        <div className="prose prose-sm max-w-none">
                          <div className="whitespace-pre-wrap">{askAnswer}</div>
                        </div>

                        {askCitations && askCitations.length > 0 && (
                          <>
                            <Separator className="my-2" />
                            <div className="text-xs text-muted-foreground mb-1">Citas:</div>
                            <ul className="space-y-2">
                              {askCitations.map((c) => {
                                const doc = byId.get(c.doc_id) || null;
                                const title = c.title ?? doc?.titulo ?? `Documento ${c.doc_id}`;
                                const tipo = (c.tipo as DocType) ?? doc?.tipo ?? undefined;
                                const href =
                                  c.url ??
                                  buildNativePdfUrl(
                                    `/api/files/${(tipo ?? doc?.tipo ?? "norma")}/${encodeURIComponent(c.nombre_archivo ?? doc?.nombre_archivo ?? "")}`,
                                    c.page,
                                    "page-width"
                                  );

                                return (
                                  <li key={`${c.doc_id}-${c.chunk_id}-${c.start_offset}`}>
                                    <div className="flex items-center gap-2 min-w-0">
                                      {tipo ? (
                                        <Badge variant="secondary" className="capitalize shrink-0">
                                          {tipo}
                                        </Badge>
                                      ) : null}
                                      <span className="text-sm font-medium truncate max-w-[48ch]" title={title}>
                                        {title}
                                      </span>
                                      <span className="ml-2 text-xs text-muted-foreground shrink-0">
                                        pág. {c.page} · score {Number.isFinite(c.score) ? c.score.toFixed(3) : "—"}
                                      </span>

                                      <Button
                                        type="button"
                                        variant="outline"
                                        size="sm"
                                        className="h-7 px-2 ml-auto"
                                        onClick={() => openPdfFromCitation(c)}
                                        title="Abrir en visor lateral"
                                      >
                                        <Highlighter className="h-3.5 w-3.5" />
                                        Ver en el documento
                                      </Button>

                                      <a
                                        className="text-xs underline shrink-0"
                                        href={href}
                                        target="_blank"
                                        rel="noreferrer"
                                        title="Abrir en nueva pestaña"
                                      >
                                        Abrir PDF (pág. {c.page})
                                      </a>
                                    </div>

                                    {/* IMPORTANTE: ya NO mostramos el párrafo/snippet de la cita en Ask (IA) */}
                                  </li>
                                );
                              })}
                            </ul>
                          </>
                        )}
                      </>
                    ) : (
                      <div className="text-sm text-muted-foreground">
                        Escribe tu pregunta y presiona <b>Preguntar</b>. Se consultará el motor híbrido (FTS/TRGM+vector) y el modelo devolverá respuesta con citas.
                      </div>
                    )}
                  </div>
                </CardContent>
              </Card>

              {/* === Búsqueda === */}
              <Card className="overflow-hidden">
                <CardHeader className="border-b">
                  <CardTitle className="text-base flex items-center gap-2">
                    <Search className="h-4 w-4" /> Buscar dentro del almacén
                  </CardTitle>

                  {/* Query + motor simplificado */}
                  <div className="mt-2 flex items-center gap-2 flex-wrap">
                    <Input
                      value={searchQ}
                      onChange={(e) => setSearchQ(e.target.value)}
                      placeholder='Ej. "beneficiario controlador"'
                      className="max-w-xl"
                    />
                    {searchQ ? (
                      <Button variant="ghost" size="icon" aria-label="Limpiar" onClick={() => setSearchQ("")}>
                        <X className="h-4 w-4" />
                      </Button>
                    ) : null}

                    <div className="flex items-stretch gap-1 flex-wrap">
                      <Button
                        type="button"
                        size="sm"
                        variant={engine === "hybrid" ? "default" : "outline"}
                        onClick={() => setEngine("hybrid")}
                        className="h-9 px-3 py-2"
                      >
                        <div className="flex flex-col leading-tight items-start">
                          <span className="text-[12px] font-medium">Búsqueda</span>
                          <span className="text-[10px] text-muted-foreground">Mejor resultado</span>
                        </div>
                      </Button>

                      <Button
                        type="button"
                        size="sm"
                        variant={engine === "phrase" ? "default" : "outline"}
                        onClick={() => setEngine("phrase")}
                        className="h-9 px-3 py-2"
                      >
                        <div className="flex flex-col leading-tight items-start">
                          <span className="text-[12px] font-medium">Coincidencia exacta</span>
                          <span className="text-[10px] text-muted-foreground">Frase textual</span>
                        </div>
                      </Button>
                    </div>
                  </div>

                  {/* Estado y switches */}
                  <div className="mt-2 flex items-center justify-between">
                    <div className="text-xs text-muted-foreground">
                      {searchBusy ? "Buscando…" : searchData ? `${searchData.count} resultados` : "—"}
                      {searchData?.engine ? (
                        <span className="ml-2">
                          · Modo: <b>{ENGINE_SIMPLE_LABEL[searchData.engine as "hybrid" | "phrase"] ?? "Tipo Google"}</b>
                        </span>
                      ) : null}
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="text-xs text-muted-foreground">Ver página completa</span>
                      <Switch checked={showFullPage} onCheckedChange={setShowFullPage} />
                    </div>
                  </div>

                  {/* Facetas (chips por tipo) */}
                  {searchData?.facets && searchData.facets.length > 0 && (
                    <div className="mt-3 flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant={!filterTipo ? "default" : "outline"}
                        onClick={() => setFilterTipo(null)}
                        className="h-7"
                      >
                        Todos
                        <span className="ml-2 rounded bg-background/50 px-1 text-[10px]">
                          {searchData.facets.reduce((acc, f) => acc + f.c, 0)}
                        </span>
                      </Button>
                      {DOC_TYPES.map((t) => {
                        const f = searchData.facets!.find((x) => x.tipo === t);
                        const c = f?.c ?? 0;
                        return (
                          <Button
                            key={t}
                            type="button"
                            size="sm"
                            variant={filterTipo === t ? "default" : "outline"}
                            onClick={() => setFilterTipo(filterTipo === t ? null : t)}
                            className="h-7 capitalize"
                            disabled={c === 0}
                          >
                            {t}
                            <span className="ml-2 rounded bg-background/50 px-1 text-[10px]">{c}</span>
                          </Button>
                        );
                      })}
                    </div>
                  )}

                  {searchError && <div className="text-sm text-red-600 mt-2">{searchError}</div>}
                </CardHeader>

                <CardContent className="p-0">
                  <ScrollArea className="h-[75vh]">
                    {!searchData ? (
                      <div className="p-4 text-sm text-muted-foreground">Escribe una consulta para buscar dentro del contenido.</div>
                    ) : searchData.count === 0 ? (
                      <div className="p-4 text-sm text-muted-foreground">Sin resultados.</div>
                    ) : (
                      <ul className="divide-y">
                        {searchData.results.map((r) => {
                          const paragraphHtml = showFullPage && r.page_text
                            ? highlightSmart(r.page_text, searchData.query)
                            : highlightSmart(r.snippet, searchData.query);

                          return (
                            <li key={r.chunk_id} className="p-3 hover:bg-muted/60">
                              <div className="flex items-center gap-2">
                                <Badge variant="secondary" className="capitalize">{r.tipo}</Badge>
                                <button
                                  type="button"
                                  className="font-medium truncate text-left"
                                  onClick={() => openPdfFromResult(r)}
                                  title="Abrir en visor"
                                >
                                  {r.titulo}
                                </button>
                                <span className="ml-auto text-xs text-muted-foreground">pág. {r.pagina}</span>
                              </div>

                              <div className="mt-1 text-[11px] text-muted-foreground">
                                {r.nombre_archivo} · {humanSize(r.size_bytes)}
                                {typeof r.score === "number" ? ` · score ${r.score.toFixed(3)}` : ""}
                              </div>

                              <div className="mt-2 rounded-md border bg-muted/30 p-2">
                                <div
                                  className="text-sm leading-relaxed whitespace-pre-wrap break-words"
                                  dangerouslySetInnerHTML={{ __html: paragraphHtml }}
                                />

                                <div className="mt-2 flex items-center gap-2">
                                  <Button
                                    type="button"
                                    variant="outline"
                                    size="sm"
                                    className="h-7 px-2 inline-flex items-center gap-1"
                                    onClick={() => openPdfFromResult(r)}
                                    title="Abrir PDF (página coincidente)"
                                  >
                                    <Highlighter className="h-3.5 w-3.5" />
                                    Ver en el documento
                                  </Button>

                                  {/* Acceso directo al visor nativo */}
                                  <a
                                    href={buildNativePdfUrl(`/api/files/${r.tipo}/${encodeURIComponent(r.nombre_archivo)}`, r.pagina, "page-width")}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="text-xs underline ml-2"
                                  >
                                    Abrir PDF en pestaña (pág. {r.pagina})
                                  </a>
                                </div>
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    )}
                  </ScrollArea>
                </CardContent>
              </Card>
            </div>
          </section>

          {/* === VISOR PDF (sin resaltado interno) === */}
          <Sheet open={pdfOpen} onOpenChange={setPdfOpen}>
            <SheetContent
              side="right"
              className="w-screen sm:w-[96vw] sm:max-w-none md:w-[98vw] p-0"
              style={{ width: "96vw", maxWidth: "96vw" }}
            >
              <div className="flex h-dvh flex-col">
                <SheetHeader className="px-4 sm:px-6 pt-6 pb-3">
                  <SheetTitle className="text-base">
                    {selectedDoc ? selectedDoc.titulo : "Visor PDF"}
                  </SheetTitle>
                  <SheetDescription className="text-xs sm:text-sm">
                    {selectedDoc ? `${selectedDoc.nombre_archivo}` : "Selecciona un documento"}
                  </SheetDescription>
                </SheetHeader>

                {/* Barra info */}
                <div className="px-4 sm:px-6 pb-2 text-xs text-muted-foreground">
                  {selectedDoc && (
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="secondary" className="capitalize">{selectedDoc.tipo}</Badge>
                      <Badge variant="outline" className="flex items-center gap-1">
                        <FileType className="h-3.5 w-3.5" /> {selectedDoc.mime_type}
                      </Badge>
                      <Badge variant="outline">{selectedDoc.num_paginas ?? "—"} pág.</Badge>
                      <Badge variant="outline" className="flex items-center gap-1">
                        <CalendarDays className="h-3.5 w-3.5" />
                        {new Date(selectedDoc.created_at).toLocaleDateString()}
                      </Badge>
                      {selectedDoc && (
                        <a
                          href={buildNativePdfUrl(`/api/files/${selectedDoc.tipo}/${encodeURIComponent(selectedDoc.nombre_archivo)}`, selectedPage ?? 1, "page-width")}
                          target="_blank"
                          rel="noreferrer"
                          className="ml-auto"
                        >
                          <Button variant="outline" size="sm">Abrir en pestaña</Button>
                        </a>
                      )}
                    </div>
                  )}
                </div>

                {/* PDF embebido */}
                <div className="flex-1 border-t">
                  {selectedDoc ? (() => {
                    const src = buildNativePdfUrl(
                      `/api/files/${selectedDoc.tipo}/${encodeURIComponent(selectedDoc.nombre_archivo)}`,
                      selectedPage ?? 1,
                      "page-width"
                    );
                    return (
                      <embed
                        key={src}
                        src={src}
                        type="application/pdf"
                        className="w-full h-[90vh] block"
                      />
                    );
                  })() : (
                    <div className="p-6 text-sm text-muted-foreground">Sin documento.</div>
                  )}
                </div>

                {/* Metadatos rápidos */}
                {selectedDoc && (
                  <div className="border-t px-4 sm:px-6 py-3">
                    <details className="text-sm">
                      <summary className="cursor-pointer text-muted-foreground">Metadatos</summary>
                      <div className="mt-2 grid gap-2">
                        <div className="text-[11px] text-muted-foreground">SHA-256</div>
                        <div className="font-mono text-[11px] break-all">{selectedDoc.sha256}</div>
                        <div className="text-[11px] text-muted-foreground mt-2">Ruta relativa</div>
                        <div className="font-mono text-[11px] break-all">{selectedDoc.ruta_relativa}</div>
                      </div>
                    </details>
                  </div>
                )}
              </div>
            </SheetContent>
          </Sheet>
        </>
      )}
    </main>
  );
}
