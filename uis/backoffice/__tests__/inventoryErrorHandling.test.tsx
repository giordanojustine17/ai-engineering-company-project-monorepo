import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { clearAccessToken, setAccessToken } from '../src/auth';
import InboundOrderPage from '../src/app/backoffice/inventory/orders/inbound/page';
import OutboundOrderPage from '../src/app/backoffice/inventory/orders/outbound/page';
import {
  createInboundOrder,
  createOutboundOrder,
  getIngredient,
  getInventoryOrders,
  listIngredients,
} from '../src/lib/inventory';

jest.mock('next/link', () => ({
  __esModule: true,
  default: ({ href, children }: { href: string; children: React.ReactNode }) => <a href={href}>{children}</a>,
}));
jest.mock('../src/app/ProtectedPage', () => ({
  ProtectedPage: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

const ingredient = {
  id: 1,
  name: 'Flour',
  sku: 'FLOUR-1',
  unit: 'kg',
  category: 'produce',
  country: 'CO',
  current_stock: 5,
};
const originalFetch = globalThis.fetch;
let container: HTMLDivElement;
let root: Root;
let requests: Array<{ url: string; init?: RequestInit }>;
let responseFor: (url: string, init?: RequestInit) => Promise<Response>;

function response(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: status === 400 ? 'Bad Request' : status === 500 ? 'Internal Server Error' : 'OK',
    json: async () => body,
  } as Response;
}

async function settle(): Promise<void> {
  await act(async () => {
    await Promise.resolve();
    await Promise.resolve();
  });
}

async function render(element: React.ReactNode): Promise<void> {
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
  await act(async () => {
    root.render(element);
    await Promise.resolve();
    await Promise.resolve();
  });
}

function setField(labelText: string, value: string, tag: 'input' | 'select' = 'input'): void {
  const label = Array.from(container.querySelectorAll('label'))
    .find((candidate) => candidate.textContent?.includes(labelText));
  const field = label?.querySelector(tag) ?? label?.closest('.form-field')?.querySelector(tag);
  if (!field) throw new Error(`Could not find ${tag} field: ${labelText}`);
  Object.getOwnPropertyDescriptor(tag === 'input' ? HTMLInputElement.prototype : HTMLSelectElement.prototype, 'value')
    ?.set?.call(field, value);
  field.dispatchEvent(new Event(tag === 'input' ? 'input' : 'change', { bubbles: true }));
}

async function submit(): Promise<void> {
  const form = container.querySelector('form');
  if (!form) throw new Error('Could not find form');
  await act(async () => {
    form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
    await Promise.resolve();
    await Promise.resolve();
  });
}

function configureFetch(handler: typeof responseFor): void {
  requests = [];
  responseFor = handler;
  globalThis.fetch = jest.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url;
    requests.push({ url, init });
    return responseFor(url, init);
  }) as jest.MockedFunction<typeof fetch>;
}

beforeAll(() => {
  (globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  setAccessToken('current-user-test-token');
  configureFetch(async (url) => url.endsWith('/products') ? response([ingredient]) : response({ detail: 'Unexpected request' }, 500));
});

afterEach(async () => {
  if (root) {
    await act(async () => root.unmount());
  }
  container?.remove();
  clearAccessToken();
  globalThis.fetch = originalFetch;
  jest.restoreAllMocks();
});

describe('inventory order failure handling', () => {
  test.each([
    [400, 'Inbound quantity was rejected.'],
    [500, 'Inbound service is temporarily unavailable.'],
  ])('inbound HTTP %i shows a readable error and retains the form', async (status, message) => {
    configureFetch(async (url) => {
      if (url.endsWith('/products')) return response([ingredient]);
      if (url.endsWith('/orders/inbound')) return response({ detail: message }, status);
      return response({ detail: 'Unexpected request' }, 500);
    });
    await render(<InboundOrderPage />);

    await act(async () => {
      setField('Ingredient', '1', 'select');
      setField('Quantity', '2');
      setField('Supplier name', 'Test supplier');
      setField('Location ID', '1', 'select');
    });
    await submit();

    expect(container.textContent).toContain(message);
    expect(container.textContent).not.toContain('Inbound order recorded:');
    expect((container.querySelector('input[type="number"]') as HTMLInputElement).value).toBe('2');
    expect((container.querySelector('input[required]:not([type="number"])') as HTMLInputElement).value).toBe('Test supplier');
    expect((container.querySelectorAll('select')[0] as HTMLSelectElement).value).toBe('1');
    expect((container.querySelectorAll('select')[1] as HTMLSelectElement).value).toBe('1');
  });

  test('outbound HTTP 400 insufficient-stock detail appears by quantity and retains form state', async () => {
    const insufficientStock = 'Insufficient stock: available quantity is 5 kg.';
    configureFetch(async (url, init) => {
      if (url.endsWith('/products')) return response([ingredient]);
      if (url.endsWith('/products/1')) return response(ingredient);
      if (url.endsWith('/orders/outbound') && init?.method === 'POST') {
        return response({ detail: insufficientStock }, 400);
      }
      return response({ detail: 'Unexpected request' }, 500);
    });
    await render(<OutboundOrderPage />);

    await act(async () => {
      setField('Ingredient', '1', 'select');
      await Promise.resolve();
      await Promise.resolve();
    });
    await settle();
    await act(async () => {
      setField('Quantity', '2');
      setField('Reason', 'consumption', 'select');
      setField('Location ID', '1', 'select');
    });
    await submit();

    const quantityInput = container.querySelector('#outbound-quantity');
    const inlineError = container.querySelector('#outbound-quantity-error');
    expect(inlineError?.textContent).toBe(insufficientStock);
    expect(quantityInput?.parentElement?.contains(inlineError)).toBe(true);
    expect(container.textContent).not.toContain('Outbound order recorded:');
    expect((quantityInput as HTMLInputElement).value).toBe('2');
    expect((container.querySelectorAll('select')[0] as HTMLSelectElement).value).toBe('1');
    expect((container.querySelectorAll('select')[1] as HTMLSelectElement).value).toBe('consumption');
    expect((container.querySelectorAll('select')[2] as HTMLSelectElement).value).toBe('1');
  });
});

test('inventory API methods send every request through authenticatedFetch with the current bearer token', async () => {
  configureFetch(async (url) => {
    if (url.endsWith('/products')) return response([ingredient]);
    if (url.endsWith('/products/1')) return response(ingredient);
    if (url.endsWith('/orders')) return response({ entries: [], exits: [] });
    if (url.endsWith('/orders/inbound')) return response({
      id: 1, ingredient_id: 1, quantity: 2, supplier_name: 'Supplier', location_id: 1,
      created_at: '2026-01-01T00:00:00Z', user_uuid: 'user-1', ingredient,
    });
    if (url.endsWith('/orders/outbound')) return response({
      id: 2, ingredient_id: 1, quantity: 1, reason: 'waste', location_id: 1,
      created_at: '2026-01-01T00:00:00Z', user_uuid: 'user-1', ingredient,
    });
    return response({ detail: 'Unexpected request' }, 500);
  });

  await listIngredients();
  await getIngredient(1);
  await createInboundOrder({ ingredient_id: 1, quantity: 2, supplier_name: 'Supplier', location_id: 1 });
  await createOutboundOrder({ ingredient_id: 1, quantity: 1, reason: 'waste', location_id: 1 });
  await getInventoryOrders();

  expect(requests).toHaveLength(5);
  for (const { init } of requests) {
    const headers = new Headers(init?.headers);
    expect(headers.get('Authorization')).toBe('Bearer current-user-test-token');
  }
});
