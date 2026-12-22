import { authenticatedFetch } from '../auth';

const API_BASE = '/api/inventory';

export type IngredientUnit = 'kg' | 'litre' | 'unit';
export type IngredientCategory =
  | 'meat'
  | 'produce'
  | 'sauce'
  | 'beverage'
  | 'packaging'
  | 'cleaning';
export type IngredientCountry = 'CO' | 'US';
export type IngredientExitReason = 'consumption' | 'waste';

/** Ingredient details with stock computed by the backend from inventory orders. */
export interface Ingredient {
  id: number;
  name: string;
  sku: string;
  unit: IngredientUnit;
  category: IngredientCategory;
  country: IngredientCountry;
  current_stock: number;
}

/** Supplier delivery record returned by the inventory API. */
export interface IngredientEntry {
  id: number;
  ingredient_id: number;
  quantity: number;
  supplier_name: string;
  location_id: number;
  created_at: string;
  user_uuid: string;
  ingredient: Ingredient;
}

/** Consumption or waste record returned by the inventory API. */
export interface IngredientExit {
  id: number;
  ingredient_id: number;
  quantity: number;
  reason: IngredientExitReason;
  location_id: number;
  created_at: string;
  user_uuid: string;
  ingredient: Ingredient;
}

/** Request body for POST /inventory/orders/inbound. */
export interface IngredientEntryCreate {
  ingredient_id: number;
  quantity: number;
  supplier_name: string;
  location_id: number;
}

/** Request body for POST /inventory/orders/outbound. */
export interface IngredientExitCreate {
  ingredient_id: number;
  quantity: number;
  reason: IngredientExitReason;
  location_id: number;
}

/** Full inventory order history returned by GET /inventory/orders. */
export interface InventoryOrders {
  entries: IngredientEntry[];
  exits: IngredientExit[];
}

export class InventoryApiError extends Error {
  constructor(message: string, readonly status?: number) {
    super(message);
    this.name = 'InventoryApiError';
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isIngredient(value: unknown): value is Ingredient {
  return isRecord(value)
    && typeof value.id === 'number'
    && Number.isInteger(value.id)
    && typeof value.name === 'string'
    && typeof value.sku === 'string'
    && (value.unit === 'kg' || value.unit === 'litre' || value.unit === 'unit')
    && (value.category === 'meat' || value.category === 'produce' || value.category === 'sauce'
      || value.category === 'beverage' || value.category === 'packaging' || value.category === 'cleaning')
    && (value.country === 'CO' || value.country === 'US')
    && typeof value.current_stock === 'number'
    && Number.isFinite(value.current_stock);
}

function isIngredientEntry(value: unknown): value is IngredientEntry {
  return isRecord(value)
    && typeof value.id === 'number'
    && Number.isInteger(value.id)
    && typeof value.ingredient_id === 'number'
    && Number.isInteger(value.ingredient_id)
    && typeof value.quantity === 'number'
    && Number.isFinite(value.quantity)
    && typeof value.supplier_name === 'string'
    && typeof value.location_id === 'number'
    && Number.isInteger(value.location_id)
    && typeof value.created_at === 'string'
    && Number.isFinite(Date.parse(value.created_at))
    && typeof value.user_uuid === 'string'
    && isIngredient(value.ingredient);
}

function isIngredientExit(value: unknown): value is IngredientExit {
  return isRecord(value)
    && typeof value.id === 'number'
    && Number.isInteger(value.id)
    && typeof value.ingredient_id === 'number'
    && Number.isInteger(value.ingredient_id)
    && typeof value.quantity === 'number'
    && Number.isFinite(value.quantity)
    && (value.reason === 'consumption' || value.reason === 'waste')
    && typeof value.location_id === 'number'
    && Number.isInteger(value.location_id)
    && typeof value.created_at === 'string'
    && Number.isFinite(Date.parse(value.created_at))
    && typeof value.user_uuid === 'string'
    && isIngredient(value.ingredient);
}

function isIngredientList(value: unknown): value is Ingredient[] {
  return Array.isArray(value) && value.every(isIngredient);
}

function isInventoryOrders(value: unknown): value is InventoryOrders {
  return isRecord(value)
    && Array.isArray(value.entries)
    && value.entries.every(isIngredientEntry)
    && Array.isArray(value.exits)
    && value.exits.every(isIngredientExit);
}

async function readErrorMessage(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    if (isRecord(body) && typeof body.detail === 'string' && body.detail.trim()) {
      return body.detail;
    }
    if (isRecord(body) && Array.isArray(body.detail)) {
      const messages = body.detail.flatMap((item) =>
        isRecord(item) && typeof item.msg === 'string' && item.msg.trim() ? [item.msg] : [],
      );
      if (messages.length) return messages.join('; ');
    }
  } catch {
    // Fall through to a stable status-based message if the body isn't JSON.
  }
  return `Inventory request failed (${response.status} ${response.statusText || 'error'}).`;
}

async function request<T>(
  path: string,
  validate: (value: unknown) => value is T,
  options: RequestInit = {},
): Promise<T> {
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
    throw new InventoryApiError('Could not reach the inventory API. Check your connection and try again.');
  }

  if (!response.ok) {
    throw new InventoryApiError(await readErrorMessage(response), response.status);
  }

  let value: unknown;
  try {
    value = await response.json() as unknown;
  } catch {
    throw new InventoryApiError('The inventory service returned an invalid response.', response.status);
  }
  if (!validate(value)) {
    throw new InventoryApiError('The inventory service returned unexpected data.', response.status);
  }
  return value;
}

export function listIngredients(): Promise<Ingredient[]> {
  return request('/products', isIngredientList);
}

export function getIngredient(ingredientId: number): Promise<Ingredient> {
  return request(`/products/${encodeURIComponent(String(ingredientId))}`, isIngredient);
}

export function createInboundOrder(payload: IngredientEntryCreate): Promise<IngredientEntry> {
  return request('/orders/inbound', isIngredientEntry, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function createOutboundOrder(payload: IngredientExitCreate): Promise<IngredientExit> {
  return request('/orders/outbound', isIngredientExit, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function getInventoryOrders(): Promise<InventoryOrders> {
  return request('/orders', isInventoryOrders);
}
