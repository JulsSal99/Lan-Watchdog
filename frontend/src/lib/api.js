export const apiRoot =
  document.querySelector('meta[name="api-root"]')?.content || "/api";
export const appRoot =
  document.querySelector('meta[name="app-root"]')?.content || "/";
export const settingsRoot =
  document.querySelector('meta[name="settings-root"]')?.content || "/settings";
export const iconRoot =
  document.querySelector('meta[name="icon-root"]')?.content || "/static/icons/";

export async function fetchJson(url, options) {
  const response = await fetch(url, {
    ...options,
    headers: { Accept: "application/json", ...(options?.headers || {}) }
  });
  if (!response.ok) {
    let message = `Richiesta non riuscita (${response.status})`;
    try {
      const body = await response.json();
      if (body.error) message = body.error;
    } catch {
      // Keep the HTTP status message when the response is not JSON.
    }
    throw new Error(message);
  }
  return response.json();
}
