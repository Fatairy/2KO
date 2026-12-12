import { Fragment, useEffect, useRef, useState } from 'react';
import { api, type CaseDetail, type Conflict, type Evidence, type Milestone } from './api';
import { Badge, SourceLink, domId, type Perform } from './components';
import { claimSourceLabel, claimStatusLabel, formatStampShort } from './format';
import { ClaimConflictsFor } from './claimConflicts';

interface ConflictsProps {
  detail: CaseDetail;
  busy: string | null;
  perform: Perform;
  applyCase: (next: CaseDetail) => void;
  evidenceById: Map<string, Evidence>;
}

export function ConflictsSection(props: ConflictsProps) {
  const ships = props.detail.conflicts.map((c) => c.shipmentId).filter((s): s is string => !!s);
  return (
    <>
      {props.detail.conflicts.map((c) => (
        <ConflictCard key={c.id} conflict={c} {...props} />
      ))}
      {/* Conflicts over claims (OC vs SAP, scan vs goods receipt) on this part; radar's shipment conflicts stay above. */}
      <ClaimConflictsFor materialId={props.detail.materialId} caseId={props.detail.id} skipShipments={ships} />
    </>
  );
}

const SOURCE_SUBJECT: Record<string, string> = {
  tracker: 'The logistics tracker',
  shipment_export: 'The ERP shipment export',
  purchase_order: 'The purchase order',
};

/** The two claims in plain words, built from the data rather than the server's reason string. */
function conflictIntro(claims: Milestone[], open: boolean): string {
  const parts = claims.map((c) => {
    const who = SOURCE_SUBJECT[c.source] ?? `The ${claimSourceLabel(c.source).toLowerCase()}`;
    const when = c.observedAt ? formatStampShort(c.observedAt) : 'no observation time';
    return `${who} says ${claimStatusLabel(c.status).toLowerCase()} (${when}).`;
  });
  return `${parts.join(' ')}${open ? ' Your choice records which status is current; it does not change the forecast.' : ''}`;
}

function claimLine(claim: Milestone): string {
  return `${claimSourceLabel(claim.source)}: ${claimStatusLabel(claim.status)}, ${claim.observedAt ? `observed ${formatStampShort(claim.observedAt)}` : 'observation time unknown'}`;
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
  const canSave = open && selected !== '' && reason.trim() !== '';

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
          {open ? `Two sources disagree about shipment ${conflict.shipmentId ?? '(not attributed)'}` : `Shipment ${conflict.shipmentId ?? '(not attributed)'}: status chosen`}
        </h3>
        <Badge tone={open ? 'warn' : 'ok'}>{open ? 'Choose the right status' : 'Status chosen'}</Badge>
      </header>
      <p>{conflictIntro(claims, open)}</p>

      <div className={`claims${claims.length === 2 ? ' claims-pair' : ''}`} role="list" aria-label="The two sources">
        {claims.map((claim, index) => {
          const chosen = conflict.selectedClaimId === claim.id;
          return (
            <Fragment key={claim.id}>
            {index === 1 && claims.length === 2 && (
              <span className="delta" aria-hidden="true">
                {claims[0].status === claims[1].status ? '=' : '≠'}
              </span>
            )}
            <div className={`claim${chosen ? ' claim-selected' : ''}`} role="listitem">
              <h4>{claimSourceLabel(claim.source)}</h4>
              <p className="claim-status">{claimStatusLabel(claim.status)}</p>
              <p className="muted small">{claim.observedAt ? `Observed ${formatStampShort(claim.observedAt)}` : 'Observation time unknown'}</p>
              {claim.evidenceIds.map((id) => {
                const item = evidenceById.get(id);
                return item ? (
                  <blockquote key={id} className="excerpt">
                    {item.excerpt}
                  </blockquote>
                ) : null;
              })}
              <p className="small">
                <SourceLink ids={claim.evidenceIds} title={claimSourceLabel(claim.source)} label="Open source" />
              </p>
              {chosen && <Badge tone="ok">Chosen</Badge>}
            </div>
            </Fragment>
          );
        })}
      </div>

      {open ? (
        <form className="stack" onSubmit={(e) => e.preventDefault()}>
          <fieldset className="choice-group">
            <legend>Which status is right for this shipment?</legend>
            {claims.map((claim) => {
              const inputId = domId('claim', claim.id);
              return (
                <div className="choice" key={claim.id}>
                  <input id={inputId} type="radio" name={domId('choice', conflict.id)} value={claim.id} checked={selected === claim.id} onChange={() => setSelected(claim.id)} />
                  <label htmlFor={inputId}>{claimLine(claim)}</label>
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
          <p className="muted small">
            {selected === '' ? 'Pick a source. ' : ''}
            {reason.trim() === '' ? 'Add a reason. ' : ''}
          </p>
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
