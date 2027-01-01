export const apiRoot =
  document.querySelector('meta[name="api-root"]')?.content || "/api";
export const appRoot =
  document.querySelector('meta[name="app-root"]')?.content || "/";
export const settingsRoot =
  document.querySelector('meta[name="settings-root"]')?.content || "/settings";
export const networkRoot = `${appRoot.replace(/\/+$/, "")}/network` || "/network";
export const iconRoot =
  document.querySelector('meta[name="icon-root"]')?.content || "/static/icons/";

export async function fetchJson(url, options) {
  const method = options?.method || "GET";
  let response;
  try {
    response = await fetch(url, {
      ...options,
      headers: { Accept: "application/json", ...(options?.headers || {}) }
    });
  } catch (error) {
    if (!(error instanceof Error && error.name === "AbortError")) {
      console.error("API connection failed", { method, url, error });
    }
    throw error;
  }

  if (!response.ok) {
    let message = `Richiesta non riuscita (${response.status})`;
    try {
      const body = await response.json();
      if (body.error) message = body.error;
    } catch {
      // Keep the HTTP status message when the response is not JSON.
    }
    console.error("API request failed", {
      method,
      url,
      status: response.status,
      message
    });
    throw new Error(message);
  }

  try {
    return await response.json();
  } catch (error) {
    if (!(error instanceof Error && error.name === "AbortError")) {
      console.error("API response parsing failed", {
        method,
        url,
        status: response.status,
        error
      });
    }
    throw error;
  }
}
