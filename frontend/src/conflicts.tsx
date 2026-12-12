import { Fragment, useEffect, useRef, useState } from 'react';
import { api, type CaseDetail, type Conflict, type Evidence, type Milestone } from './api';
import { Badge, SourceLink, domId, type Perform } from './components';
import { claimSourceLabel, claimStatusLabel, formatStampShort } from './format';

interface ConflictsProps {
  detail: CaseDetail;
  busy: string | null;
  perform: Perform;
  applyCase: (next: CaseDetail) => void;
  evidenceById: Map<string, Evidence>;
}

export function ConflictsSection(props: ConflictsProps) {
  if (props.detail.conflicts.length === 0) return null;
  const conflicts = [...props.detail.conflicts].sort((a, b) => Number(b.status === 'open') - Number(a.status === 'open'));
  return (
    <>
      {conflicts.map((c) => (
        <ConflictCard key={c.id} conflict={c} {...props} />
      ))}
    </>
  );
}

function ConflictCard({ conflict, detail, busy, perform, applyCase, evidenceById }: ConflictsProps & { conflict: Conflict }) {
  const [selected, setSelected] = useState<string>('');
  const [reason, setReason] = useState('');
  const [justSaved, setJustSaved] = useState(false);
  const resultRef = useRef<HTMLHeadingElement>(null);
  const idBase = domId('conflict', conflict.id);
  const open = conflict.status === 'open';
  const claims: Milestone[] = conflict.claims;
  const decisionEvents = detail.events.filter((e) => e.targetId === conflict.id);
  const savedDecision = decisionEvents.length > 0 ? decisionEvents[decisionEvents.length - 1] : null;
  const selectedClaim = claims.find((c) => c.id === conflict.selectedClaimId) ?? null;
  const canSave = open && claims.some((claim) => claim.id === selected) && reason.trim() !== '';

  // After saving, the result heading takes focus so the outcome is announced where the form was.
  useEffect(() => {
    if (justSaved && !open) {
      resultRef.current?.focus({ preventScroll: true });
      setJustSaved(false);
    }
  }, [justSaved, open]);

  const save = async () => {
    const chosen = claims.find((c) => c.id === selected);
    const r = await perform(
      `conflict-${conflict.id}`,
      (t) =>
        api.submitReview(
          detail.id,
          {
            expectedRevision: detail.revision,
            reason: reason.trim(),
            targetType: 'conflict',
            decision: 'select_status',
            targetId: conflict.id,
            selectedClaimId: selected,
          },
          t,
        ),
      `You chose the ${chosen ? claimSourceLabel(chosen.source) : 'status'}. This does not change the forecast.`,
    );
    if (r) {
      setReason('');
      setJustSaved(true);
      applyCase(r.case);
    }
  };

  return (
    <section className="panel conflict" aria-labelledby={`${idBase}-title`}>
      <header className="card-head">
        <h3 id={`${idBase}-title`} tabIndex={-1} ref={resultRef}>
          {open ? `Verify shipment ${conflict.shipmentId ?? '(not attributed)'}` : `Shipment ${conflict.shipmentId ?? '(not attributed)'}: status chosen`}
        </h3>
      </header>
      {open && <p className="muted">Compare the latest reports and select the source you trust. Saving records the status without changing stock.</p>}

      <div
        className={`claims${claims.length === 2 ? ' claims-pair' : ''}`}
        role={open ? 'radiogroup' : 'group'}
        aria-label={open ? 'Shipment status' : 'Shipment sources'}
      >
        {claims.map((claim, index) => {
          const chosen = (open ? selected : conflict.selectedClaimId) === claim.id;
          const inputId = `${idBase}-claim-${index}`;
          return (
            <Fragment key={claim.id}>
              {index === 1 && claims.length === 2 && (
                <span className="delta" aria-hidden="true">
                  {claims[0].status === claims[1].status ? '=' : '≠'}
                </span>
              )}
              <div className={`claim${open ? ' claim-option' : ''}${chosen ? ' claim-selected' : ''}`}>
                {open && (
                  <>
                    <input
                      id={inputId}
                      className="sr-only"
                      type="radio"
                      name={`${idBase}-status`}
                      value={claim.id}
                      checked={chosen}
                      disabled={busy !== null}
                      aria-labelledby={`${inputId}-source ${inputId}-status`}
                      aria-describedby={`${inputId}-time`}
                      onChange={() => setSelected(claim.id)}
                    />
                    <label htmlFor={inputId} className="claim-hit-area"><span className="claim-indicator" aria-hidden="true" /></label>
                  </>
                )}
                <h4 id={`${inputId}-source`}>{claimSourceLabel(claim.source)}</h4>
                <p id={`${inputId}-status`} className="claim-status">{claimStatusLabel(claim.status)}</p>
                <p id={`${inputId}-time`} className="muted small">{claim.observedAt ? `Observed ${formatStampShort(claim.observedAt)}` : 'Observation time unknown'}</p>
                {claim.evidenceIds.map((id) => {
                  const item = evidenceById.get(id);
                  return item ? <blockquote key={id} className="excerpt">{item.excerpt}</blockquote> : null;
                })}
                {claim.evidenceIds.length > 0 && (
                  <p className="claim-source small">
                    <SourceLink ids={claim.evidenceIds} title={claimSourceLabel(claim.source)} label="Open source" />
                  </p>
                )}
                {!open && chosen && <Badge tone="ok">Chosen</Badge>}
              </div>
            </Fragment>
          );
        })}
      </div>

      {open ? (
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <div className="field-block">
            <label htmlFor={`${idBase}-reason`}>Reason (required)</label>
            <textarea id={`${idBase}-reason`} required placeholder="Why is this source more reliable?" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <div className="actions">
            <button type="button" className="btn primary" disabled={!canSave || busy !== null} onClick={() => void save()}>
              Save status choice
            </button>
          </div>
        </form>
      ) : (
        <div className="stack">
          <p>
            You chose the <strong>{selectedClaim ? `${claimSourceLabel(selectedClaim.source)} (${claimStatusLabel(selectedClaim.status).toLowerCase()})` : conflict.selectedClaimId ?? '-'}</strong>. This does not change the forecast.
          </p>
          {savedDecision && (
            <p className="small">
              Chosen by {savedDecision.actor}, {formatStampShort(savedDecision.at)}. Reason: {savedDecision.reason}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
