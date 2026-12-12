import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { evidenceApi, failureOf, type SourceFailure } from '../api';
import { Boxes, centreIn, Loading, Problem, quoteMissing, useWidth, Warn, ZoomControls } from '../parts';
import type { AdapterProps } from '../registry';

const urls = new Map<string, Promise<string>>();
function imageUrl(docId: string): Promise<string> {
  let p = urls.get(docId);
  if (!p) {
    p = evidenceApi.file(docId).then((buf) => URL.createObjectURL(new Blob([buf])));
    p.catch(() => urls.delete(docId));
    urls.set(docId, p);
  }
  return p;
}

/** The zoom at which the box takes about 40 % of the visible width (never below the whole scan). */
function boxZoom(bbox: [number, number, number, number] | null): number {
  if (!bbox) return 1;
  const w = Math.max(0.02, bbox[2] - bbox[0]);
  return Math.min(4, Math.max(1, +(0.4 / w).toFixed(2)));
}

/** A receiving scan as a plain image, zoomed to the box, with the OCR confidence on the box. */
export function ImageView({ record }: AdapterProps) {
  const e = record.evidence;
  const loc = e.locator?.kind === 'page_box' ? e.locator : null;
  const missing = quoteMissing(e);
  const docId = record.document?.id ?? null;
  const [url, setUrl] = useState<string | null>(null);
  const [failure, setFailure] = useState<SourceFailure | null>(null);
  const initial = missing ? 1 : boxZoom(loc?.bbox ?? null);
  const [zoom, setZoom] = useState(initial);
  const [loaded, setLoaded] = useState(false);
  const [scrollerRef, width] = useWidth<HTMLDivElement>();
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!docId) return;
    let live = true;
    imageUrl(docId).then(
      (u) => live && setUrl(u),
      (err) => live && setFailure(failureOf(err)),
    );
    return () => {
      live = false;
    };
  }, [docId]);

  // Keep the box in the middle whenever the zoom or the panel width changes.
  useLayoutEffect(() => {
    if (loaded) centreIn(scrollerRef.current, boxRef.current);
  }, [loaded, zoom, width, scrollerRef]);

  if (!docId) return <Problem failure={{ kind: 'not_found' }} record={record} />;
  if (failure) return <Problem failure={failure} record={record} />;
  const tag = loc?.ocrConf != null ? `OCR ${loc.ocrConf.toFixed(2)}` : undefined;

  return (
    <div className="ev-image">
      {missing && <Warn>Quote not found on the scan: nothing is marked. The claim needs review.</Warn>}
      <div className="ev-tools">
        <ZoomControls
          zoom={zoom}
          setZoom={setZoom}
          min={1}
          max={6}
          extra={
            <>
              <button type="button" className="ev-tool ev-tool-text" onClick={() => setZoom(1)} aria-pressed={zoom === 1}>
                Whole scan
              </button>
              {!missing && loc && (
                <button type="button" className="ev-tool ev-tool-text" onClick={() => setZoom(initial)} aria-pressed={zoom === initial}>
                  The value
                </button>
              )}
            </>
          }
        />
      </div>
      <div className="ev-scroll ev-scroll-page" ref={scrollerRef}>
        <div className="ev-page" style={{ width: width ? Math.max(0, width - 2) * zoom : undefined }}>
          {url && <img src={url} alt={`Scan ${e.file.split('/').pop()}`} className="ev-img" onLoad={() => setLoaded(true)} />}
          {loaded && <Boxes record={record} page={loc?.page ?? 1} tag={tag} mainRef={boxRef} />}
        </div>
        {!loaded && <Loading label="Loading the scan…" />}
      </div>
    </div>
  );
}
