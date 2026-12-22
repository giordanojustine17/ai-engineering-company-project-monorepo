'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  createOutboundOrder,
  getIngredient,
  InventoryApiError,
  listIngredients,
  type Ingredient,
  type IngredientExitReason,
} from '../../../../../lib/inventory';
import { ProtectedPage } from '../../../../ProtectedPage';

const LOCATION_IDS = Array.from({ length: 14 }, (_, index) => index + 1);

function OutboundOrderForm() {
  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [ingredientsLoading, setIngredientsLoading] = useState(true);
  const [ingredientsError, setIngredientsError] = useState('');
  const [ingredientId, setIngredientId] = useState('');
  const [selectedIngredient, setSelectedIngredient] = useState<Ingredient | null>(null);
  const [stockLoading, setStockLoading] = useState(false);
  const [stockError, setStockError] = useState('');
  const [quantity, setQuantity] = useState('');
  const [reason, setReason] = useState<IngredientExitReason | ''>('');
  const [locationId, setLocationId] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [quantityError, setQuantityError] = useState('');
  const [formError, setFormError] = useState('');
  const [confirmation, setConfirmation] = useState('');

  const loadIngredients = useCallback(async () => {
    setIngredientsLoading(true);
    setIngredientsError('');
    try {
      const items = await listIngredients();
      setIngredients(items);
      const requestedId = new URLSearchParams(window.location.search).get('ingredient_id');
      if (requestedId && /^\d+$/.test(requestedId)
        && items.some((ingredient) => ingredient.id === Number(requestedId))) {
        setIngredientId(requestedId);
      }
    } catch (error: unknown) {
      setIngredientsError(error instanceof Error ? error.message : 'Unable to load ingredients. Please try again.');
    } finally {
      setIngredientsLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadIngredients();
  }, [loadIngredients]);

  useEffect(() => {
    let cancelled = false;
    setSelectedIngredient(null);
    setStockError('');
    setQuantityError('');
    setQuantity('');

    if (!ingredientId || !/^\d+$/.test(ingredientId)) {
      setStockLoading(false);
      return () => { cancelled = true; };
    }

    setStockLoading(true);
    void getIngredient(Number(ingredientId))
      .then((ingredient) => {
        if (!cancelled && ingredient.id === Number(ingredientId)) setSelectedIngredient(ingredient);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setStockError(error instanceof Error ? error.message : 'Unable to load current stock. Please try again.');
        }
      })
      .finally(() => {
        if (!cancelled) setStockLoading(false);
      });

    return () => { cancelled = true; };
  }, [ingredientId]);

  const requestedQuantity = Number(quantity);
  const exceedsStock = selectedIngredient !== null
    && Number.isFinite(requestedQuantity)
    && requestedQuantity > selectedIngredient.current_stock;

  async function submitOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError('');
    setQuantityError('');
    setConfirmation('');

    const parsedIngredientId = Number(ingredientId);
    const parsedQuantity = Number(quantity);
    const parsedLocationId = Number(locationId);
    if (!Number.isInteger(parsedIngredientId) || !selectedIngredient || selectedIngredient.id !== parsedIngredientId) {
      setFormError('Select an ingredient and wait for its current stock to load.');
      return;
    }
    if (!Number.isFinite(parsedQuantity) || parsedQuantity <= 0) {
      setQuantityError('Quantity must be greater than zero.');
      return;
    }
    if (parsedQuantity > selectedIngredient.current_stock) {
      setQuantityError(`Requested quantity exceeds available stock (${selectedIngredient.current_stock} ${selectedIngredient.unit}).`);
      return;
    }
    if (reason !== 'consumption' && reason !== 'waste') {
      setFormError('Select consumption or waste as the reason.');
      return;
    }
    if (!Number.isInteger(parsedLocationId) || parsedLocationId < 1 || parsedLocationId > 14) {
      setFormError('Select a valid location from 1 to 14.');
      return;
    }

    setSubmitting(true);
    try {
      const order = await createOutboundOrder({
        ingredient_id: parsedIngredientId,
        quantity: parsedQuantity,
        reason,
        location_id: parsedLocationId,
      });
      setConfirmation(
        `Outbound order recorded: ${order.quantity} ${order.ingredient.unit} of ${order.ingredient.name} (${order.reason}).`,
      );
      setIngredientId('');
      setQuantity('');
      setReason('');
      setLocationId('');
    } catch (error: unknown) {
      if (error instanceof InventoryApiError && error.status === 400) {
        setQuantityError(error.message);
      } else {
        setFormError(error instanceof Error ? error.message : 'Unable to record the outbound order. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  }

  const quantityUnavailable = !selectedIngredient || stockLoading || Boolean(stockError);

  return (
    <main className="main-content inventory-content">
      <header className="topbar">
        <span>Inventory <span className="breadcrumb-separator">/</span> Outbound order</span>
        <span className="workspace-tag"><span className="online-dot" /> Internal workspace</span>
      </header>
      <div className="page-wrap">
        <section className="page-heading">
          <div>
            <div className="eyebrow">INVENTORY · OUTBOUND</div>
            <h1>Record outbound order</h1>
            <p>Record ingredient consumption or waste at a Brasaland location.</p>
          </div>
        </section>

        <section className="panel registration-panel" aria-labelledby="outbound-heading">
          <div className="panel-heading">
            <div>
              <h2 id="outbound-heading">Consumption or waste details</h2>
              <p>Available stock is refreshed from the inventory service when an ingredient is selected.</p>
            </div>
          </div>

          {ingredientsLoading ? (
            <div className="state-message" role="status" aria-busy="true">
              <span className="spinner" />
              <p>Loading ingredients…</p>
            </div>
          ) : ingredientsError ? (
            <div className="state-message error-state" role="alert">
              <span className="state-icon">!</span>
              <strong>Couldn’t load ingredients</strong>
              <p>{ingredientsError}</p>
              <button className="button button-secondary" type="button" onClick={() => { void loadIngredients(); }}>
                Try again
              </button>
            </div>
          ) : ingredients.length === 0 ? (
            <div className="state-message">
              <span className="state-icon muted">⌕</span>
              <strong>No ingredients available</strong>
              <p>An ingredient is required before an outbound order can be recorded.</p>
            </div>
          ) : (
            <form onSubmit={submitOrder} noValidate>
              <div className="form-grid">
                <label className="form-field">
                  <span>Ingredient <b>*</b></span>
                  <select required value={ingredientId} onChange={(event) => {
                    setSelectedIngredient(null);
                    setStockLoading(Boolean(event.target.value));
                    setStockError('');
                    setQuantity('');
                    setQuantityError('');
                    setIngredientId(event.target.value);
                  }}>
                    <option value="">Select an ingredient</option>
                    {ingredients.map((ingredient) => (
                      <option key={ingredient.id} value={ingredient.id}>{ingredient.name}</option>
                    ))}
                  </select>
                </label>

                <div className="form-field">
                  <label htmlFor="outbound-quantity"><span>Quantity <b>*</b></span></label>
                  {stockLoading ? (
                    <small role="status">Loading selected ingredient stock…</small>
                  ) : selectedIngredient ? (
                    <small className="inventory-available-stock">
                      Available: {selectedIngredient.current_stock} {selectedIngredient.unit}
                    </small>
                  ) : stockError ? (
                    <small className="inventory-inline-error" role="alert">{stockError}</small>
                  ) : (
                    <small>Select an ingredient to load available stock.</small>
                  )}
                  <input
                    id="outbound-quantity"
                    required
                    type="number"
                    min="0.000001"
                    step="any"
                    value={quantity}
                    disabled={quantityUnavailable}
                    aria-describedby={quantityError ? 'outbound-quantity-error' : undefined}
                    onChange={(event) => {
                      setQuantity(event.target.value);
                      setQuantityError('');
                    }}
                    placeholder="Enter quantity"
                  />
                  {(quantityError || exceedsStock) && (
                    <small id="outbound-quantity-error" className="inventory-inline-error" role="alert">
                      {quantityError || `Requested quantity exceeds available stock (${selectedIngredient?.current_stock} ${selectedIngredient?.unit}).`}
                    </small>
                  )}
                </div>

                <label className="form-field">
                  <span>Reason <b>*</b></span>
                  <select required value={reason} onChange={(event) => setReason(event.target.value as IngredientExitReason | '')}>
                    <option value="">Select a reason</option>
                    <option value="consumption">Consumption</option>
                    <option value="waste">Waste</option>
                  </select>
                </label>
                <label className="form-field">
                  <span>Location ID <b>*</b></span>
                  <select required value={locationId} onChange={(event) => setLocationId(event.target.value)}>
                    <option value="">Select location (1–14)</option>
                    {LOCATION_IDS.map((id) => <option key={id} value={id}>Location {id}</option>)}
                  </select>
                </label>
              </div>

              {stockError && <div className="form-error" role="alert"><span>!</span>{stockError}</div>}
              {formError && <div className="form-error" role="alert"><span>!</span>{formError}</div>}
              {confirmation && <div className="notice" role="status"><span className="notice-check">✓</span>{confirmation}</div>}

              <div className="form-footer">
                <span>The inventory service verifies stock availability when recording.</span>
                <button className="button button-primary" type="submit" disabled={submitting || stockLoading || quantityUnavailable || exceedsStock}>
                  {submitting ? <><span className="button-spinner" /> Recording…</> : 'Record outbound order'}
                </button>
              </div>
            </form>
          )}
        </section>

        <nav className="inventory-order-links" aria-label="Inventory pages">
          <Link href="/">Back to Main Page</Link>
          <Link href="/backoffice/inventory/products">Ingredients &amp; stock</Link>
          <Link href="/backoffice/inventory/orders/inbound">Record inbound order</Link>
          <Link href="/backoffice/inventory/orders">Order history</Link>
        </nav>
        <footer className="page-footer">Brasaland Inventory <span>·</span> Internal use only</footer>
      </div>
    </main>
  );
}

export default function OutboundOrderPage() {
  return <ProtectedPage><OutboundOrderForm /></ProtectedPage>;
}
