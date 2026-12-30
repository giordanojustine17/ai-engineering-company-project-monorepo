'use client';

import Link from 'next/link';
import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  INCIDENT_BRANCHES,
  INCIDENT_CATEGORIES,
  INCIDENT_ORIGINS,
  INCIDENT_STATUSES,
  IncidentApiError,
  getIncidentSummary,
  listIncidents,
  updateIncidentStatus,
  type IncidentBranch,
  type IncidentCategory,
  type IncidentOrigin,
  type IncidentRecord,
  type IncidentStatus,
  type IncidentSummary,
} from '../../../lib/incidents';
import { ProtectedPage } from '../../ProtectedPage';

const ALLOWED_TRANSITIONS: Record<IncidentStatus, readonly IncidentStatus[]> = {
  open: ['in_progress', 'discarded'],
  in_progress: ['resolved', 'discarded'],
  resolved: [],
  discarded: [],
};

const categoryLabels = new Map<string, string>(INCIDENT_CATEGORIES.map(({ value, label }) => [value, label]));
const statusLabels = new Map<string, string>(INCIDENT_STATUSES.map(({ value, label }) => [value, label]));
const originLabels = new Map<string, string>(INCIDENT_ORIGINS.map(({ value, label }) => [value, label]));
const branchLabels = new Map<string, string>(INCIDENT_BRANCHES.map(({ value, label }) => [value, label]));

function completeCounts<T extends string>(
  options: readonly { value: T; label: string }[],
  counts: Partial<Record<T, number>> | undefined,
) {
  return options.map(({ value, label }) => ({ label, count: counts?.[value] ?? 0 }));
}

function IncidentList() {
  const [incidents, setIncidents] = useState<IncidentRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [statusFilter, setStatusFilter] = useState<IncidentStatus | ''>('');
  const [originFilter, setOriginFilter] = useState<IncidentOrigin | ''>('');
  const [branchFilter, setBranchFilter] = useState<IncidentBranch | ''>('');
  const [updatingIds, setUpdatingIds] = useState<Set<number>>(() => new Set());
  const [rowErrors, setRowErrors] = useState<Record<number, string>>({});
  const [summary, setSummary] = useState<IncidentSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(true);
  const [summaryError, setSummaryError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setLoadError('');
    try {
      const records = await listIncidents();
      setIncidents([...records].sort((left, right) => {
        const dateDifference = Date.parse(right.created_at) - Date.parse(left.created_at);
        return dateDifference || right.id - left.id;
      }));
    } catch (error: unknown) {
      setLoadError(error instanceof IncidentApiError ? error.message : 'Unable to load incidents. Please try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  const loadSummary = useCallback(async () => {
    setSummaryLoading(true);
    setSummaryError('');
    try {
      setSummary(await getIncidentSummary());
    } catch (error: unknown) {
      setSummaryError(error instanceof IncidentApiError ? error.message : 'Unable to load incident summary. Please try again.');
    } finally {
      setSummaryLoading(false);
    }
  }, []);

  useEffect(() => { void load(); void loadSummary(); }, [load, loadSummary]);

  const visibleIncidents = useMemo(() => incidents.filter((incident) =>
    (!statusFilter || incident.status === statusFilter)
    && (!originFilter || incident.origin === originFilter)
    && (!branchFilter || incident.branch === branchFilter)),
  [incidents, statusFilter, originFilter, branchFilter]);

  async function changeStatus(incident: IncidentRecord, nextStatus: IncidentStatus) {
    if (!ALLOWED_TRANSITIONS[incident.status].includes(nextStatus) || updatingIds.has(incident.id)) return;
    const previousStatus = incident.status;
    setRowErrors((current) => ({ ...current, [incident.id]: '' }));
    setIncidents((current) => current.map((item) => item.id === incident.id ? { ...item, status: nextStatus } : item));
    setUpdatingIds((current) => new Set(current).add(incident.id));
    try {
      const saved = await updateIncidentStatus(incident.id, nextStatus);
      setIncidents((current) => current.map((item) => item.id === incident.id ? { ...item, ...saved } : item));
      void loadSummary();
    } catch (error: unknown) {
      setIncidents((current) => current.map((item) => item.id === incident.id ? { ...item, status: previousStatus } : item));
      const message = error instanceof Error ? error.message : 'Unable to update incident status. Please try again.';
      setRowErrors((current) => ({ ...current, [incident.id]: message }));
    } finally {
      setUpdatingIds((current) => {
        const next = new Set(current);
        next.delete(incident.id);
        return next;
      });
    }
  }

  return (
    <main className="main-content inventory-content">
      <header className="topbar">
        <span>Incidents <span className="breadcrumb-separator">/</span> Incident list</span>
        <span className="workspace-tag"><span className="online-dot" /> Internal workspace</span>
      </header>
      <div className="page-wrap">
        <section className="page-heading">
          <div>
            <div className="eyebrow">OPERATIONS · INCIDENTS</div>
            <h1>Incident list</h1>
            <p>Review and update incidents reported across Brasaland locations.</p>
          </div>
          <Link className="button button-primary heading-action" href="/backoffice/incidents/register">＋ Register incident</Link>
        </section>

        <section className="panel incident-summary-panel" aria-labelledby="incident-summary-heading">
          <div className="panel-heading">
            <div>
              <h2 id="incident-summary-heading">Incident summary</h2>
              <p>Total incidents and counts across all recorded values.</p>
            </div>
            {!summaryLoading && !summaryError && summary && <span className="record-count">{summary.total_incidents} total</span>}
          </div>
          {summaryLoading ? (
            <div className="incident-summary-state" role="status" aria-busy="true"><span className="spinner" /><span>Loading summary…</span></div>
          ) : summaryError ? (
            <div className="incident-summary-error" role="alert">
              <span>{summaryError}</span>
              <button className="button button-secondary incident-summary-retry" type="button" onClick={() => { void loadSummary(); }}>Retry summary</button>
            </div>
          ) : summary ? (
            <div className="incident-summary-content">
              <article className="incident-total-card"><span>Total incidents</span><strong>{summary.total_incidents}</strong></article>
              <div className="incident-summary-groups">
                <SummaryGroup title="By status" items={completeCounts(INCIDENT_STATUSES, summary.status_counts)} />
                <SummaryGroup title="By category" items={completeCounts(INCIDENT_CATEGORIES, summary.category_counts)} />
                <SummaryGroup title="By origin" items={completeCounts(INCIDENT_ORIGINS, summary.origin_counts)} />
                <SummaryGroup title="By branch" items={completeCounts(INCIDENT_BRANCHES, summary.branch_counts)} />
              </div>
            </div>
          ) : null}
        </section>

        <section className="panel incident-list-panel" aria-labelledby="incident-list-heading">
          <div className="panel-heading">
            <div>
              <h2 id="incident-list-heading">Incidents</h2>
              <p>Newest incidents appear first. Status changes follow the incident lifecycle.</p>
            </div>
            {!loading && !loadError && <span className="record-count">{visibleIncidents.length} shown</span>}
          </div>

          {!loadError && <div className="filters incident-filters" aria-label="Filter incidents">
            <label className="filter-control"><span>STATUS</span>
              <select aria-label="Filter by status" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value as IncidentStatus | '')}>
                <option value="">All statuses</option>
                {INCIDENT_STATUSES.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label className="filter-control"><span>ORIGIN</span>
              <select aria-label="Filter by origin" value={originFilter} onChange={(event) => setOriginFilter(event.target.value as IncidentOrigin | '')}>
                <option value="">All origins</option>
                {INCIDENT_ORIGINS.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label className="filter-control"><span>BRANCH</span>
              <select aria-label="Filter by branch" value={branchFilter} onChange={(event) => setBranchFilter(event.target.value as IncidentBranch | '')}>
                <option value="">All branches</option>
                {INCIDENT_BRANCHES.map(({ value, label }) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            {(statusFilter || originFilter || branchFilter) && <button className="clear-filters" type="button" onClick={() => {
              setStatusFilter(''); setOriginFilter(''); setBranchFilter('');
            }}>Clear filters</button>}
          </div>}

          {loading ? (
            <div className="state-message" role="status" aria-busy="true"><span className="spinner" /><p>Loading incidents…</p></div>
          ) : loadError ? (
            <div className="state-message incident-error-state" role="alert">
              <span className="state-icon">!</span><strong>Couldn’t load incidents</strong><p>{loadError}</p>
              <button className="button button-primary incident-touch-button" type="button" onClick={() => { void load(); }}>Retry</button>
            </div>
          ) : visibleIncidents.length === 0 ? (
            <div className="state-message" role="status">
              <span className="state-icon muted">–</span>
              <strong>{incidents.length === 0 ? 'No incidents yet' : 'No incidents match these filters'}</strong>
              <p>{incidents.length === 0 ? 'Registered incidents will appear here.' : 'Try clearing one or more filters.'}</p>
            </div>
          ) : (
            <div className="table-scroll">
              <table className="incident-table">
                <thead><tr><th scope="col">INCIDENT</th><th scope="col">CATEGORY</th><th scope="col">ORIGIN</th><th scope="col">BRANCH</th><th scope="col">STATUS</th><th scope="col">REPORTED</th></tr></thead>
                <tbody>
                  {visibleIncidents.map((incident) => {
                    const transitions = ALLOWED_TRANSITIONS[incident.status];
                    return <tr key={incident.id}>
                      <td className="incident-description-cell"><strong>{incident.title}</strong><span>{incident.description}</span></td>
                      <td>{categoryLabels.get(incident.category) ?? incident.category}</td>
                      <td>{originLabels.get(incident.origin) ?? incident.origin}</td>
                      <td>{branchLabels.get(incident.branch) ?? incident.branch}</td>
                      <td>
                        <span className={`incident-status-label status-${incident.status}`}>{statusLabels.get(incident.status) ?? incident.status}</span>
                        {transitions.length > 0 && <label className="incident-status-control">
                          <span className="sr-only">Update status for {incident.title}</span>
                          <select aria-label={`Update status for ${incident.title}`} value="" disabled={updatingIds.has(incident.id)}
                            onChange={(event) => { const value = event.target.value as IncidentStatus; if (value) void changeStatus(incident, value); }}>
                            <option value="">Update status</option>
                            {transitions.map((value) => <option key={value} value={value}>{statusLabels.get(value)}</option>)}
                          </select>
                        </label>}
                        {updatingIds.has(incident.id) && <span className="incident-saving" role="status">Saving…</span>}
                        {rowErrors[incident.id] && <span className="incident-row-error" role="alert">{rowErrors[incident.id]}</span>}
                      </td>
                      <td><time dateTime={incident.created_at}>{new Date(incident.created_at).toLocaleString()}</time></td>
                    </tr>;
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <footer className="page-footer">Brasaland Incident Manager <span>·</span> Internal use only</footer>
      </div>
    </main>
  );
}

function SummaryGroup({ title, items }: { title: string; items: Array<{ label: string; count: number }> }) {
  return <section className="incident-summary-group" aria-label={title}>
    <h3>{title}</h3>
    <ul>{items.map(({ label, count }) => <li key={label}><span>{label}</span><strong>{count}</strong></li>)}</ul>
  </section>;
}

export default function IncidentListPage() {
  return <ProtectedPage><IncidentList /></ProtectedPage>;
}
