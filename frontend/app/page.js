'use client';

import { useRouter } from 'next/navigation';
import { useState } from 'react';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || 'http://localhost:8000';

const GET_SESSION_QUERY = `
  query GetSession($inviteCode: String!) {
    session(inviteCode: $inviteCode) {
      id
      inviteCode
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

async function getSessionByInvite(inviteCode) {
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
    throw new Error(payload.errors[0].message || 'Unable to fetch session by invite code');
  }

  if (!payload?.data?.session) {
    throw new Error('Session not found for invite code');
  }

  return payload.data.session;
}

export default function HomePage() {
  const router = useRouter();

  const [createName, setCreateName] = useState('');
  const [createLeaderUsername, setCreateLeaderUsername] = useState('');
  const [joinInviteCode, setJoinInviteCode] = useState('');
  const [joinUsername, setJoinUsername] = useState('');

  const [loadingCreate, setLoadingCreate] = useState(false);
  const [loadingJoin, setLoadingJoin] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');

  const handleCreate = async (event) => {
    event.preventDefault();
    setError('');
    setStatus('Creating session...');
    setLoadingCreate(true);

    try {
      const session = await requestJson(`${API_BASE}/api/sessions/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({
          name: createName.trim(),
          leader_username: createLeaderUsername.trim()
        })
      });

      router.push(`/session/${session.invite_code}?username=${encodeURIComponent(createLeaderUsername.trim())}`);
    } catch (submitError) {
      setError(submitError.message);
      setStatus('');
    } finally {
      setLoadingCreate(false);
    }
  };

  const handleJoin = async (event) => {
    event.preventDefault();
    setError('');
    setStatus('Joining session...');
    setLoadingJoin(true);

    try {
      const inviteCode = joinInviteCode.trim().toUpperCase();
      const username = joinUsername.trim();

      const session = await getSessionByInvite(inviteCode);

      await requestJson(`${API_BASE}/api/sessions/${session.id}/join/`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ username })
      });

      router.push(`/session/${inviteCode}?username=${encodeURIComponent(username)}`);
    } catch (submitError) {
      setError(submitError.message);
      setStatus('');
    } finally {
      setLoadingJoin(false);
    }
  };

  return (
    <main className="mx-auto max-w-xl p-4">
      <h1 className="mb-4 text-2xl font-bold">Milestone 1 Basic CRUD</h1>

      <section className="mb-6">
        <h2 className="mb-2 text-lg font-semibold">Create Session</h2>
        <form className="space-y-2" onSubmit={handleCreate}>
          <div>
            <label className="block text-sm" htmlFor="create-session-name">
              Session name
            </label>
            <input
              id="create-session-name"
              className="w-full rounded border px-2 py-1"
              value={createName}
              onChange={(event) => setCreateName(event.target.value)}
              required
            />
          </div>

          <div>
            <label className="block text-sm" htmlFor="create-leader-username">
              Leader username
            </label>
            <input
              id="create-leader-username"
              className="w-full rounded border px-2 py-1"
              value={createLeaderUsername}
              onChange={(event) => setCreateLeaderUsername(event.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="rounded border px-3 py-1"
            disabled={loadingCreate || !createName.trim() || !createLeaderUsername.trim()}
          >
            {loadingCreate ? 'Creating...' : 'Create'}
          </button>
        </form>
      </section>

      <section>
        <h2 className="mb-2 text-lg font-semibold">Join Session</h2>
        <form className="space-y-2" onSubmit={handleJoin}>
          <div>
            <label className="block text-sm" htmlFor="join-invite-code">
              Invite code
            </label>
            <input
              id="join-invite-code"
              className="w-full rounded border px-2 py-1"
              value={joinInviteCode}
              onChange={(event) => setJoinInviteCode(event.target.value.toUpperCase())}
              required
            />
          </div>

          <div>
            <label className="block text-sm" htmlFor="join-username">
              Username
            </label>
            <input
              id="join-username"
              className="w-full rounded border px-2 py-1"
              value={joinUsername}
              onChange={(event) => setJoinUsername(event.target.value)}
              required
            />
          </div>

          <button
            type="submit"
            className="rounded border px-3 py-1"
            disabled={loadingJoin || !joinInviteCode.trim() || !joinUsername.trim()}
          >
            {loadingJoin ? 'Joining...' : 'Join'}
          </button>
        </form>
      </section>

      {status ? <p className="mt-4 text-sm">{status}</p> : null}
      {error ? <p className="mt-2 text-sm text-red-600">{error}</p> : null}
    </main>
  );
}
