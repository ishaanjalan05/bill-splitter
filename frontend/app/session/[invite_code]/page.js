'use client';

import { useParams, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || 'http://localhost:8000';

const GET_SESSION_QUERY = `
  query GetSession($inviteCode: String!) {
    session(inviteCode: $inviteCode) {
      id
      name
      inviteCode
      leader {
        username
        displayName
      }
      members {
        id
        role
        isOnline
        user {
          username
          displayName
        }
      }
      items {
        id
        name
        price
        quantity
        version
      }
    }
  }
`;

async function requestJson(url, options) {
  const response = await fetch(url, options);
  let payload = {};

  try {
    payload = await response.json();
  } catch {
    payload = {};
  }

  if (!response.ok) {
    const message = payload?.detail || `Request failed with ${response.status}`;
    throw new Error(message);
  }

  return payload;
}

export default function SessionPage() {
  const params = useParams();
  const searchParams = useSearchParams();

  const inviteCode = useMemo(() => {
    if (!params?.invite_code) {
      return '';
    }

    const codeValue = Array.isArray(params.invite_code) ? params.invite_code[0] : params.invite_code;
    return codeValue.toUpperCase();
  }, [params]);

  const username = searchParams.get('username') || 'guest';

  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);
  const [mutating, setMutating] = useState(false);
  const [error, setError] = useState('');

  const [newItemName, setNewItemName] = useState('');
  const [newItemPrice, setNewItemPrice] = useState('');
  const [newItemQuantity, setNewItemQuantity] = useState(1);

  const [editingItemId, setEditingItemId] = useState(null);
  const [editName, setEditName] = useState('');
  const [editPrice, setEditPrice] = useState('');
  const [editQuantity, setEditQuantity] = useState(1);

  const fetchSession = useCallback(async () => {
    if (!inviteCode) {
      return;
    }

    setLoading(true);
    setError('');

    try {
      const payload = await requestJson(`${API_BASE}/graphql`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          query: GET_SESSION_QUERY,
          variables: { inviteCode }
        })
      });

      if (payload.errors?.length) {
        throw new Error(payload.errors[0].message || 'Failed to load session');
      }

      setSession(payload?.data?.session || null);
    } catch (fetchError) {
      setError(fetchError.message);
    } finally {
      setLoading(false);
    }
  }, [inviteCode]);

  useEffect(() => {
    fetchSession();
  }, [fetchSession]);

  const addItem = async (event) => {
    event.preventDefault();
    if (!session?.id) {
      return;
    }

    setMutating(true);
    setError('');

    try {
      await requestJson(`${API_BASE}/api/sessions/${session.id}/items/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          name: newItemName.trim(),
          price: newItemPrice,
          quantity: Number(newItemQuantity)
        })
      });

      setNewItemName('');
      setNewItemPrice('');
      setNewItemQuantity(1);
      await fetchSession();
    } catch (mutationError) {
      setError(mutationError.message);
    } finally {
      setMutating(false);
    }
  };

  const startEdit = (item) => {
    setEditingItemId(item.id);
    setEditName(item.name);
    setEditPrice(item.price);
    setEditQuantity(item.quantity);
  };

  const saveEdit = async (itemId) => {
    setMutating(true);
    setError('');

    try {
      await requestJson(`${API_BASE}/api/items/${itemId}/`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          name: editName.trim(),
          price: editPrice,
          quantity: Number(editQuantity)
        })
      });

      setEditingItemId(null);
      await fetchSession();
    } catch (mutationError) {
      setError(mutationError.message);
    } finally {
      setMutating(false);
    }
  };

  const deleteItem = async (itemId) => {
    setMutating(true);
    setError('');

    try {
      const response = await fetch(`${API_BASE}/api/items/${itemId}/`, {
        method: 'DELETE'
      });

      if (!response.ok && response.status !== 204) {
        throw new Error(`Delete failed with ${response.status}`);
      }

      if (editingItemId === itemId) {
        setEditingItemId(null);
      }

      await fetchSession();
    } catch (mutationError) {
      setError(mutationError.message);
    } finally {
      setMutating(false);
    }
  };

  return (
    <main className="mx-auto max-w-5xl p-4">
      <h1 className="text-2xl font-bold">{session?.name || 'Session'}</h1>
      <p className="mt-1 text-sm">Invite code: {inviteCode || '-'}</p>
      <p className="text-sm">User: {username}</p>

      {loading ? <p className="mt-3 text-sm">Loading...</p> : null}
      {error ? <p className="mt-3 text-sm text-red-600">{error}</p> : null}

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Members</h2>
        <ul className="mt-2 space-y-1 text-sm">
          {(session?.members || []).map((member) => (
            <li key={member.id} className="rounded border px-2 py-1">
              {(member.user.displayName || member.user.username)} - {member.role} - {member.isOnline ? 'online' : 'offline'}
            </li>
          ))}
          {!loading && (session?.members || []).length === 0 ? <li>No members yet.</li> : null}
        </ul>
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Add Item</h2>
        <form className="mt-2 grid gap-2 md:grid-cols-4" onSubmit={addItem}>
          <input
            className="rounded border px-2 py-1"
            placeholder="Name"
            value={newItemName}
            onChange={(event) => setNewItemName(event.target.value)}
            required
          />
          <input
            className="rounded border px-2 py-1"
            type="number"
            step="0.01"
            min="0"
            placeholder="Price"
            value={newItemPrice}
            onChange={(event) => setNewItemPrice(event.target.value)}
            required
          />
          <input
            className="rounded border px-2 py-1"
            type="number"
            min="1"
            placeholder="Quantity"
            value={newItemQuantity}
            onChange={(event) => setNewItemQuantity(event.target.value)}
            required
          />
          <button type="submit" className="rounded border px-3 py-1" disabled={mutating}>
            {mutating ? 'Saving...' : 'Add'}
          </button>
        </form>
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Bill Items</h2>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                <th className="border px-2 py-1 text-left">Name</th>
                <th className="border px-2 py-1 text-left">Price</th>
                <th className="border px-2 py-1 text-left">Quantity</th>
                <th className="border px-2 py-1 text-left">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(session?.items || []).map((item) => {
                const isEditing = editingItemId === item.id;

                return (
                  <tr key={item.id}>
                    <td className="border px-2 py-1">
                      {isEditing ? (
                        <input
                          className="w-full rounded border px-2 py-1"
                          value={editName}
                          onChange={(event) => setEditName(event.target.value)}
                        />
                      ) : (
                        item.name
                      )}
                    </td>
                    <td className="border px-2 py-1">
                      {isEditing ? (
                        <input
                          className="w-full rounded border px-2 py-1"
                          type="number"
                          step="0.01"
                          min="0"
                          value={editPrice}
                          onChange={(event) => setEditPrice(event.target.value)}
                        />
                      ) : (
                        `$${Number(item.price).toFixed(2)}`
                      )}
                    </td>
                    <td className="border px-2 py-1">
                      {isEditing ? (
                        <input
                          className="w-full rounded border px-2 py-1"
                          type="number"
                          min="1"
                          value={editQuantity}
                          onChange={(event) => setEditQuantity(event.target.value)}
                        />
                      ) : (
                        item.quantity
                      )}
                    </td>
                    <td className="border px-2 py-1">
                      {isEditing ? (
                        <>
                          <button
                            type="button"
                            className="mr-2 rounded border px-2 py-1"
                            onClick={() => saveEdit(item.id)}
                            disabled={mutating}
                          >
                            Save
                          </button>
                          <button
                            type="button"
                            className="rounded border px-2 py-1"
                            onClick={() => setEditingItemId(null)}
                          >
                            Cancel
                          </button>
                        </>
                      ) : (
                        <button type="button" className="mr-2 rounded border px-2 py-1" onClick={() => startEdit(item)}>
                          Edit
                        </button>
                      )}

                      <button
                        type="button"
                        className="rounded border px-2 py-1"
                        onClick={() => deleteItem(item.id)}
                        disabled={mutating}
                      >
                        Delete
                      </button>
                    </td>
                  </tr>
                );
              })}
              {!loading && (session?.items || []).length === 0 ? (
                <tr>
                  <td colSpan={4} className="border px-2 py-3 text-center">
                    No items yet.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </section>
    </main>
  );
}
