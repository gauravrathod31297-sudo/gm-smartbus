export async function api<T>(path: string, method = 'GET', data?: unknown, csrf?: string): Promise<T> {
 const response = await fetch('/api'+path, { method, credentials: 'same-origin', cache: 'no-store', headers: { 'Content-Type': 'application/json', ...(csrf ? { 'X-CSRF-Token': csrf } : {}) }, ...(data ? { body: JSON.stringify(data) } : {}) });
 if (!response.headers.get('content-type')?.includes('application/json')) throw new Error('The service is temporarily unavailable. Please try again.');
 const body = await response.json();
 if (response.status === 401 && !['/auth/login','/auth/challenge','/auth/verify'].includes(path) && typeof window !== 'undefined') window.dispatchEvent(new Event('gm:session-expired'));
 if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : 'Please check the form and try again.');
 return body;
}
export type Profile = { id: string; name: string; email: string; role: string; code: string; csrf: string; permissions: string[] };
