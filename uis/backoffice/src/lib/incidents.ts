import { authenticatedFetch } from '../auth';

export const INCIDENT_CATEGORIES = [
  { value: 'equipment_failure', label: 'Equipment failure' },
  { value: 'supply_issue', label: 'Supply issue' },
  { value: 'customer_complaint', label: 'Customer complaint' },
  { value: 'staff_issue', label: 'Staff issue' },
  { value: 'facility_issue', label: 'Facility issue' },
  { value: 'pos_system', label: 'POS system' },
  { value: 'delivery_issue', label: 'Delivery issue' },
  { value: 'other', label: 'Other' },
] as const;

export const INCIDENT_STATUSES = [
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'discarded', label: 'Discarded' },
] as const;

export const INCIDENT_ORIGINS = [
  { value: 'customer', label: 'Customer' },
  { value: 'branch', label: 'Branch' },
  { value: 'internal', label: 'Internal' },
] as const;

export const INCIDENT_BRANCHES = [
  { value: 'central', label: 'Central (Medellín / Miami)' },
  { value: 'medellin_centro', label: 'Medellín Centro' },
  { value: 'medellin_laureles', label: 'Medellín Laureles' },
  { value: 'medellin_envigado', label: 'Medellín Envigado' },
  { value: 'medellin_bello', label: 'Medellín Bello' },
  { value: 'medellin_itagui', label: 'Medellín Itagüí' },
  { value: 'bogota_chapinero', label: 'Bogotá Chapinero' },
  { value: 'bogota_usaquen', label: 'Bogotá Usaquén' },
  { value: 'cali_granada', label: 'Cali Granada' },
  { value: 'barranquilla_norte', label: 'Barranquilla Norte' },
  { value: 'miami_doral', label: 'Miami Doral' },
  { value: 'miami_hialeah', label: 'Miami Hialeah' },
  { value: 'miami_kendall', label: 'Miami Kendall' },
  { value: 'orlando_international', label: 'Orlando International Drive' },
  { value: 'fort_lauderdale', label: 'Fort Lauderdale' },
] as const;

export type IncidentCategory = (typeof INCIDENT_CATEGORIES)[number]['value'];
export type IncidentStatus = (typeof INCIDENT_STATUSES)[number]['value'];
export type IncidentOrigin = (typeof INCIDENT_ORIGINS)[number]['value'];
export type IncidentBranch = (typeof INCIDENT_BRANCHES)[number]['value'];

export interface IncidentCreatePayload {
  title: string;
  description: string;
  category: IncidentCategory;
  status: IncidentStatus;
  origin: IncidentOrigin;
  branch: IncidentBranch;
}

export interface IncidentRecord extends IncidentCreatePayload {
  id: number;
  created_at: string;
  updated_at: string;
}

export interface IncidentSummary {
  total_incidents: number;
  status_counts: Record<IncidentStatus, number>;
  category_counts: Record<IncidentCategory, number>;
  origin_counts: Record<IncidentOrigin, number>;
  branch_counts: Record<IncidentBranch, number>;
}

export type IncidentListFilters = Partial<Pick<IncidentCreatePayload, 'status' | 'origin' | 'branch'>>;

export type IncidentField = keyof IncidentCreatePayload;
export type IncidentFieldErrors = Partial<Record<IncidentField, string>>;

const FIELD_LABELS: Record<IncidentField, string> = {
  title: 'Title',
  description: 'Description',
  category: 'Category',
  status: 'Status',
  origin: 'Origin',
  branch: 'Branch',
};

export class IncidentApiError extends Error {
  constructor(
    message: string,
    readonly fieldErrors: IncidentFieldErrors = {},
    readonly status?: number,
  ) {
    super(message);
    this.name = 'IncidentApiError';
  }
}

function responseDetail(body: unknown): string {
  if (isRecord(body) && typeof body.detail === 'string' && body.detail.trim()) return body.detail;
  return 'The incident service could not complete the request. Please try again.';
}

async function readJsonResponse(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    return null;
  }
}

/** Fetch incident rows using any combination of supported list filters. */
export async function listIncidents(filters: IncidentListFilters = {}): Promise<IncidentRecord[]> {
  const query = new URLSearchParams();
  if (filters.status) query.set('status', filters.status);
  if (filters.origin) query.set('origin', filters.origin);
  if (filters.branch) query.set('branch', filters.branch);
  const suffix = query.size ? `?${query.toString()}` : '';

  let response: Response;
  try {
    response = await authenticatedFetch(`/api/incidents${suffix}`);
  } catch {
    throw new IncidentApiError('Unable to reach the incident service. Check your connection and try again.');
  }
  const body = await readJsonResponse(response);
  if (!response.ok) throw new IncidentApiError(responseDetail(body), {}, response.status);
  if (!Array.isArray(body)) throw new IncidentApiError('The incident service returned an unexpected response. Please retry.');
  return body as IncidentRecord[];
}

/** Fetch incident totals and complete category counts from the protected API. */
export async function getIncidentSummary(): Promise<IncidentSummary> {
  let response: Response;
  try {
    response = await authenticatedFetch('/api/incidents/summary');
  } catch {
    throw new IncidentApiError('Unable to reach the incident summary. Check your connection and try again.');
  }
  const body = await readJsonResponse(response);
  if (!response.ok) throw new IncidentApiError(responseDetail(body), {}, response.status);
  if (!isRecord(body) || typeof body.total_incidents !== 'number'
    || !isRecord(body.status_counts) || !isRecord(body.category_counts)
    || !isRecord(body.origin_counts) || !isRecord(body.branch_counts)) {
    throw new IncidentApiError('The incident summary returned an unexpected response. Please retry.');
  }
  return body as unknown as IncidentSummary;
}

/** Request one lifecycle transition through the protected API. */
export async function updateIncidentStatus(
  incidentId: number,
  status: IncidentStatus,
): Promise<IncidentRecord> {
  let response: Response;
  try {
    response = await authenticatedFetch(`/api/incidents/${incidentId}/status`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status }),
    });
  } catch {
    throw new IncidentApiError('Unable to reach the incident service. Check your connection and try again.');
  }
  const body = await readJsonResponse(response);
  if (!response.ok) throw new IncidentApiError(responseDetail(body), {}, response.status);
  if (!isRecord(body) || typeof body.id !== 'number') {
    throw new IncidentApiError('The incident service returned an unexpected response. Please retry.');
  }
  return body as unknown as IncidentRecord;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function readableFieldMessage(field: IncidentField, message: string): string {
  if (/field required|required/i.test(message)) return `${FIELD_LABELS[field]} is required.`;
  return `${FIELD_LABELS[field]}: ${message}`;
}

/** Converts FastAPI/Pydantic validation details into errors adjacent to form fields. */
export function incidentValidationErrors(detail: unknown): IncidentFieldErrors {
  if (!Array.isArray(detail)) return {};
  const errors: IncidentFieldErrors = {};
  for (const item of detail) {
    if (!isRecord(item) || !Array.isArray(item.loc) || typeof item.msg !== 'string') continue;
    const field = item.loc.find((part): part is IncidentField =>
      typeof part === 'string' && Object.hasOwn(FIELD_LABELS, part));
    if (field && !errors[field]) errors[field] = readableFieldMessage(field, item.msg);
  }
  return errors;
}

function messageFromDetail(detail: unknown): string {
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail.flatMap((item) =>
      isRecord(item) && typeof item.msg === 'string' ? [item.msg] : []);
    if (messages.length) return messages.join(' ');
  }
  return 'Please check the incident details and try again.';
}

/** Send a protected incident creation request to the existing API proxy. */
export async function createIncident(payload: IncidentCreatePayload): Promise<void> {
  let response: Response;
  try {
    response = await authenticatedFetch('/api/incidents', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  } catch {
    throw new IncidentApiError('Unable to reach the incident service. Check your connection and try again.');
  }

  let body: unknown = null;
  try {
    body = await response.json();
  } catch {
    // A non-JSON response is handled below with a safe, readable fallback.
  }

  if (!response.ok) {
    const detail = isRecord(body) ? body.detail : undefined;
    const fieldErrors = incidentValidationErrors(detail);
    throw new IncidentApiError(
      messageFromDetail(detail),
      fieldErrors,
      response.status,
    );
  }
}