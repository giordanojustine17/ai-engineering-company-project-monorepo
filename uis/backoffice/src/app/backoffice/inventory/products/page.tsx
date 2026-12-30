'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { listIngredients, type Ingredient } from '../../../../lib/inventory';
import { ProtectedPage } from '../../../ProtectedPage';

function stockStatus(stock: number): { label: string; className: string } {
  // Stock thresholds: zero is out, 1–19 is low, and 20 or more is healthy.
  if (stock === 0) return { label: 'Out of stock', className: 'out-of-stock' };
  if (stock < 20) return { label: 'Low stock', className: 'low-stock' };
  return { label: 'Healthy stock', className: 'healthy-stock' };
}

function IngredientsPage() {
  const [ingredients, setIngredients] = useState<Ingredient[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadIngredients = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      setIngredients(await listIngredients());
    } catch (requestError: unknown) {
      setError(requestError instanceof Error
        ? requestError.message
        : 'Unable to load ingredients. Please try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadIngredients();
  }, [loadIngredients]);

  return (
    <div className="app-shell">
      <main className="main-content inventory-content">
        <header className="topbar">
          <span>Inventory <span className="breadcrumb-separator">/</span> Ingredients</span>
          <span className="workspace-tag"><span className="online-dot" /> Internal workspace</span>
        </header>
        <div className="page-wrap">
          <section className="page-heading">
            <div>
              <div className="eyebrow">INVENTORY · STOCK</div>
              <h1>Ingredients &amp; current stock</h1>
              <p>Live ingredient quantities across Brasaland locations.</p>
            </div>
          </section>

          <section className="panel directory-panel" aria-labelledby="ingredients-heading">
            <div className="panel-heading">
              <div>
                <h2 id="ingredients-heading">Ingredients</h2>
                <p>Current stock is calculated from recorded inbound and outbound orders.</p>
              </div>
              {!loading && !error && <span className="record-count">{ingredients.length} records</span>}
            </div>

            {loading ? (
              <div className="state-message" role="status" aria-busy="true">
                <span className="spinner" />
                <p>Loading ingredients…</p>
              </div>
            ) : error ? (
              <div className="state-message error-state" role="alert">
                <span className="state-icon">!</span>
                <strong>Couldn’t load ingredients</strong>
                <p>{error}</p>
                <button className="button button-secondary" type="button" onClick={() => { void loadIngredients(); }}>
                  Try again
                </button>
              </div>
            ) : ingredients.length === 0 ? (
              <div className="state-message">
                <span className="state-icon muted">⌕</span>
                <strong>No ingredients found</strong>
                <p>There are no ingredients to display yet.</p>
              </div>
            ) : (
              <div className="table-scroll">
                <table className="inventory-table">
                  <thead>
                    <tr>
                      <th>INGREDIENT</th>
                      <th>SKU</th>
                      <th>UNIT</th>
                      <th>CATEGORY</th>
                      <th>COUNTRY</th>
                      <th>CURRENT STOCK</th>
                      <th>ORDERS</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ingredients.map((ingredient) => {
                      const status = stockStatus(ingredient.current_stock);
                      const selectedIngredient = `ingredient_id=${encodeURIComponent(String(ingredient.id))}`;
                      return (
                        <tr key={ingredient.id}>
                          <td><div className="supplier-name">{ingredient.name}</div></td>
                          <td>{ingredient.sku}</td>
                          <td>{ingredient.unit}</td>
                          <td>{ingredient.category}</td>
                          <td>{ingredient.country}</td>
                          <td>
                            <div className="inventory-stock-value">{ingredient.current_stock} {ingredient.unit}</div>
                            <span className={`inventory-stock-status ${status.className}`}>
                              <span className="status-dot" />{status.label}
                            </span>
                          </td>
                          <td>
                            <div className="inventory-order-links">
                              <Link href={`/backoffice/inventory/orders/inbound?${selectedIngredient}`}>
                                Inbound order
                              </Link>
                              <Link href={`/backoffice/inventory/orders/outbound?${selectedIngredient}`}>
                                Outbound order
                              </Link>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <nav className="inventory-order-links" aria-label="Inventory pages">
            <Link href="/">Back to Main Page</Link>
            <Link href="/backoffice/inventory/orders">View order history</Link>
          </nav>
          <footer className="page-footer">Brasaland Inventory <span>·</span> Internal use only</footer>
        </div>
      </main>
    </div>
  );
}

export default function InventoryProductsPage() {
  return <ProtectedPage><IngredientsPage /></ProtectedPage>;
}
