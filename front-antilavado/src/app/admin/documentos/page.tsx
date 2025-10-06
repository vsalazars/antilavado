"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";

import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogTrigger,
} from "@/components/ui/dialog";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Separator } from "@/components/ui/separator";

/* ---------- Tipos ---------- */

type DocType = "norma" | "lineamiento" | "guia" | "manual" | "procedimiento";
type DocTypeOrAll = DocType | "__all";

type MetaPdf =
  | {
      title?: string | null;
      author?: string | null;
      subject?: string | null;
      keywords?: string | null;
      creator?: string | null;
      producer?: string | null;
      creation_date?: string | null;
      mod_date?: string | null;
      raw?: Record<string, any>;
    }
  | null;

type Documento = {
  id: number;
  tipo: DocType;
  titulo: string;
  descripcion?: string | null;
  nombre_archivo: string;
  ruta_relativa: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  subido_por: number;
  created_at: string;
  updated_at: string;

  // Estado de indexación
  indexado?: boolean;
  indexado_at?: string | null;

  num_paginas?: number | null;
  meta_pdf?: MetaPdf;
};

const DOC_TYPES: DocType[] = ["norma", "lineamiento", "guia", "manual", "procedimiento"];

/* ---------- Helpers ---------- */

function humanSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(2)} KB`;
  return `${(kb / 1024).toFixed(2)} MB`;
}

function timeAgo(iso?: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  const diff = Date.now() - d.getTime();
  const sec = Math.floor(diff / 1000);
  const min = Math.floor(sec / 60);
  const hr = Math.floor(min / 60);
  const day = Math.floor(hr / 24);
  if (sec < 60) return "hace segundos";
  if (min < 60) return `hace ${min} min`;
  if (hr < 24) return `hace ${hr} h`;
  if (day === 1) return "ayer";
  return `hace ${day} d`;
}

function KeyVal({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: React.ReactNode;
  mono?: boolean;
}) {
  return (
    <div className="space-y-1">
      <div className="text-xs uppercase tracking-wide text-muted-foreground">{label}</div>
      <div className={mono ? "font-mono break-all text-sm" : "font-medium text-sm"}>
        {value ?? "—"}
      </div>
    </div>
  );
}

function copyJSON(obj: unknown, onDone?: (ok: boolean) => void) {
  try {
    const txt = JSON.stringify(obj ?? {}, null, 2);
    navigator.clipboard?.writeText(txt);
    onDone?.(true);
  } catch {
    onDone?.(false);
  }
}

function flattenObject(
  obj: any,
  prefix = "",
  out: Record<string, string> = {}
): Record<string, string> {
  if (obj === null || obj === undefined) {
    out[prefix || "(root)"] = String(obj);
    return out;
  }
  if (typeof obj !== "object") {
    out[prefix || "(root)"] = typeof obj === "string" ? obj : JSON.stringify(obj);
    return out;
  }
  if (Array.isArray(obj)) {
    if (obj.length === 0) {
      out[prefix || "(root)"] = "[]";
      return out;
    }
    obj.forEach((v, i) => flattenObject(v, prefix ? `${prefix}[${i}]` : `[${i}]`, out));
    return out;
  }
  const entries = Object.entries(obj);
  if (entries.length === 0) {
    out[prefix || "(root)"] = "{}";
    return out;
  }
  entries.forEach(([k, v]) => flattenObject(v, prefix ? `${prefix}.${k}` : k, out));
  return out;
}

/* ---------- Página ---------- */

export default function AdminDocumentosPage() {
  // ⚠️ Ahora hay DOS estados: tipo de SUBIDA y tipo de FILTRO
  const [tipoUpload, setTipoUpload] = useState<DocType>("norma");
  const [tipoFiltro, setTipoFiltro] = useState<DocTypeOrAll>("__all");

  const [titulo, setTitulo] = useState("");
  const [descripcion, setDescripcion] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const [progress, setProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);

  const [msg, setMsg] = useState<{ type: "ok" | "error" | "info"; text: string } | null>(null);

  const [docs, setDocs] = useState<Documento[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(false);

  const [openDialogId, setOpenDialogId] = useState<number | null>(null);
  const [indexing, setIndexing] = useState(false);
  const [rowIndexingId, setRowIndexingId] = useState<number | null>(null);

  const xhrRef = useRef<XMLHttpRequest | null>(null);

  // URL de listados: si el filtro es "__all" no mandamos ?tipo=...
  const API_LIST_URL = useMemo(() => {
    return tipoFiltro === "__all"
      ? `/api/admin/documentos/`
      : `/api/admin/documentos/?tipo=${tipoFiltro}`;
  }, [tipoFiltro]);

  async function fetchDocs() {
    setLoadingDocs(true);
    try {
      const res = await fetch(API_LIST_URL, {
        credentials: "include",
        cache: "no-store",
      });
      if (!res.ok) throw new Error(`Error al listar: ${res.status}`);
      const data: Documento[] = await res.json();
      setDocs(data);
    } catch (e: any) {
      setMsg({ type: "error", text: e?.message || "No fue posible cargar la lista." });
    } finally {
      setLoadingDocs(false);
    }
  }

  useEffect(() => {
    fetchDocs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [API_LIST_URL]);

  function resetForm() {
    setTitulo("");
    setDescripcion("");
    setFile(null);
    setProgress(0);
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const f = e.target.files?.[0];
    if (!f) return;
    if (f.type !== "application/pdf") {
      setMsg({ type: "error", text: "Solo se permiten archivos PDF." });
      e.currentTarget.value = "";
      return;
    }
    setFile(f);
  }

  function handleAbort() {
    if (xhrRef.current && isUploading) {
      xhrRef.current.abort();
      setIsUploading(false);
      setMsg({ type: "error", text: "Carga cancelada por el usuario." });
    }
  }

  async function handleUpload(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);

    if (!titulo.trim() || !file) {
      setMsg({ type: "error", text: "Completa título y selecciona un PDF." });
      return;
    }

    const fd = new FormData();
    fd.append("tipo", tipoUpload); // ⚠️ usar tipoUpload (no el filtro)
    fd.append("titulo", titulo.trim());
    if (descripcion.trim()) fd.append("descripcion", descripcion.trim());
    fd.append("archivo", file);

    setIsUploading(true);
    setProgress(0);

    const xhr = new XMLHttpRequest();
    xhrRef.current = xhr;
    xhr.open("POST", "/api/admin/documentos/upload", true);
    xhr.withCredentials = true;

    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable) {
        const pct = Math.round((evt.loaded / evt.total) * 100);
        setProgress(pct);
      }
    };

    xhr.onload = () => {
      setIsUploading(false);
      if (xhr.status >= 200 && xhr.status < 300) {
        setMsg({ type: "ok", text: "Documento subido correctamente." });
        resetForm();
        fetchDocs();
      } else {
        const text = xhr.responseText || "Error en la carga.";
        setMsg({ type: "error", text: `(${xhr.status}) ${text.slice(0, 250)}` });
      }
    };

    xhr.onerror = () => {
      setIsUploading(false);
      setMsg({ type: "error", text: "Fallo de red durante la subida." });
    };

    xhr.onabort = () => {
      setIsUploading(false);
      setMsg({ type: "error", text: "Subida cancelada." });
    };

    xhr.send(fd);
  }

  // ---------- Indexación ----------
  async function indexarPendientes() {
    setMsg(null);
    try {
      setIndexing(true);
      const res = await fetch("/api/admin/indexar", {
        method: "POST",
        credentials: "include",
      });
      if (!res.ok) throw new Error(`(${res.status}) No fue posible indexar pendientes`);
      const data = await res.json();
      setMsg({ type: "ok", text: `Procesados: ${data.procesados} · Chunks creados: ${data.chunks_creados}` });
      await fetchDocs();
    } catch (e: any) {
      setMsg({ type: "error", text: e?.message || "Error en indexación." });
    } finally {
      setIndexing(false);
    }
  }

  async function indexarUno(docId: number) {
    setMsg(null);
    try {
      setRowIndexingId(docId);
      const res = await fetch(`/api/admin/indexar?doc_id=${docId}`, {
        method: "POST",
        credentials: "include",
      });
      if (!res.ok) throw new Error(`(${res.status}) No fue posible indexar el documento`);
      const data = await res.json();
      setMsg({ type: "ok", text: `Doc #${docId} indexado: +${data.chunks_creados} chunks` });
      await fetchDocs();
    } catch (e: any) {
      setMsg({ type: "error", text: e?.message || "Error en indexación." });
    } finally {
      setRowIndexingId(null);
    }
  }

  return (
    <main className="max-w-[1400px] mx-auto px-6 py-10 space-y-10">
      <header className="flex items-center justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-semibold">Gestión de documentos</h1>
          <p className="text-sm text-muted-foreground">
            Subida y administración de PDFs clasificados por tipo.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="outline">Solo PDF</Badge>
          <Button
            variant="default"
            size="sm"
            onClick={indexarPendientes}
            disabled={indexing}
            className="ml-2"
            title="Indexa todos los documentos con estado pendiente"
          >
            {indexing ? "Indexando…" : "Indexar pendientes"}
          </Button>
        </div>
      </header>

      {/* Formulario de subida */}
      <Card>
        <CardHeader>
          <CardTitle>Subir documento</CardTitle>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleUpload} className="grid gap-5">
            {/* Tipo (para SUBIR) */}
            <div className="grid gap-2">
              <Label>Tipo de documento</Label>
              <Select value={tipoUpload} onValueChange={(v) => setTipoUpload(v as DocType)}>
                <SelectTrigger className="w-full">
                  <SelectValue placeholder="Selecciona tipo" />
                </SelectTrigger>
                <SelectContent>
                  {DOC_TYPES.map((t) => (
                    <SelectItem key={t} value={t}>
                      {t}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>

            {/* Título */}
            <div className="grid gap-2">
              <Label htmlFor="titulo">Título</Label>
              <Input
                id="titulo"
                placeholder="Nombre legible del documento"
                value={titulo}
                onChange={(e) => setTitulo(e.target.value)}
                required
              />
            </div>

            {/* Descripción */}
            <div className="grid gap-2">
              <Label htmlFor="descripcion">Descripción (opcional)</Label>
              <Textarea
                id="descripcion"
                placeholder="Resumen, versión, fuente, etc."
                rows={3}
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
              />
            </div>

            {/* Archivo */}
            <div className="grid gap-2">
              <Label htmlFor="archivo">Archivo PDF</Label>
              <Input id="archivo" type="file" accept="application/pdf" onChange={handleFileChange} />
              {file && (
                <div className="text-xs text-muted-foreground">
                  Seleccionado: <span className="font-mono">{file.name}</span> ({humanSize(file.size)})
                </div>
              )}
            </div>

            {/* Progreso */}
            {isUploading && (
              <div className="grid gap-2">
                <Label>Subiendo… {progress}%</Label>
                <Progress value={progress} />
                <div className="flex gap-2">
                  <Button type="button" variant="outline" onClick={handleAbort}>
                    Cancelar
                  </Button>
                </div>
              </div>
            )}

            {/* Mensajes */}
            {msg && (
              <div
                className={`rounded-md border px-3 py-2 text-sm ${
                  msg.type === "ok"
                    ? "border-green-200 bg-green-50 text-green-700"
                    : msg.type === "info"
                    ? "border-blue-200 bg-blue-50 text-blue-700"
                    : "border-red-200 bg-red-50 text-red-700"
                }`}
              >
                {msg.text}
              </div>
            )}

            <div className="flex items-center gap-3">
              <Button type="submit" disabled={isUploading}>
                {isUploading ? "Subiendo…" : "Subir PDF"}
              </Button>
              {!isUploading && (
                <Button type="button" variant="outline" onClick={resetForm}>
                  Limpiar
                </Button>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Lista con FILTRO “Todos” */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between gap-4">
            <CardTitle>Documentos</CardTitle>
            <div className="flex items-center gap-3">
              <Label className="text-sm">Filtro:</Label>
              <Select value={tipoFiltro} onValueChange={(v) => setTipoFiltro(v as DocTypeOrAll)}>
                <SelectTrigger className="w-48">
                  <SelectValue placeholder="Filtrar por tipo" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="__all">Todos</SelectItem>
                  {DOC_TYPES.map((t) => (
                    <SelectItem key={t} value={t}>
                      {t}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button variant="outline" size="sm" onClick={fetchDocs}>
                Refrescar
              </Button>
            </div>
          </div>
        </CardHeader>

        <CardContent className="space-y-3">
          {loadingDocs ? (
            <div className="text-sm text-muted-foreground">Cargando…</div>
          ) : docs.length === 0 ? (
            <div className="text-sm text-muted-foreground">Sin documentos.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b text-left">
                    <th className="py-2 pr-4">Título</th>
                    <th className="py-2 pr-4">Tipo</th>
                    <th className="py-2 pr-4">Archivo</th>
                    <th className="py-2 pr-4">Páginas</th>
                    <th className="py-2 pr-4">Tamaño</th>
                    <th className="py-2 pr-4">Subido</th>
                    <th className="py-2 pr-4">Indexado</th>
                    <th className="py-2 pr-4">Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  {docs.map((d) => {
                    const isIndexed = !!d.indexado;
                    const isRowBusy = rowIndexingId === d.id;

                    return (
                      <tr key={d.id} className="border-b align-top">
                        <td className="py-2 pr-4">{d.titulo}</td>
                        <td className="py-2 pr-4">
                          <Badge variant="secondary" className="text-xs capitalize">
                            {d.tipo}
                          </Badge>
                        </td>
                        <td className="py-2 pr-4 font-mono">{d.nombre_archivo}</td>
                        <td className="py-2 pr-4">{d.num_paginas ?? "—"}</td>
                        <td className="py-2 pr-4">{humanSize(d.size_bytes)}</td>
                        <td className="py-2 pr-4">{new Date(d.created_at).toLocaleString()}</td>

                        <td className="py-2 pr-4">
                          {isIndexed ? (
                            <div className="flex items-center gap-2">
                              <Badge className="bg-emerald-600 hover:bg-emerald-600 text-white">
                                Indexado
                              </Badge>
                              <span className="text-xs text-muted-foreground">
                                {timeAgo(d.indexado_at)}
                              </span>
                            </div>
                          ) : (
                            <Badge variant="destructive">Pendiente</Badge>
                          )}
                        </td>

                        <td className="py-2 pr-4">
                          <div className="flex items-center gap-2">
                            <Dialog
                              open={openDialogId === d.id}
                              onOpenChange={(open) => setOpenDialogId(open ? d.id : null)}
                            >
                              <DialogTrigger asChild>
                                <Button variant="outline" size="sm">Detalles</Button>
                              </DialogTrigger>

                              <DialogContent className="w-[95vw] sm:max-w-6xl">
                                <DialogHeader>
                                  <DialogTitle className="flex items-center gap-2">
                                    {d.titulo}
                                    <Badge variant="secondary" className="text-xs capitalize">
                                      {d.tipo}
                                    </Badge>
                                  </DialogTitle>
                                  <DialogDescription className="break-words">
                                    {d.nombre_archivo} — {humanSize(d.size_bytes)}
                                  </DialogDescription>
                                </DialogHeader>

                                <Tabs defaultValue="resumen" className="w-full">
                                  <TabsList className="grid grid-cols-2 w-full">
                                    <TabsTrigger value="resumen">Resumen</TabsTrigger>
                                    <TabsTrigger value="metadatos">Metadatos</TabsTrigger>
                                  </TabsList>

                                  <TabsContent value="resumen" className="pt-4">
                                    <div className="grid gap-6">
                                      <div className="flex flex-wrap items-center gap-2">
                                        {isIndexed ? (
                                          <Badge className="bg-emerald-600 hover:bg-emerald-600 text-white">
                                            Indexado
                                          </Badge>
                                        ) : (
                                          <Badge variant="destructive">Pendiente</Badge>
                                        )}
                                        <span className="text-xs text-muted-foreground">
                                          {isIndexed ? `Actualizado ${timeAgo(d.indexado_at)}` : "Aún no indexado"}
                                        </span>
                                      </div>

                                      <div>
                                        <div className="text-sm text-muted-foreground mb-1">Descripción</div>
                                        <div className="text-sm">{d.descripcion?.trim() || "—"}</div>
                                      </div>

                                      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
                                        <KeyVal label="Páginas" value={d.num_paginas ?? "—"} />
                                        <KeyVal label="SHA-256" value={d.sha256} mono />
                                        <KeyVal label="Ruta relativa" value={d.ruta_relativa} mono />
                                        <KeyVal label="MIME" value={d.mime_type} mono />
                                        <KeyVal label="ID usuario" value={d.subido_por} mono />
                                        <KeyVal label="Fecha de carga" value={new Date(d.created_at).toLocaleString()} />
                                      </div>
                                    </div>
                                  </TabsContent>

                                  <TabsContent value="metadatos" className="pt-4 space-y-5">
                                    {!d.meta_pdf ? (
                                      <div className="text-sm text-muted-foreground">Sin metadatos en el PDF.</div>
                                    ) : (
                                      <MetaFlatView meta={d.meta_pdf} />
                                    )}
                                  </TabsContent>
                                </Tabs>

                                <Separator className="my-2" />
                                <div className="flex justify-end">
                                  <Button variant="secondary" onClick={() => setOpenDialogId(null)}>
                                    Cerrar
                                  </Button>
                                </div>
                              </DialogContent>
                            </Dialog>

                            <Button
                              size="sm"
                              onClick={() => indexarUno(d.id)}
                              disabled={isRowBusy || !!d.indexado}
                              title={d.indexado ? "Ya indexado" : "Indexar este documento"}
                            >
                              {isRowBusy ? "Indexando…" : d.indexado ? "Indexado" : "Indexar"}
                            </Button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </main>
  );
}

/* ---------- Metadatos aplanados ---------- */

function MetaFlatView({ meta }: { meta: NonNullable<MetaPdf> }) {
  const [q, setQ] = useState("");

  const flat = useMemo(() => flattenObject(meta.raw ?? {}), [meta]);

  const pairs = useMemo(() => {
    const entries = Object.entries(flat);
    if (!q.trim()) return entries;
    const qq = q.toLowerCase();
    return entries.filter(
      ([k, v]) => k.toLowerCase().includes(qq) || v.toLowerCase().includes(qq)
    );
  }, [flat, q]);

  return (
    <div className="grid gap-6">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        <KeyVal label="Título (PDF)" value={meta.title || "—"} />
        <KeyVal label="Autor" value={meta.author || "—"} />
        <KeyVal label="Asunto" value={meta.subject || "—"} />
        <KeyVal label="Palabras clave" value={meta.keywords || "—"} />
        <KeyVal label="Creador" value={meta.creator || "—"} />
        <KeyVal label="Productor" value={meta.producer || "—"} />
        <KeyVal label="Creado" value={meta.creation_date || "—"} />
        <KeyVal label="Modificado" value={meta.mod_date || "—"} />
      </div>

      <Separator />

      <div className="flex flex-col md:flex-row md:items-center gap-3 md:justify-between">
        <div className="w-full md:w-72">
          <Input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Buscar clave o valor (ej. Title, Author, Producer)"
          />
        </div>
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() =>
              copyJSON(meta.raw ?? {}, (ok) =>
                alert(ok ? "Metadatos copiados al portapapeles." : "No se pudo copiar.")
              )
            }
          >
            Copiar JSON
          </Button>
        </div>
      </div>

      <div className="rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-muted/40">
            <tr>
              <th className="text-left px-3 py-2 w-1/3">Clave</th>
              <th className="text-left px-3 py-2">Valor</th>
            </tr>
          </thead>
        </table>
        <div className="max-h-[55vh] overflow-auto">
          <table className="w-full text-sm">
            <tbody>
              {pairs.length === 0 ? (
                <tr>
                  <td className="px-3 py-3 text-muted-foreground" colSpan={2}>
                    Sin coincidencias.
                  </td>
                </tr>
              ) : (
                pairs.map(([k, v]) => (
                  <tr key={k} className="border-t align-top">
                    <td className="px-3 py-2 font-mono break-all text-xs text-muted-foreground">
                      {k}
                    </td>
                    <td className="px-3 py-2 font-mono break-words">{v}</td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
