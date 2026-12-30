import type {
  Category,
  Country,
  Supplier,
  SupplierCreatePayload,
  SupplierStatus,
} from './types';
import { authenticatedFetch } from './auth';

const API_BASE = '/api';

export class SupplierApiError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'SupplierApiError';
  }
}

export type SupplierWriteOperation = 'register' | 'update';

export function supplierWriteErrorMessage(error: unknown, operation: SupplierWriteOperation): string {
  const message = error instanceof SupplierApiError
    ? error.message
    : operation === 'register' ? 'Unable to register this supplier.' : 'Unable to update this supplier.';
  const recovery = operation === 'register'
    ? 'Check the directory before trying again to avoid creating a duplicate.'
    : 'Refresh the directory to confirm the current value before trying again.';
  return `${message} ${recovery}`;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

const SUPPLIER_CATEGORIES = new Set<Category>([
  'carne', 'verduras_y_hortalizas', 'salsas_y_condimentos', 'bebidas',
  'packaging', 'productos_limpieza', 'lacteos', 'carbon_y_combustible',
]);

function isSupplier(value: unknown): value is Supplier {
  return isRecord(value)
    && typeof value.id === 'number'
    && Number.isInteger(value.id)
    && typeof value.name === 'string'
    && value.name.trim().length > 0
    && (value.country === 'Colombia' || value.country === 'USA')
    && Array.isArray(value.categories)
    && value.categories.every((category) => typeof category === 'string' && SUPPLIER_CATEGORIES.has(category as Category))
    && typeof value.rate_per_unit === 'number'
    && Number.isFinite(value.rate_per_unit)
    && value.rate_per_unit > 0
    && (value.currency === 'COP' || value.currency === 'USD')
    && typeof value.updated_at === 'string'
    && Number.isFinite(Date.parse(value.updated_at))
    && (value.status === 'active' || value.status === 'suspended')
    && (value.contact_email === null || typeof value.contact_email === 'string')
    && (value.notes === null || typeof value.notes === 'string');
}

function isSupplierList(value: unknown): value is Supplier[] {
  return Array.isArray(value) && value.every(isSupplier);
}

async function readJsonBody(response: Response): Promise<unknown> {
  let text: string;
  try {
    text = await response.text();
  } catch {
    throw new SupplierApiError('The supplier service returned an invalid response. Refresh the directory and try again.');
  }
  if (!text.trim()) {
    throw new SupplierApiError('The supplier service returned an empty response. Refresh the directory and try again.');
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new SupplierApiError('The supplier service returned an invalid response. Refresh the directory and try again.');
  }
}

async function readErrorBody(response: Response): Promise<unknown> {
  try {
    const text = await response.text();
    return text.trim() ? JSON.parse(text) as unknown : null;
  } catch {
    return null;
  }
}

async function request<T>(path: string, validate: (value: unknown) => value is T, options: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await authenticatedFetch(`${API_BASE}${path}`, {
      ...options,
      headers: {
        ...(options.body ? { 'Content-Type': 'application/json' } : {}),
        ...options.headers,
      },
    });
  } catch {
    throw new SupplierApiError('Could not reach the supplier API. Check your connection and try again.');
  }

  if (!response.ok) {
    const body = await readErrorBody(response);
    throw new SupplierApiError(readApiError(body, response.status));
  }
  const value = await readJsonBody(response);
  if (!validate(value)) {
    throw new SupplierApiError('The supplier service returned unexpected data. Refresh the directory and try again.');
  }
  return value;
}

export function readApiError(_body: unknown, status: number): string {
  if (status === 400 || status === 422) {
    const fields = supplierValidationFields(_body);
    return fields.length
      ? `Check ${fields.join(', ')} and try again.`
      : 'Some supplier details could not be accepted. Review the information and try again.';
  }
  if (status === 404) return 'This supplier could not be found. Refresh the directory and try again.';
  if (status === 409) return 'This change conflicts with the current supplier record. Refresh the directory and review it before trying again.';
  if (status === 401 || status === 403) return 'You are not authorized to make this change. Sign in again or contact your administrator.';
  if (status >= 500) return 'The supplier service is temporarily unavailable. Please try again later.';
  return 'The request could not be completed. Refresh the directory and try again.';
}

function supplierValidationFields(body: unknown): string[] {
  const labels: Record<string, string> = {
    name: 'the supplier name',
    country: 'the country',
    categories: 'the categories',
    rate_per_unit: 'the rate per unit',
    currency: 'the currency',
    status: 'the status',
    contact_email: 'the contact email',
    notes: 'the notes',
  };
  if (!body || typeof body !== 'object' || !('detail' in body)) return [];

  const detail = (body as { detail: unknown }).detail;
  const candidates: string[] = [];
  if (Array.isArray(detail)) {
    for (const item of detail) {
      if (!item || typeof item !== 'object' || !('loc' in item)) continue;
      const location = (item as { loc: unknown }).loc;
      if (Array.isArray(location) && location.length) candidates.push(String(location[location.length - 1]));
    }
  } else if (typeof detail === 'string') {
    const match = detail.match(/^([\w]+):/);
    if (match) candidates.push(match[1]);
  }
  return [...new Set(candidates.flatMap((field) => labels[field] ? [labels[field]] : []))];
}

export const supplierApi = {
  list(filters: { country?: Country; category?: Category } = {}): Promise<Supplier[]> {
    const params = new URLSearchParams();
    if (filters.country) params.set('country', filters.country);
    if (filters.category) params.set('category', filters.category);
    const query = params.toString();
    return request(`/suppliers${query ? `?${query}` : ''}`, isSupplierList);
  },

  create(payload: SupplierCreatePayload): Promise<Supplier> {
    return request('/suppliers', isSupplier, {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateRate(id: number, rate: number): Promise<Supplier> {
    return request(`/suppliers/${id}/rate`, isSupplier, {
      method: 'PATCH',
      body: JSON.stringify({ rate_per_unit: rate }),
    });
  },

  updateStatus(id: number, status: SupplierStatus): Promise<Supplier> {
    return request(`/suppliers/${id}/status`, isSupplier, {
      method: 'PATCH',
      body: JSON.stringify({ status }),
    });
  },
};
