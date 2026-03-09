'use client';

import { useParams, useSearchParams } from 'next/navigation';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || 'http://localhost:8000';
const WS_BASE = process.env.NEXT_PUBLIC_WS_BASE || 'ws://localhost:8000';

const GET_SESSION_QUERY = `
  query GetSession($inviteCode: String!) {
    session(inviteCode: $inviteCode) {
      id
      name
      inviteCode
      status
      taxRate
      tipPercent
      leader {
        username
        displayName
      }
      receiptJobs {
        id
        status
        sourceFileName
        errorMessage
        progressCurrent
        progressTotal
        createdAt
        finishedAt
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
        claims {
          id
          status
          quantity
          memberUsername
          memberDisplayName
        }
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

function normalizeWsClaim(claim) {
  const memberUsername = claim.member_username || claim.memberUsername || '';
  const memberDisplayName = claim.member_display || claim.memberDisplayName || memberUsername;

  return {
    id: claim.id,
    status: claim.status,
    memberUsername,
    memberDisplayName,
    quantity: claim.quantity ?? 1,
  };
}

function normalizeWsItem(item) {
  return {
    ...item,
    claims: (item.claims || []).map(normalizeWsClaim),
  };
}

function upsertReceiptJobInSession(prevSession, job) {
  if (!prevSession || !job?.id) {
    return prevSession;
  }

  const currentJobs = prevSession.receiptJobs || [];
  const existingIndex = currentJobs.findIndex((receiptJob) => receiptJob.id === job.id);

  let nextJobs;
  if (existingIndex === -1) {
    nextJobs = [job, ...currentJobs];
  } else {
    nextJobs = [...currentJobs];
    nextJobs[existingIndex] = {
      ...nextJobs[existingIndex],
      ...job,
    };
  }

  nextJobs.sort((a, b) => {
    const aTime = a.createdAt ? Date.parse(a.createdAt) : 0;
    const bTime = b.createdAt ? Date.parse(b.createdAt) : 0;
    return bTime - aTime;
  });

  return {
    ...prevSession,
    receiptJobs: nextJobs,
  };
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

  const [claimingItemId, setClaimingItemId] = useState(null);
  const [claimQuantities, setClaimQuantities] = useState({});
  const [claimQuery, setClaimQuery] = useState('');
  const [claimingByQuery, setClaimingByQuery] = useState(false);
  const [wsStatus, setWsStatus] = useState('disconnected');
  const wsRef = useRef(null);
  const completedReceiptRefetchJobIdRef = useRef(null);
  const [newItemName, setNewItemName] = useState('');
  const [newItemPrice, setNewItemPrice] = useState('');
  const [newItemQuantity, setNewItemQuantity] = useState(1);
  const [receiptFile, setReceiptFile] = useState(null);
  const [uploadingReceipt, setUploadingReceipt] = useState(false);
  const [dismissedJobId, setDismissedJobId] = useState(null);
  const [taxInput, setTaxInput] = useState('');
  const [tipInput, setTipInput] = useState('');
  const [savingTaxTip, setSavingTaxTip] = useState(false);
  
  const [editingItemId, setEditingItemId] = useState(null);
  const [editName, setEditName] = useState('');
  const [editPrice, setEditPrice] = useState('');
  const [editQuantity, setEditQuantity] = useState(1);

  const latestReceiptJob = useMemo(() => {
    if (!session?.receiptJobs?.length) {
      return null;
    }

    return session.receiptJobs[0];
  }, [session]);

  const visibleReceiptJob = useMemo(() => {
    if (!latestReceiptJob) {
      return null;
    }

    if (latestReceiptJob.id === dismissedJobId && latestReceiptJob.status === 'COMPLETED') {
      return null;
    }

    return latestReceiptJob;
  }, [latestReceiptJob, dismissedJobId]);

  const fetchSession = useCallback(async ({ silent = false } = {}) => {
    if (!inviteCode) {
      return;
    }

    if (!silent) {
      setLoading(true);
    }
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
      if (!silent) {
        setLoading(false);
      }
    }
  }, [inviteCode]);

  useEffect(() => {
    fetchSession();
  }, [fetchSession]);

  useEffect(() => {
    if (!inviteCode) return;

    let reconnectTimer = null;

    function connect() {
      const ws = new WebSocket(`${WS_BASE}/ws/bill/${inviteCode}/?username=${encodeURIComponent(username)}`);
      wsRef.current = ws;
      setWsStatus('connecting');

      ws.onopen = () => {
        setWsStatus('connected');
      };

      ws.onmessage = (event) => {
        let msg;
        try {
          msg = JSON.parse(event.data);
        } catch {
          return;
        }

        if (msg.type === 'ITEM_UPDATED') {
          const updatedItem = normalizeWsItem(msg.item || {});
          setSession((prev) => {
            if (!prev) return prev;
            return {
              ...prev,
              items: prev.items.map((item) =>
                item.id === updatedItem.id
                  ? {
                    ...item,
                    ...updatedItem,
                  }
                  : item
              ),
            };
          });
        }
        if (msg.type === 'ITEM_CREATED') {
          const createdItem = normalizeWsItem(msg.item || {});
          setSession((prev) => {
            if (!prev) return prev;
            const exists = prev.items.some((i) => i.id === createdItem.id);
            if (exists) return prev;
            return { ...prev, items: [...prev.items, createdItem] };
          });
        }
        if (msg.type === 'ITEM_DELETED') {
          setSession((prev) => {
            if (!prev) return prev;
            return { ...prev, items: prev.items.filter((i) => i.id !== msg.item_id) };
          });
        }
        if (msg.type === 'MEMBER_JOINED') {
          setSession((prev) => {
            if (!prev) return prev;
            const already = prev.members.some((m) => m.id === msg.member.id);
            if (already) return prev;
            return { ...prev, members: [...prev.members, msg.member] };
          });
        }
        if (msg.type === 'JOB_QUEUED' || msg.type === 'JOB_PROGRESS' || msg.type === 'JOB_COMPLETED' || msg.type === 'JOB_FAILED') {
          setSession((prev) => upsertReceiptJobInSession(prev, msg.job));

          if (msg.type === 'JOB_COMPLETED' && msg.job?.id) {
            if (completedReceiptRefetchJobIdRef.current !== msg.job.id) {
              completedReceiptRefetchJobIdRef.current = msg.job.id;
              fetchSession({ silent: true });
            }
          }
        }
      };

      ws.onerror = () => {
        setWsStatus('error');
      };

      ws.onclose = () => {
        setWsStatus('disconnected');
        reconnectTimer = setTimeout(() => {
          fetchSession().then(connect);
        }, 3000);
      };
    }

    connect();

    return () => {
      clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
      }
    };
  }, [inviteCode, fetchSession]);

  const claimItem = async (item) => {
    const rawInput = claimQuantities[item.id];
    const claims = item.claims || [];
    const claimedTotal = claims.reduce((s, c) => s + parseFloat(c.quantity ?? 1), 0);
    const remaining = parseFloat(Math.max(0, item.quantity - claimedTotal).toFixed(2));
    const defaultQty = remaining <= 1 ? remaining : 1;
    const qty = (rawInput === '' || rawInput === undefined) ? defaultQty : parseFloat(rawInput);
    setClaimingItemId(item.id);
    setError('');
    try {
      await requestJson(`${API_BASE}/api/items/${item.id}/claim/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, version: item.version, quantity: qty }),
      });
      setClaimQuantities((prev) => { const next = { ...prev }; delete next[item.id]; return next; });
      await fetchSession();
    } catch (claimError) {
      setError(claimError.message);
      await fetchSession();
    } finally {
      setClaimingItemId(null);
    }
  };

  const claimByQuery = async (event) => {
    event.preventDefault();
    if (!session?.id || !claimQuery.trim()) {
      return;
    }

    setClaimingByQuery(true);
    setError('');
    try {
      await requestJson(`${API_BASE}/api/sessions/${session.id}/claim-by-query/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, query: claimQuery.trim() }),
      });
      setClaimQuery('');
      await fetchSession();
    } catch (claimError) {
      setError(claimError.message);
      await fetchSession();
    } finally {
      setClaimingByQuery(false);
    }
  };

  const releaseItem = async (item) => {
    setClaimingItemId(item.id);
    setError('');
    try {
      await requestJson(`${API_BASE}/api/items/${item.id}/release/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username }),
      });
    } catch (releaseError) {
      setError(releaseError.message);
      await fetchSession();
    } finally {
      setClaimingItemId(null);
    }
  };

  const saveTaxTip = async (event) => {
    event.preventDefault();
    if (!session?.id) return;
    setSavingTaxTip(true);
    setError('');
    try {
      await requestJson(`${API_BASE}/api/sessions/${session.id}/`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tax_rate: taxInput === '' ? undefined : parseFloat(taxInput),
          tip_percent: tipInput === '' ? undefined : parseFloat(tipInput),
        }),
      });
      await fetchSession({ silent: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setSavingTaxTip(false);
    }
  };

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

  const uploadReceipt = async (event) => {
    event.preventDefault();
    if (!session?.id || !receiptFile) {
      return;
    }

    setUploadingReceipt(true);
    setError('');

    try {
      const formData = new FormData();
      formData.append('receipt', receiptFile);

      await requestJson(`${API_BASE}/api/sessions/${session.id}/upload-receipt/`, {
        method: 'POST',
        body: formData,
      });

      setDismissedJobId(null);
      setReceiptFile(null);
      const input = document.getElementById('receipt-upload-input');
      if (input) {
        input.value = '';
      }
      await fetchSession({ silent: true });
    } catch (uploadError) {
      setError(uploadError.message);
    } finally {
      setUploadingReceipt(false);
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

  const myClaimOn = (item) => {
    return item.locked_by_display === username || item.lockedByDisplay === username;
  };


  const myShare = (() => {
    if (!session) return null;
    const items = session.items || [];
    const taxDollar = parseFloat(session.taxRate || session.tax_rate || 0);
    const tipDollar = parseFloat(session.tipPercent || session.tip_percent || 0);

    const grandSubtotal = items.reduce((sum, item) => {
      return sum + parseFloat(item.price) * item.quantity;
    }, 0);

    const mySubtotal = items.reduce((sum, item) => {
      const myClaim = (item.claims || []).find((c) => c.memberUsername === username);
      if (!myClaim) return sum;
      const myQty = parseFloat(myClaim.quantity ?? 1);
      const unitPrice = parseFloat(item.price);
      return sum + unitPrice * myQty;
    }, 0);

    const proportion = grandSubtotal > 0 ? mySubtotal / grandSubtotal : 0;
    const tax = taxDollar * proportion;
    const tip = tipDollar * proportion;
    return { subtotal: mySubtotal, tax, tip, total: mySubtotal + tax + tip, taxDollar, tipDollar, proportion };
  })();



  return (
    <main className="mx-auto max-w-5xl p-4">
      <h1 className="text-2xl font-bold">{session?.name || 'Session'}</h1>
      <span className={`text-xs px-2 py-1 rounded-full ${wsStatus === 'connected' ? 'bg-green-100 text-green-700' :
          wsStatus === 'connecting' ? 'bg-yellow-100 text-yellow-700' :
            'bg-red-100 text-red-700'
        }`}>
        {wsStatus}
      </span>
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
      {myShare && (
        <section className="mt-2 grid gap-2 md:grid-cols-4">
          <h2 className="text-lg font-semibold">Your Share</h2>
          <div className="mt-2 space-y-1 text-sm">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>${myShare.subtotal.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-gray-500">
              <span>Tax ({parseFloat(session?.taxRate || session?.tax_rate || 0).toFixed(1)}$)</span>
              <span>${myShare.tax.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-gray-500">
              <span>Tip ({parseFloat(session?.tipPercent || session?.tip_percent || 0).toFixed(1)}$)</span>
              <span>${myShare.tip.toFixed(2)}</span>
            </div>
            <div className="flex justify-between font-semibold border-t pt-1 mt-1">
              <span>Total</span>
              <span>${myShare.total.toFixed(2)}</span>
            </div>
          </div>
        </section>
      )}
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
      {session?.leader?.username === username && (
        <section className="mt-6">
          <h2 className="text-lg font-semibold">Tax & Tip</h2>
          <form className="mt-2 flex flex-wrap gap-2 items-end" onSubmit={saveTaxTip}>
            <div>
              <label className="block text-xs text-gray-500">Tax ($)</label>
              <input
                className="rounded border px-2 py-1 w-24"
                type="number" step="0.1" min="0"
                placeholder={session.taxRate ?? '0'}
                value={taxInput}
                onChange={(e) => setTaxInput(e.target.value)}
              />
            </div>
            <div>
              <label className="block text-xs text-gray-500">Tip ($)</label>
              <input
                className="rounded border px-2 py-1 w-24"
                type="number" step="0.1" min="0"
                placeholder={session.tipPercent ?? '0'}
                value={tipInput}
                onChange={(e) => setTipInput(e.target.value)}
              />
            </div>
            <button type="submit" className="rounded border px-3 py-1" disabled={savingTaxTip}>
              {savingTaxTip ? 'Saving...' : 'Save'}
            </button>
          </form>
        </section>
      )}
      <section className="mt-6">
        <h2 className="text-lg font-semibold">Import Receipt</h2>
        <form className="mt-2 flex flex-col gap-2 md:flex-row md:items-center" onSubmit={uploadReceipt}>
          <input
            id="receipt-upload-input"
            className="block w-full rounded border px-2 py-1 text-sm md:max-w-sm"
            type="file"
            onChange={(event) => setReceiptFile(event.target.files?.[0] || null)}
            disabled={uploadingReceipt}
          />
          <button
            type="submit"
            className="rounded border px-3 py-1"
            disabled={uploadingReceipt || !receiptFile || !session?.id}
          >
            {uploadingReceipt ? 'Uploading...' : 'Import Receipt'}
          </button>
        </form>

        {visibleReceiptJob ? (
          <div className={`mt-3 flex items-start justify-between gap-3 rounded border p-3 text-sm ${
            visibleReceiptJob.status === 'FAILED'
              ? 'border-red-200 bg-red-50'
              : visibleReceiptJob.status === 'COMPLETED'
                ? 'border-green-200 bg-green-50'
                : visibleReceiptJob.status === 'PROCESSING'
                  ? 'border-blue-200 bg-blue-50'
                  : 'border-amber-200 bg-amber-50'
          }`}>
            <div className="space-y-1">
              <p className="font-medium">Receipt import: {visibleReceiptJob.sourceFileName}</p>
              <p>
                {visibleReceiptJob.status} · {visibleReceiptJob.progressCurrent}/{visibleReceiptJob.progressTotal || 0}
              </p>
              {visibleReceiptJob.status === 'QUEUED' ? (
                <p>Job queued. Waiting for the background worker.</p>
              ) : null}
              {visibleReceiptJob.status === 'PROCESSING' ? (
                <p>Processing in the background. New bill items will appear automatically.</p>
              ) : null}
              {visibleReceiptJob.status === 'COMPLETED' ? (
                <p>Receipt finished processing. Imported items have been appended below.</p>
              ) : null}
              {visibleReceiptJob.status === 'FAILED' ? (
                <p className="text-red-700">
                  Receipt processing failed{visibleReceiptJob.errorMessage ? `: ${visibleReceiptJob.errorMessage}` : '.'}
                </p>
              ) : null}
            </div>
            {visibleReceiptJob.status === 'COMPLETED' || visibleReceiptJob.status === 'FAILED' ? (
              <button
                type="button"
                className="rounded border px-2 py-1 text-xs"
                onClick={() => setDismissedJobId(visibleReceiptJob.id)}
              >
                Dismiss
              </button>
            ) : null}
          </div>
        ) : null}
      </section>

      <section className="mt-6">
        <h2 className="text-lg font-semibold">Bill Items</h2>
        <form className="mt-2 flex flex-col gap-2 md:flex-row md:items-center" onSubmit={claimByQuery}>
          <input
            className="rounded border px-2 py-1 text-sm md:max-w-sm"
            placeholder="Quick claim by item name (e.g. Coke)"
            value={claimQuery}
            onChange={(event) => setClaimQuery(event.target.value)}
          />
          <button
            type="submit"
            className="rounded border px-3 py-1"
            disabled={claimingByQuery || !claimQuery.trim()}
          >
            {claimingByQuery ? 'Claiming...' : 'Claim by Query'}
          </button>
        </form>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr>
                <th className="border px-2 py-1 text-left">Name</th>
                <th className="border px-2 py-1 text-left">Price</th>
                <th className="border px-2 py-1 text-left">Quantity</th>
                <th className="border px-2 py-1 text-left">Claimed by</th>
                <th className="border px-2 py-1 text-left">Actions</th>
              </tr>
            </thead>
            <tbody>
              {(session?.items || []).map((item) => {
                const isEditing = editingItemId === item.id;
                const isClaiming = claimingItemId === item.id;
                const claims = item.claims || [];
                const claimedTotal = parseFloat(
                  claims.reduce((s, c) => s + parseFloat(c.quantity ?? 1), 0).toFixed(2)
                );
                const isMine = claims.some((c) => c.memberUsername === username);
                const isFull = claimedTotal >= item.quantity;
                const canClaim = !isMine && !isFull;
                const isTaken = isFull && !isMine;
                const remaining = parseFloat(Math.max(0, item.quantity - claimedTotal).toFixed(2));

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
                          `${Number.isInteger(claimedTotal) ? claimedTotal : claimedTotal.toFixed(2)}/${item.quantity}`
                      )}
                    </td>
                    <td className="border px-2 py-1">
                      {claims.length === 0 ? (
                        <span className="text-gray-300">—</span>
                      ) : (
                        <div className="flex flex-wrap gap-1">
                          {claims.map((c) => (
                            <span
                              key={c.id}
                              className={`text-xs px-1 rounded ${c.memberUsername === username
                                  ? 'bg-green-100 text-green-700 font-medium'
                                  : 'bg-gray-100 text-gray-600'
                                }`}
                            >
                              {c.memberUsername === username ? 'You' : c.memberDisplayName}
                              {` ×${parseFloat(c.quantity ?? 1)}`}
                            </span>
                          ))}
                        </div>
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
                      {canClaim && (
                        <span className="inline-flex items-center gap-1">
                          <input
                            type="number"
                            className="w-16 rounded border px-1 py-1 text-xs"
                            min="0.01"
                            max={remaining}
                            step="0.01"
                            placeholder={remaining <= 1 ? String(remaining) : '1'}
                            value={claimQuantities[item.id] ?? ''}
                            onChange={(e) =>
                              setClaimQuantities((prev) => ({ ...prev, [item.id]: e.target.value }))
                            }
                          />
                          <button
                            type="button"
                            className="rounded border px-2 py-1 bg-blue-50 hover:bg-blue-100 disabled:opacity-50"
                            onClick={() => claimItem(item)}
                            disabled={isClaiming}
                          >
                            {isClaiming ? '...' : 'Claim'}
                          </button>
                        </span>
                      )}
                      {isMine && (
                        <button
                          type="button"
                          className="rounded border px-2 py-1 bg-yellow-50 hover:bg-yellow-100 disabled:opacity-50"
                          onClick={() => releaseItem(item)}
                          disabled={isClaiming}
                        >
                          {isClaiming ? '...' : 'Release'}
                        </button>
                      )}
                      {isTaken && (
                        <button type="button" className="rounded border px-2 py-1 opacity-40" disabled>
                          Taken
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
