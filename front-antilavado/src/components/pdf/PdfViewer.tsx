'use client';

import * as React from 'react';
import { Worker, Viewer, SpecialZoomLevel } from '@react-pdf-viewer/core';
import { defaultLayoutPlugin } from '@react-pdf-viewer/default-layout';
import { searchPlugin } from '@react-pdf-viewer/search';
import { pageNavigationPlugin } from '@react-pdf-viewer/page-navigation';

type Props = {
  fileUrl: string;          // /api/files/...
  page?: number | null;     // 1-based
  keyword?: string | null;  // término a resaltar
  className?: string;
};

// Cambia a true si quieres forzar el worker desde CDN mientras revisas estáticos de Next
const USE_CDN_WORKER = false;

export default function PdfViewer({ fileUrl, page, keyword, className }: Props) {
  // Plugins en refs para que NO cambien en cada render
  const defaultLayoutRef = React.useRef(defaultLayoutPlugin());
  const searchRef = React.useRef(searchPlugin());
  const navRef = React.useRef(pageNavigationPlugin());

  const [docLoaded, setDocLoaded] = React.useState(false);

  const targetIndex = Math.max(0, (page ?? 1) - 1);

  // URL absoluta del PDF (evita problemas en modales/rutas)
  const absUrl = React.useMemo(() => {
    if (typeof window === 'undefined') return fileUrl;
    try { return new URL(fileUrl, window.location.origin).toString(); } catch { return fileUrl; }
  }, [fileUrl]);

  // Worker URL (local + opción CDN de respaldo)
  const workerUrl = React.useMemo(() => {
    if (USE_CDN_WORKER) {
      return 'https://cdn.jsdelivr.net/npm/pdfjs-dist@3.11.174/build/pdf.worker.min.js';
    }
    // Debe existir: public/pdfjs/build/pdf.worker.min.js
    return '/pdfjs/build/pdf.worker.min.js';
  }, []);

  // Al cambiar de documento ⇒ marca como no cargado y limpia highlights SOLO una vez
  React.useEffect(() => {
    setDocLoaded(false);
    try { searchRef.current.clearHighlights(); } catch {}
  }, [absUrl]);

  // Cuando el documento termine de cargar
  const handleDocumentLoad = React.useCallback(() => {
    setDocLoaded(true);

    // Salta a la página
    try { navRef.current.jumpToPage(targetIndex); } catch {}

    // Resaltar si hay keyword
    const k = (keyword ?? '').trim();
    if (k) {
      // Pequeño diferido para asegurar render
      setTimeout(() => {
        try {
          searchRef.current.clearHighlights();
          searchRef.current.highlight([{ keyword: k }]);
          // reafirma la página por si el highlight movió el viewport
          setTimeout(() => { try { navRef.current.jumpToPage(targetIndex); } catch {} }, 0);
        } catch {}
      }, 0);
    }
  }, [keyword, targetIndex]);

  // Si cambia sólo la page (mismo doc) ya cargado ⇒ salta
  React.useEffect(() => {
    if (!docLoaded) return;
    try { navRef.current.jumpToPage(targetIndex); } catch {}
  }, [docLoaded, targetIndex]);

  // Si cambia sólo la keyword (mismo doc) ya cargado ⇒ re-resalta
  React.useEffect(() => {
    if (!docLoaded) return;
    const k = (keyword ?? '').trim();
    try { searchRef.current.clearHighlights(); } catch {}
    if (k) {
      setTimeout(() => {
        try {
          searchRef.current.highlight([{ keyword: k }]);
        } catch {}
      }, 0);
    }
  }, [docLoaded, keyword]);

  return (
    <div className={`h-full min-h-0 ${className || ''}`}>
      <Worker workerUrl={workerUrl}>
        <Viewer
          fileUrl={absUrl}
          defaultScale={SpecialZoomLevel.PageWidth}
          initialPage={targetIndex} // abre directo en la página
          plugins={[defaultLayoutRef.current, searchRef.current, navRef.current]}
          onDocumentLoad={handleDocumentLoad}
        />
      </Worker>
    </div>
  );
}
