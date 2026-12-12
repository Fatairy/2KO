import { useState } from 'react';
import { api, type CaseDetail, type Conflict, type Evidence, type Milestone } from './api';
import { Badge, EvidenceRefs, domId, type Perform } from './components';
import { claimSourceLabel, formatStamp } from './format';

interface ConflictsProps {
  detail: CaseDetail;
  busy: string | null;
  perform: Perform;
  applyCase: (next: CaseDetail) => void;
  evidenceById: Map<string, Evidence>;
}

export function ConflictsSection(props: ConflictsProps) {
  if (props.detail.conflicts.length === 0) {
    return <p className="muted">No shipment status conflicts for this material.</p>;
  }
  return (
    <>
      {props.detail.conflicts.map((c) => (
        <ConflictCard key={c.id} conflict={c} {...props} />
      ))}
    </>
  );
}

function ConflictCard({ conflict, detail, busy, perform, applyCase, evidenceById }: ConflictsProps & { conflict: Conflict }) {
  const [selected, setSelected] = useState<string>('');
  const [reason, setReason] = useState('');
  const idBase = domId('conflict', conflict.id);
  const open = conflict.status === 'open';
  const claims: Milestone[] = conflict.claims;
  const decisionEvents = detail.events.filter((e) => e.targetId === conflict.id);
  const savedDecision = decisionEvents.length > 0 ? decisionEvents[decisionEvents.length - 1] : null;
  const selectedClaim = claims.find((c) => c.id === conflict.selectedClaimId) ?? null;
  const canSave = open && selected !== '' && reason.trim() !== '';

  const save = async () => {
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
      'Status choice saved. Credited supply and the forecast are unchanged.',
    );
    if (r) {
      setReason('');
      applyCase(r.case);
    }
  };

  return (
    <article className="card" aria-labelledby={`${idBase}-title`}>
      <header className="card-head">
        <h3 id={`${idBase}-title`}>Shipment {conflict.shipmentId ?? '(not attributed)'}: status disagreement</h3>
        <Badge tone={open ? 'warn' : 'ok'}>{open ? 'Open: choose a status' : 'Status chosen'}</Badge>
      </header>
      <p>{conflict.reason}</p>

      <div className="claims" role="list" aria-label="Competing status claims">
        {claims.map((claim) => (
          <div className={`claim${conflict.selectedClaimId === claim.id ? ' claim-selected' : ''}`} role="listitem" key={claim.id}>
            <h4>{claimSourceLabel(claim.source)}</h4>
            <dl className="facts compact">
              <div>
                <dt>Status claimed</dt>
                <dd>{claim.status}</dd>
              </div>
              <div>
                <dt>Observed</dt>
                <dd>{claim.observedAt ? formatStamp(claim.observedAt) : 'Observation time unknown'}</dd>
              </div>
            </dl>
            <p className="small muted">Source rows</p>
            <EvidenceRefs ids={claim.evidenceIds} byId={evidenceById} />
            {claim.evidenceIds.map((id) => {
              const item = evidenceById.get(id);
              return item ? (
                <blockquote key={id} className="excerpt">
                  {item.excerpt}
                </blockquote>
              ) : null;
            })}
            {conflict.selectedClaimId === claim.id && <Badge tone="ok">Selected status</Badge>}
          </div>
        ))}
      </div>

      {open ? (
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <fieldset className="choice-group">
            <legend>Status to keep for this shipment</legend>
            {claims.map((claim) => {
              const inputId = domId('claim', claim.id);
              return (
                <div className="choice" key={claim.id}>
                  <input id={inputId} type="radio" name={domId('choice', conflict.id)} value={claim.id} checked={selected === claim.id} onChange={() => setSelected(claim.id)} />
                  <label htmlFor={inputId}>
                    {claimSourceLabel(claim.source)}: {claim.status}, {claim.observedAt ? `observed ${formatStamp(claim.observedAt)}` : 'observation time unknown'}
                  </label>
                </div>
              );
            })}
          </fieldset>
          <div className="field-block">
            <label htmlFor={`${idBase}-reason`}>Reason (required)</label>
            <textarea id={`${idBase}-reason`} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <div className="actions">
            <button type="button" className="btn primary" disabled={!canSave || busy !== null} onClick={() => void save()}>
              Save status choice
            </button>
          </div>
          <p className="muted small">This choice records which status is current. It does not change credited supply or the forecast.</p>
        </form>
      ) : (
        <div className="stack">
          <p>
            Selected: <strong>{selectedClaim ? `${claimSourceLabel(selectedClaim.source)}, ${selectedClaim.status}` : conflict.selectedClaimId ?? '-'}</strong>
          </p>
          {savedDecision && (
            <p className="small">
              Saved by {savedDecision.actor} at {formatStamp(savedDecision.at)}. Reason: {savedDecision.reason}
            </p>
          )}
          <p className="muted small">This choice does not change credited supply. A different choice cannot be saved for this conflict version.</p>
        </div>
      )}
    </article>
  );
}
