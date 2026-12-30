import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { clearAccessToken, setAccessToken } from '../src/auth';
import IncidentListPage from '../src/app/backoffice/incidents/page';
import { INCIDENT_BRANCHES, INCIDENT_CATEGORIES, INCIDENT_ORIGINS, INCIDENT_STATUSES, type IncidentRecord } from '../src/lib/incidents';

jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));
jest.mock('../src/app/ProtectedPage', () => ({
  ProtectedPage: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const records: IncidentRecord[] = [
  {
    id: 11, title: 'Latest freezer issue', description: 'Cooling failure at the store.', category: 'equipment_failure',
    status: 'open', origin: 'branch', branch: 'medellin_centro', created_at: '2026-03-05T10:00:00Z', updated_at: '2026-03-05T10:00:00Z',
  },
  {
    id: 10, title: 'Customer delivery concern', description: 'A delivery arrived late.', category: 'delivery_issue',
    status: 'in_progress', origin: 'customer', branch: 'bogota_chapinero', created_at: '2026-03-04T10:00:00Z', updated_at: '2026-03-04T10:00:00Z',
  },
  {
    id: 9, title: 'Resolved POS issue', description: 'Register restarted.', category: 'pos_system',
    status: 'resolved', origin: 'branch', branch: 'medellin_centro', created_at: '2026-03-03T10:00:00Z', updated_at: '2026-03-03T10:00:00Z',
  },
];

const summary = {
  total_incidents: 3,
  status_counts: { open: 1, in_progress: 1, resolved: 1, discarded: 0 },
  category_counts: { equipment_failure: 1, supply_issue: 0, customer_complaint: 0, staff_issue: 0, facility_issue: 0, pos_system: 1, delivery_issue: 1, other: 0 },
  origin_counts: { customer: 1, branch: 2, internal: 0 },
  branch_counts: { central: 0, medellin_centro: 2, medellin_laureles: 0, medellin_envigado: 0, medellin_bello: 0, medellin_itagui: 0, bogota_chapinero: 1, bogota_usaquen: 0, cali_granada: 0, barranquilla_norte: 0, miami_doral: 0, miami_hialeah: 0, miami_kendall: 0, orlando_international: 0, fort_lauderdale: 0 },
};

const originalFetch = globalThis.fetch;
let container: HTMLDivElement;
let root: Root;
let requests: Array<{ url: string; init?: RequestInit }>;

function response(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status >= 400 ? 'Request failed' : 'OK',
    json: async () => body,
  } as Response;
}

function configureFetch(handler: (url: string, init?: RequestInit) => Promise<Response>): void {
  requests = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    requests.push({ url, init });
    return handler(url, init);
  }) as jest.MockedFunction<typeof fetch>;
}

async function renderPage(): Promise<void> {
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(<IncidentListPage />);
    await Promise.resolve();
    await Promise.resolve();
  });
}

function select(label: string): HTMLSelectElement {
  const element = container.querySelector<HTMLSelectElement>(`select[aria-label="${label}"]`);
  if (!element) throw new Error(`Could not find select ${label}`);
  return element;
}

async function choose(label: string, value: string): Promise<void> {
  await act(async () => {
    const element = select(label);
    Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set?.call(element, value);
    element.dispatchEvent(new Event('change', { bubbles: true }));
  });
}

beforeAll(() => {
  (globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  setAccessToken('incident-list-test-token');
  configureFetch(async (url) => response(url.endsWith('/summary') ? summary : records));
});

afterEach(async () => {
  if (root) await act(async () => root.unmount());
  container?.remove();
  clearAccessToken();
  globalThis.fetch = originalFetch;
  jest.restoreAllMocks();
});

test('loads newest-first and displays readable category and branch labels', async () => {
  await renderPage();
  expect(requests[0].url).toBe('/api/incidents');
  expect(new Headers(requests[0].init?.headers).get('Authorization')).toBe('Bearer incident-list-test-token');
  const titles = Array.from(container.querySelectorAll('.incident-description-cell strong')).map((item) => item.textContent);
  expect(titles).toEqual(['Latest freezer issue', 'Customer delivery concern', 'Resolved POS issue']);
  expect(container.textContent).toContain('Equipment failure');
  expect(container.textContent).toContain('Medellín Centro');
  expect(container.querySelector('a[href="/backoffice/incidents/register"]')?.textContent).toContain('Register incident');
});

test('loads summary totals and readable counts including zeros for every allowed value', async () => {
  await renderPage();
  expect(requests.some(({ url }) => url === '/api/incidents/summary')).toBe(true);
  const summaryRequest = requests.find(({ url }) => url === '/api/incidents/summary');
  expect(new Headers(summaryRequest?.init?.headers).get('Authorization')).toBe('Bearer incident-list-test-token');
  expect(container.querySelector('.incident-total-card')?.textContent).toContain('3');
  expect(container.querySelector('[aria-label="By status"]')?.textContent).toContain('Discarded0');
  expect(container.querySelector('[aria-label="By category"]')?.textContent).toContain('Supply issue0');
  expect(container.querySelector('[aria-label="By origin"]')?.textContent).toContain('Internal0');
  expect(container.querySelector('[aria-label="By branch"]')?.textContent).toContain('Central (Medellín / Miami)0');
  expect(container.querySelectorAll('[aria-label="By status"] li')).toHaveLength(INCIDENT_STATUSES.length);
  expect(container.querySelectorAll('[aria-label="By category"] li')).toHaveLength(INCIDENT_CATEGORIES.length);
  expect(container.querySelectorAll('[aria-label="By origin"] li')).toHaveLength(INCIDENT_ORIGINS.length);
  expect(container.querySelectorAll('[aria-label="By branch"] li')).toHaveLength(INCIDENT_BRANCHES.length);
});

test('combines status, origin, and branch filters', async () => {
  await renderPage();
  await choose('Filter by status', 'open');
  await choose('Filter by origin', 'branch');
  await choose('Filter by branch', 'medellin_centro');
  expect(Array.from(container.querySelectorAll('.incident-description-cell strong')).map((item) => item.textContent))
    .toEqual(['Latest freezer issue']);
  expect(container.querySelector('button.clear-filters')).toBeTruthy();
});

test('offers only permitted transitions and updates status optimistically on success', async () => {
  let resolveUpdate: ((value: Response) => void) | undefined;
  configureFetch(async (url) => url.endsWith('/summary') ? response(summary)
    : url.endsWith('/api/incidents') ? response(records)
      : new Promise<Response>((resolve) => { resolveUpdate = resolve; }));
  await renderPage();
  const update = select('Update status for Latest freezer issue');
  expect(Array.from(update.options).map((option) => option.value)).toEqual(['', 'in_progress', 'discarded']);
  await choose('Update status for Latest freezer issue', 'in_progress');
  expect(container.querySelector('.status-in_progress')?.textContent).toBe('In progress');
  expect(container.textContent).toContain('Saving…');
  const updateRequest = requests.find(({ url }) => url === '/api/incidents/11/status');
  expect(updateRequest?.init?.method).toBe('PATCH');
  expect(JSON.parse(String(updateRequest?.init?.body))).toEqual({ status: 'in_progress' });
  await act(async () => {
    resolveUpdate?.(response({ ...records[0], status: 'in_progress', updated_at: '2026-03-05T11:00:00Z' }));
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(container.querySelector('.status-in_progress')?.textContent).toBe('In progress');
  expect(container.textContent).not.toContain('Saving…');
  expect(requests.filter(({ url }) => url.endsWith('/summary'))).toHaveLength(2);
});

test('rolls back an optimistic status on update failure and shows the error', async () => {
  let rejectUpdate: ((value: Response) => void) | undefined;
  configureFetch(async (url) => url.endsWith('/summary') ? response(summary)
    : url.endsWith('/api/incidents') ? response(records)
      : new Promise<Response>((resolve) => { rejectUpdate = resolve; }));
  await renderPage();
  await choose('Update status for Latest freezer issue', 'discarded');
  expect(container.querySelector('.status-discarded')?.textContent).toBe('Discarded');
  await act(async () => {
    rejectUpdate?.(response({ detail: 'Transition rejected' }, 400));
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(container.querySelector('.status-open')?.textContent).toBe('Open');
  expect(container.querySelector('[role="alert"]')?.textContent).toContain('Transition rejected');
});

test('shows a loading state while the list request is pending', async () => {
  let resolveList: ((value: Response) => void) | undefined;
  configureFetch(async (url) => url.endsWith('/summary') ? response(summary)
    : new Promise<Response>((resolve) => { resolveList = resolve; }));
  await renderPage();
  expect(container.querySelector('[role="status"]')?.textContent).toContain('Loading incidents');
  expect(container.querySelector('[aria-busy="true"]')).toBeTruthy();
  await act(async () => {
    resolveList?.(response([]));
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(container.textContent).toContain('No incidents yet');
});

test('shows an empty state when there are no records', async () => {
  configureFetch(async (url) => url.endsWith('/summary') ? response({ ...summary, total_incidents: 0,
    status_counts: { open: 0, in_progress: 0, resolved: 0, discarded: 0 },
    category_counts: Object.fromEntries(INCIDENT_CATEGORIES.map(({ value }) => [value, 0])),
    origin_counts: Object.fromEntries(INCIDENT_ORIGINS.map(({ value }) => [value, 0])),
    branch_counts: Object.fromEntries(INCIDENT_BRANCHES.map(({ value }) => [value, 0])),
  }) : response([]));
  await renderPage();
  expect(container.textContent).toContain('No incidents yet');
  expect(container.querySelector('[role="status"]')).toBeTruthy();
});

test('shows load errors and retries successfully', async () => {
  let attempts = 0;
  configureFetch(async (url) => {
    if (url.endsWith('/summary')) return response(summary);
    attempts += 1;
    return attempts === 1 ? response({ detail: 'Service temporarily unavailable' }, 503) : response(records);
  });
  await renderPage();
  expect(container.querySelector('[role="alert"]')?.textContent).toContain('Service temporarily unavailable');
  const retry = Array.from(container.querySelectorAll('button')).find((button) => button.textContent === 'Retry');
  expect(retry).toBeTruthy();
  await act(async () => {
    retry?.click();
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(attempts).toBe(2);
  expect(container.querySelectorAll('.incident-description-cell strong')).toHaveLength(3);
});

test('summary loading is independent of the incident list', async () => {
  let resolveSummary: ((value: Response) => void) | undefined;
  configureFetch(async (url) => url.endsWith('/summary')
    ? new Promise<Response>((resolve) => { resolveSummary = resolve; })
    : response(records));
  await renderPage();
  expect(container.querySelector('[aria-busy="true"]')?.textContent).toContain('Loading summary');
  expect(container.querySelectorAll('.incident-description-cell strong')).toHaveLength(3);
  await act(async () => {
    resolveSummary?.(response(summary));
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(container.querySelector('.incident-total-card')?.textContent).toContain('3');
});

test('summary error and retry do not interrupt the incident list', async () => {
  let attempts = 0;
  configureFetch(async (url) => {
    if (!url.endsWith('/summary')) return response(records);
    attempts += 1;
    return attempts === 1 ? response({ detail: 'Summary temporarily unavailable' }, 503) : response(summary);
  });
  await renderPage();
  expect(container.querySelector('[role="alert"]')?.textContent).toContain('Summary temporarily unavailable');
  expect(container.querySelectorAll('.incident-description-cell strong')).toHaveLength(3);
  expect(requests.filter(({ url }) => url.endsWith('/api/incidents')).length).toBe(1);
  const retry = Array.from(container.querySelectorAll('button')).find((button) => button.textContent === 'Retry summary');
  expect(retry).toBeTruthy();
  await act(async () => {
    retry?.click();
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(attempts).toBe(2);
  expect(container.querySelector('.incident-total-card')?.textContent).toContain('3');
  expect(container.querySelectorAll('.incident-description-cell strong')).toHaveLength(3);
  expect(requests.filter(({ url }) => url.endsWith('/api/incidents')).length).toBe(1);
});
