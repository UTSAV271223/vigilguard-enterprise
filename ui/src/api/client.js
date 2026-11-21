const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8001';
const TOKEN_STORAGE_KEY = 'vg_analyst_bearer_token';
const USER_STORAGE_KEY = 'vg_analyst_username';

class VigilGuardApiClient {
  getToken() {
    return sessionStorage.getItem(TOKEN_STORAGE_KEY);
  }

  getUsername() {
    return sessionStorage.getItem(USER_STORAGE_KEY) || 'analyst';
  }

  isAuthenticated() {
    return Boolean(this.getToken());
  }

  clearSession() {
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(USER_STORAGE_KEY);
  }

  async login(username, password) {
    const formBody = new URLSearchParams();
    formBody.append('username', username);
    formBody.append('password', password);

    const response = await fetch(`${API_BASE_URL}/v1/auth/token`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: formBody.toString(),
    });

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || `Authentication failed (${response.status})`);
    }

    const data = await response.json();
    sessionStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
    sessionStorage.setItem(USER_STORAGE_KEY, username);
    return data;
  }

  async request(path, options = {}) {
    const token = this.getToken();
    if (!token) throw new Error('NO_ACTIVE_SESSION');

    const headers = {
      Accept: 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...options.headers,
      Authorization: `Bearer ${token}`,
    };

    const response = await fetch(`${API_BASE_URL}${path}`, { ...options, headers });

    if (response.status === 401) {
      this.clearSession();
      throw new Error('SESSION_EXPIRED');
    }

    if (!response.ok) {
      const errData = await response.json().catch(() => ({}));
      throw new Error(errData.detail || `API Error (${response.status})`);
    }

    return response.json();
  }

  getOverview() {
    return this.request('/v1/analyst/overview');
  }

  getTransactions({ limit = 50, decision = '' } = {}) {
    const params = new URLSearchParams({ limit: String(limit) });
    if (decision && decision !== 'ALL') params.set('decision', decision);
    return this.request(`/v1/analyst/transactions?${params.toString()}`);
  }

  simulateLiveTransaction(payload) {
    return this.request('/v1/transactions', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  submitOverride({ transaction_id, new_decision, analyst_label, reason }) {
    return this.request('/v1/analyst/override', {
      method: 'POST',
      body: JSON.stringify({
        transaction_id,
        new_decision,
        analyst_label,
        reason,
      }),
    });
  }
}

export const apiClient = new VigilGuardApiClient();