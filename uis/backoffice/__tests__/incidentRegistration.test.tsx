import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { clearAccessToken, setAccessToken } from '../src/auth';
import IncidentRegistrationPage from '../src/app/backoffice/incidents/register/page';
import {
  createIncident,
  INCIDENT_BRANCHES,
  INCIDENT_CATEGORIES,
  INCIDENT_ORIGINS,
  INCIDENT_STATUSES,
} from '../src/lib/incidents';

jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));
jest.mock('../src/app/ProtectedPage', () => ({
  ProtectedPage: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const originalFetch = globalThis.fetch;
let container: HTMLDivElement;
let root: Root;
let requests: Array<{ url: string; init?: RequestInit }>;

function response(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 400 ? 'Bad Request' : 'OK',
    json: async () => body,
  } as Response;
}

async function renderPage(): Promise<void> {
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(<IncidentRegistrationPage />);
    await Promise.resolve();
  });
}

function field(id: string): HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement {
  const found = container.querySelector(`#${id}`);
  if (!found) throw new Error(`Could not find #${id}`);
  return found as HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
}

function changeField(id: string, value: string): void {
  const element = field(id);
  const prototype = element instanceof HTMLSelectElement ? HTMLSelectElement.prototype
    : element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
  Object.getOwnPropertyDescriptor(prototype, 'value')?.set?.call(element, value);
  element.dispatchEvent(new Event(element instanceof HTMLSelectElement ? 'change' : 'input', { bubbles: true }));
}

async function submitForm(): Promise<void> {
  const form = container.querySelector('form');
  if (!form) throw new Error('Could not find registration form');
  await act(async () => {
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await Promise.resolve();
    await Promise.resolve();
  });
}

function configureFetch(handler: (url: string, init?: RequestInit) => Promise<Response>): void {
  requests = [];
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    requests.push({ url, init });
    return handler(url, init);
  }) as jest.MockedFunction<typeof fetch>;
}

async function fillValidForm(): Promise<void> {
  await act(async () => {
    changeField('incident-title', '  Broken freezer  ');
    changeField('incident-description', '  Freezer stopped cooling during service.  ');
    changeField('incident-category', 'equipment_failure');
    changeField('incident-origin', 'branch');
    changeField('incident-branch', 'medellin_centro');
  });
}

beforeAll(() => {
  (globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  setAccessToken('incident-test-token');
  configureFetch(async () => response({ id: 'incident-id', created_at: '2026-01-01T00:00:00Z' }));
});

afterEach(async () => {
  if (root) await act(async () => root.unmount());
  container?.remove();
  clearAccessToken();
  globalThis.fetch = originalFetch;
  jest.restoreAllMocks();
});

test('incident dropdowns contain all allowed values and status defaults to open', async () => {
  await renderPage();
  expect(field('incident-status').value).toBe('open');
  expect(Array.from(field('incident-category').querySelectorAll('option')).map((option) => option.value).filter(Boolean))
    .toEqual(INCIDENT_CATEGORIES.map(({ value }) => value));
  expect(Array.from(field('incident-status').querySelectorAll('option')).map((option) => option.value))
    .toEqual(INCIDENT_STATUSES.map(({ value }) => value));
  expect(Array.from(field('incident-origin').querySelectorAll('option')).map((option) => option.value).filter(Boolean))
    .toEqual(INCIDENT_ORIGINS.map(({ value }) => value));
  expect(Array.from(field('incident-branch').querySelectorAll('option')).map((option) => option.value).filter(Boolean))
    .toEqual(INCIDENT_BRANCHES.map(({ value }) => value));
  expect(container.textContent).toContain('Central (Medellín / Miami)');
});

test('branch stays visible and is highlighted for branch origin', async () => {
  await renderPage();
  expect(field('incident-branch')).toBeTruthy();
  expect(field('incident-branch').required).toBe(true);
  await act(async () => changeField('incident-origin', 'branch'));
  expect(field('incident-branch').closest('.incident-branch-field')?.classList.contains('branch-origin-highlight')).toBe(true);
  await act(async () => changeField('incident-origin', 'internal'));
  expect(field('incident-branch').closest('.incident-branch-field')?.classList.contains('branch-origin-highlight')).toBe(false);
  expect(field('incident-branch')).toBeTruthy();
});

test('client validation marks required fields and does not send an incomplete request', async () => {
  await renderPage();
  await submitForm();
  expect(field('incident-title').getAttribute('aria-invalid')).toBe('true');
  expect(field('incident-description').getAttribute('aria-invalid')).toBe('true');
  expect(container.textContent).toContain('Category is required.');
  expect(container.textContent).toContain('Origin is required.');
  expect(container.textContent).toContain('Branch is required.');
  expect(requests).toHaveLength(0);
});

test('registration sends trimmed values through authenticated POST and resets on success', async () => {
  await renderPage();
  await fillValidForm();
  await submitForm();

  expect(requests).toHaveLength(1);
  expect(requests[0].url).toBe('/api/incidents');
  expect(requests[0].init?.method).toBe('POST');
  expect(new Headers(requests[0].init?.headers).get('Authorization')).toBe('Bearer incident-test-token');
  expect(JSON.parse(String(requests[0].init?.body))).toEqual({
    title: 'Broken freezer',
    description: 'Freezer stopped cooling during service.',
    category: 'equipment_failure',
    status: 'open',
    origin: 'branch',
    branch: 'medellin_centro',
  });
  expect(container.textContent).toContain('Incident registered successfully.');
  expect(field('incident-title').value).toBe('');
  expect(field('incident-description').value).toBe('');
  expect(field('incident-category').value).toBe('');
  expect(field('incident-status').value).toBe('open');
  expect(field('incident-origin').value).toBe('');
  expect(field('incident-branch').value).toBe('');
});

test('API field validation errors appear next to matching fields', async () => {
  configureFetch(async () => response({ detail: [
    { loc: ['body', 'title'], msg: 'String should have at most 120 characters' },
    { loc: ['body', 'branch'], msg: 'Field required' },
  ] }, 400));
  await renderPage();
  await fillValidForm();
  await submitForm();

  expect(container.querySelector('#title-error')?.textContent).toBe('Title: String should have at most 120 characters');
  expect(container.querySelector('#branch-error')?.textContent).toBe('Branch is required.');
  expect(field('incident-title').getAttribute('aria-describedby')).toBe('title-error');
  expect(container.querySelector('[role="alert"]')).toBeNull();
});

test('submit is disabled while request is pending and recovers on success', async () => {
  let resolveRequest: ((value: Response) => void) | undefined;
  configureFetch(async () => new Promise<Response>((resolve) => { resolveRequest = resolve; }));
  await renderPage();
  await fillValidForm();

  await act(async () => {
    const form = container.querySelector('form');
    if (!form) throw new Error('Could not find registration form');
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await Promise.resolve();
  });
  const button = container.querySelector('button[type="submit"]') as HTMLButtonElement;
  expect(button.disabled).toBe(true);
  expect(button.textContent).toContain('Registering');

  await act(async () => {
    resolveRequest?.(response({ id: 'incident-id' }));
    await Promise.resolve();
    await Promise.resolve();
  });
  expect(button.disabled).toBe(false);
});

test('createIncident handles server validation errors as field-specific messages', async () => {
  configureFetch(async () => response({ detail: [{ loc: ['body', 'category'], msg: 'Input should be valid' }] }, 400));
  await expect(createIncident({
    title: 'Title', description: 'Description', category: 'other', status: 'open', origin: 'internal', branch: 'central',
  })).rejects.toMatchObject({ fieldErrors: { category: 'Category: Input should be valid' }, status: 400 });
});
