import { useEffect, useRef, useState } from 'react';
import type { PDFDocumentProxy, RenderTask } from 'pdfjs-dist';
import { evidenceApi, failureOf, type SourceFailure } from '../api';
import { UiIcon } from '../icons';
import { Boxes, centreIn, hasOthers, Loading, OthersToggle, Problem, quoteMissing, useWidth, Warn, ZoomControls } from '../parts';
import type { AdapterProps } from '../registry';

// pdf.js loads only when the first PDF opens; its worker comes from Vite as a separate file.
type PdfJs = typeof import('pdfjs-dist');
let pdfjsPromise: Promise<PdfJs> | null = null;
/** Loads pdf.js and its worker ahead of the first PDF, so opening one is quick. */
export function preloadPdfJs(): void {
  void pdfjs().catch(() => {
    pdfjsPromise = null;
  });
}

function pdfjs(): Promise<PdfJs> {
  pdfjsPromise ??= Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url')]).then(([lib, worker]) => {
    lib.GlobalWorkerOptions.workerSrc = worker.default;
    return lib;
  });
  return pdfjsPromise;
}

const docs = new Map<string, Promise<PDFDocumentProxy>>();
export function openPdf(docId: string): Promise<PDFDocumentProxy> {
  let p = docs.get(docId);
  if (!p) {
    p = Promise.all([pdfjs(), evidenceApi.file(docId)]).then(([lib, data]) => lib.getDocument({ data: new Uint8Array(data) }).promise);
    p.catch(() => docs.delete(docId));
    docs.set(docId, p);
  }
  return p;
}

export function PdfView({ record }: AdapterProps) {
  const e = record.evidence;
  const loc = e.locator?.kind === 'page_box' ? e.locator : null;
  const missing = quoteMissing(e);
  const docId = record.document?.id ?? null;
  const [pdf, setPdf] = useState<PDFDocumentProxy | null>(null);
  const [failure, setFailure] = useState<SourceFailure | null>(null);
  const [page, setPage] = useState(loc?.page ?? 1);
  const [zoomSet, setZoom] = useState<number | null>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  const [others, setOthers] = useState(false);
  const [drawn, setDrawn] = useState(false);
  const [scrollerRef, width] = useWidth<HTMLDivElement>();
  // Opens zoomed in until the boxed value is about 60 px wide, so it is readable in the narrow panel; the page is centred on it.
  const zoom = zoomSet ?? (loc && !missing && width ? Math.min(3, Math.max(1, +(60 / (Math.max(0.02, loc.bbox[2] - loc.bbox[0]) * width)).toFixed(2))) : 1);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  const boxRef = useRef<HTMLDivElement>(null);
  const centred = useRef(false);

  useEffect(() => {
    if (!docId) return;
    let live = true;
    setPdf(null);
    setFailure(null);
    openPdf(docId).then(
      (d) => live && setPdf(d),
      (err) => live && setFailure(failureOf(err)),
    );
    return () => {
      live = false;
    };
  }, [docId]);

  useEffect(() => {
    if (!pdf || !width) return;
    let live = true;
    let task: RenderTask | null = null;
    let text: { cancel(): void } | null = null;
    (async () => {
      const lib = await pdfjs();
      const p = await pdf.getPage(Math.min(Math.max(1, page), pdf.numPages));
      if (!live) return;
      const base = p.getViewport({ scale: 1 });
      const scale = ((width - 2) / base.width) * zoom;
      const viewport = p.getViewport({ scale });
      const dpr = window.devicePixelRatio || 1;
      const canvas = canvasRef.current;
      const layer = textRef.current;
      if (!canvas || !layer) return;
      canvas.width = Math.floor(viewport.width * dpr);
      canvas.height = Math.floor(viewport.height * dpr);
      setSize({ w: viewport.width, h: viewport.height });
      setDrawn(false);
      task = p.render({ canvas, canvasContext: canvas.getContext('2d')!, viewport, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined });
      layer.replaceChildren();
      layer.style.setProperty('--scale-factor', String(scale));
      layer.style.setProperty('--total-scale-factor', String(scale));
      const tl = new lib.TextLayer({ textContentSource: p.streamTextContent(), container: layer, viewport });
      text = tl;
      await Promise.all([task.promise, tl.render()]);
      if (live) setDrawn(true);
      if (live && !centred.current && boxRef.current) {
        centred.current = true;
        centreIn(scrollerRef.current, boxRef.current);
      }
    })().catch((err: unknown) => {
      if (live && !(err instanceof Error && err.name === 'RenderingCancelledException')) setFailure(failureOf(err));
    });
    return () => {
      live = false;
      task?.cancel();
      text?.cancel();
    };
  }, [pdf, page, zoom, width, scrollerRef]);

  if (!docId) return <Problem failure={{ kind: 'not_found' }} record={record} />;
  if (failure) return <Problem failure={failure} record={record} />;
  const pages = pdf?.numPages ?? record.document?.pages ?? 1;

  return (
    <div className="ev-pdf">
      {missing && <Warn detail="The quote was not found on the page, so nothing is marked. Check the claim.">Not found · review</Warn>}
      <div className="ev-tools">
        {pages > 1 && (
        <div className="ev-tools-group" role="group" aria-label="Page">
          <button type="button" className="ev-tool" onClick={() => setPage(page - 1)} disabled={page <= 1} aria-label="Previous page" title="Previous page">
            ‹
          </button>
          <span className="ev-tool-value">
            {page} / {pages}
          </span>
          <button type="button" className="ev-tool" onClick={() => setPage(page + 1)} disabled={page >= pages} aria-label="Next page" title="Next page">
            ›
          </button>
        </div>
        )}
        <ZoomControls
          zoom={zoom}
          setZoom={(z) => {
            centred.current = false;
            setZoom(z);
          }}
          extra={
            <>
              {hasOthers(record, page) && <OthersToggle on={others} set={setOthers} />}
              {loc && loc.page !== page && !missing && (
                <button type="button" className="ev-tool" onClick={() => setPage(loc.page)} aria-label={`Back to page ${loc.page}`} title={`Back to page ${loc.page}`}>
                  <UiIcon name="back" />
                </button>
              )}
            </>
          }
        />
      </div>
      <div className="ev-scroll ev-scroll-page" ref={scrollerRef}>
        <div className="ev-page" style={size ? { width: size.w, height: size.h } : undefined}>
          <canvas ref={canvasRef} className="ev-canvas" style={size ? { width: size.w, height: size.h } : undefined} />
          <Boxes record={record} page={page} others={others} mainRef={boxRef} />
          <div ref={textRef} className="textLayer" />
        </div>
        {!drawn && <Loading />}
      </div>
    </div>
  );
}
