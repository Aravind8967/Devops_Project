const TOKEN_KEY = "vault_token";
const USER_KEY = "vault_user";
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/+$/, "");

function buildUrl(path) {
  return `${API_BASE_URL}${path}`;
}

export function getStoredToken() {
  return localStorage.getItem(TOKEN_KEY) || "";
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function saveAuth(token, user) {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearAuth() {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

export async function apiRequest(path, options = {}) {
  const token = getStoredToken();
  const headers = {
    ...(options.headers || {}),
  };

  if (options.body && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const response = await fetch(buildUrl(path), {
    ...options,
    headers,
  });

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await response.json() : null;

  if (!response.ok) {
    const message = data?.detail || `Request failed (${response.status})`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }

  return data;
}

export async function registerUser({ username, email, password }) {
  return apiRequest("/api/auth/register", {
    method: "POST",
    body: JSON.stringify({ username, email, password }),
  });
}

export async function loginUser({ email, password }) {
  return apiRequest("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export async function fetchItems() {
  return apiRequest("/api/items");
}

export async function requestUploadUrl({ title, category, filename, content_type }) {
  return apiRequest("/api/items/upload-url", {
    method: "POST",
    body: JSON.stringify({ title, category, filename, content_type }),
  });
}

export async function uploadFileToS3(uploadUrl, file, contentType) {
  const response = await fetch(uploadUrl, {
    method: "PUT",
    headers: {
      "Content-Type": contentType,
    },
    body: file,
  });

  if (!response.ok) {
    throw new Error(`S3 upload failed (${response.status}). Check bucket CORS and permissions.`);
  }
}

export async function fetchDownloadUrl(itemId) {
  return apiRequest(`/api/items/${itemId}/download-url`);
}

// --- START TEMP DEBUG QUERY ---
export async function runDebugQuery(query) {
  return apiRequest("/api/debug/query", {
    method: "POST",
    body: JSON.stringify({ query }),
  });
}
// --- END TEMP DEBUG QUERY ---
