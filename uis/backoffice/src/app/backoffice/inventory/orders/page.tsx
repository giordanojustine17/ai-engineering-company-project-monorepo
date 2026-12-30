'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { getInventoryOrders, type IngredientEntry, type IngredientExit } from '../../../../lib/inventory';
import { ProtectedPage } from '../../../ProtectedPage';

type HistoryOrder =
  | { type: 'inbound'; order: IngredientEntry }
  | { type: 'outbound'; order: IngredientExit };

function formatCreatedAt(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function OrderHistoryPage() {
  const [orders, setOrders] = useState<HistoryOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadOrders = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const { entries, exits } = await getInventoryOrders();
      const history: HistoryOrder[] = [
        ...entries.map((order) => ({ type: 'inbound' as const, order })),
        ...exits.map((order) => ({ type: 'outbound' as const, order })),
      ];
      history.sort((first, second) =>
        Date.parse(second.order.created_at) - Date.parse(first.order.created_at),
      );
      setOrders(history);
    } catch (requestError: unknown) {
      setError(requestError instanceof Error
        ? requestError.message
        : 'Unable to load order history. Please try again.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  return (
    <main className="main-content inventory-content">
      <header className="topbar">
        <span>Inventory <span className="breadcrumb-separator">/</span> Order history</span>
        <span className="workspace-tag"><span className="online-dot" /> Internal workspace</span>
      </header>
      <div className="page-wrap">
        <section className="page-heading">
          <div>
            <div className="eyebrow">INVENTORY · ORDERS</div>
            <h1>Order history</h1>
            <p>Read-only record of ingredient deliveries, consumption, and waste.</p>
          </div>
        </section>

        <nav className="inventory-order-links" aria-label="Inventory pages">
          <Link href="/">Back to Main Page</Link>
          <Link href="/backoffice/inventory/products">Ingredients &amp; stock</Link>
          <Link href="/backoffice/inventory/orders/inbound">Record inbound order</Link>
          <Link href="/backoffice/inventory/orders/outbound">Record outbound order</Link>
          <span aria-current="page">Order history</span>
        </nav>

        <section className="panel directory-panel" aria-labelledby="history-heading">
          <div className="panel-heading">
            <div>
              <h2 id="history-heading">All orders</h2>
              <p>Inbound and outbound orders, newest first.</p>
            </div>
            {!loading && !error && <span className="record-count">{orders.length} records</span>}
          </div>

          {loading ? (
            <div className="state-message" role="status" aria-busy="true">
              <span className="spinner" />
              <p>Loading order history…</p>
            </div>
          ) : error ? (
            <div className="state-message error-state" role="alert">
              <span className="state-icon">!</span>
              <strong>Couldn’t load order history</strong>
              <p>{error}</p>
              <button className="button button-secondary" type="button" onClick={() => { void loadOrders(); }}>
                Try again
              </button>
            </div>
          ) : orders.length === 0 ? (
            <div className="state-message">
              <span className="state-icon muted">⌕</span>
              <strong>No orders found</strong>
              <p>Inbound and outbound orders will appear here after they are recorded.</p>
            </div>
          ) : (
            <div className="table-scroll">
              <table className="inventory-table inventory-history-table">
                <thead>
                  <tr>
                    <th>INGREDIENT</th>
                    <th>QUANTITY</th>
                    <th>ORDER TYPE</th>
                    <th>CREATED</th>
                    <th>USER UUID</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map(({ type, order }) => (
                    <tr key={`${type}-${order.id}`}>
                      <td><div className="supplier-name">{order.ingredient.name}</div></td>
                      <td><div className="inventory-stock-value">{order.quantity} {order.ingredient.unit}</div></td>
                      <td>
                        <span className={`order-type-pill ${type}`}>
                          <span className="status-dot" />{type === 'inbound' ? 'Inbound' : 'Outbound'}
                        </span>
                      </td>
                      <td>{formatCreatedAt(order.created_at)}</td>
                      <td>{order.user_uuid}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <footer className="page-footer">Brasaland Inventory <span>·</span> Internal use only</footer>
      </div>
    </main>
  );
}

export default function InventoryOrderHistoryPage() {
  return <ProtectedPage><OrderHistoryPage /></ProtectedPage>;
}
