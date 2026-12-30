'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { createInboundOrder, listIngredients, type Ingredient } from '../../../../../lib/inventory';
import { ProtectedPage } from '../../../../ProtectedPage';

const LOCATION_IDS = Array.from({ length: 14 }, (_, index) => index + 1);

function InboundOrderForm() {
  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [ingredientsLoading, setIngredientsLoading] = useState(true);
  const [ingredientsError, setIngredientsError] = useState('');
  const [ingredientId, setIngredientId] = useState('');
  const [quantity, setQuantity] = useState('');
  const [supplierName, setSupplierName] = useState('');
  const [locationId, setLocationId] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState('');
  const [confirmation, setConfirmation] = useState('');

  const loadIngredients = useCallback(async () => {
    setIngredientsLoading(true);
    setIngredientsError('');
    try {
      const items = await listIngredients();
      setIngredients(items);
      const requestedId = new URLSearchParams(window.location.search).get('ingredient_id');
      if (requestedId && /^\d+$/.test(requestedId)) {
        const exists = items.some((ingredient) => ingredient.id === Number(requestedId));
        if (exists) setIngredientId(requestedId);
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

  async function submitOrder(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setFormError('');
    setConfirmation('');

    const parsedIngredientId = Number(ingredientId);
    const parsedQuantity = Number(quantity);
    const parsedLocationId = Number(locationId);
    if (!Number.isInteger(parsedIngredientId) || !ingredients.some((ingredient) => ingredient.id === parsedIngredientId)) {
      setFormError('Select an ingredient.');
      return;
    }
    if (!Number.isFinite(parsedQuantity) || parsedQuantity <= 0) {
      setFormError('Quantity must be greater than zero.');
      return;
    }
    if (!supplierName.trim()) {
      setFormError('Enter a supplier name.');
      return;
    }
    if (!Number.isInteger(parsedLocationId) || parsedLocationId < 1 || parsedLocationId > 14) {
      setFormError('Select a valid location from 1 to 14.');
      return;
    }

    setSubmitting(true);
    try {
      const order = await createInboundOrder({
        ingredient_id: parsedIngredientId,
        quantity: parsedQuantity,
        supplier_name: supplierName.trim(),
        location_id: parsedLocationId,
      });
      setConfirmation(
        `Inbound order recorded: ${order.quantity} ${order.ingredient.unit} of ${order.ingredient.name} from ${order.supplier_name}.`,
      );
      setIngredientId('');
      setQuantity('');
      setSupplierName('');
      setLocationId('');
    } catch (error: unknown) {
      setFormError(error instanceof Error ? error.message : 'Unable to record the inbound order. Please try again.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="main-content inventory-content">
      <header className="topbar">
        <span>Inventory <span className="breadcrumb-separator">/</span> Inbound order</span>
        <span className="workspace-tag"><span className="online-dot" /> Internal workspace</span>
      </header>
      <div className="page-wrap">
        <section className="page-heading">
          <div>
            <div className="eyebrow">INVENTORY · INBOUND</div>
            <h1>Record inbound order</h1>
            <p>Record an ingredient delivery received at a Brasaland location.</p>
          </div>
        </section>

        <section className="panel registration-panel" aria-labelledby="inbound-heading">
          <div className="panel-heading">
            <div>
              <h2 id="inbound-heading">Delivery details</h2>
              <p>Enter the received quantity and supplier information.</p>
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
              <p>An ingredient is required before an inbound order can be recorded.</p>
            </div>
          ) : (
            <form onSubmit={submitOrder} noValidate>
              <div className="form-grid">
                <label className="form-field">
                  <span>Ingredient <b>*</b></span>
                  <select required value={ingredientId} onChange={(event) => setIngredientId(event.target.value)}>
                    <option value="">Select an ingredient</option>
                    {ingredients.map((ingredient) => (
                      <option key={ingredient.id} value={ingredient.id}>{ingredient.name}</option>
                    ))}
                  </select>
                </label>
                <label className="form-field">
                  <span>Quantity <b>*</b></span>
                  <input
                    required
                    type="number"
                    min="0.000001"
                    step="any"
                    value={quantity}
                    onChange={(event) => setQuantity(event.target.value)}
                    placeholder="Enter quantity received"
                  />
                </label>
                <label className="form-field">
                  <span>Supplier name <b>*</b></span>
                  <input
                    required
                    value={supplierName}
                    onChange={(event) => setSupplierName(event.target.value)}
                    placeholder="Enter supplier name"
                  />
                </label>
                <label className="form-field">
                  <span>Location ID <b>*</b></span>
                  <select required value={locationId} onChange={(event) => setLocationId(event.target.value)}>
                    <option value="">Select location (1–14)</option>
                    {LOCATION_IDS.map((id) => <option key={id} value={id}>Location {id}</option>)}
                  </select>
                </label>
              </div>

              {formError && <div className="form-error" role="alert"><span>!</span>{formError}</div>}
              {confirmation && <div className="notice" role="status"><span className="notice-check">✓</span>{confirmation}</div>}

              <div className="form-footer">
                <span>Stock and order metadata are calculated by the inventory service.</span>
                <button className="button button-primary" type="submit" disabled={submitting}>
                  {submitting ? <><span className="button-spinner" /> Recording…</> : 'Record inbound order'}
                </button>
              </div>
            </form>
          )}
        </section>

        <nav className="inventory-order-links" aria-label="Inventory pages">
          <Link href="/">Back to Main Page</Link>
          <Link href="/backoffice/inventory/products">Ingredients &amp; stock</Link>
          <Link href="/backoffice/inventory/orders/outbound">Record outbound order</Link>
          <Link href="/backoffice/inventory/orders">Order history</Link>
        </nav>
        <footer className="page-footer">Brasaland Inventory <span>·</span> Internal use only</footer>
      </div>
    </main>
  );
}

export default function InboundOrderPage() {
  return <ProtectedPage><InboundOrderForm /></ProtectedPage>;
}
