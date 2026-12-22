import { useEffect, useState } from "react";
import {
  clearAuth,
  fetchDownloadUrl,
  fetchItems,
  getStoredToken,
  getStoredUser,
  loginUser,
  registerUser,
  requestUploadUrl,
  saveAuth,
  uploadFileToS3,
  // --- START TEMP DEBUG QUERY ---
  runDebugQuery,
  // --- END TEMP DEBUG QUERY ---
} from "./api";

const CATEGORIES = ["Receipt", "Invoice", "ID Document", "Contract", "Tax", "Other"];

function formatDate(value) {
  if (!value) return "-";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? String(value) : date.toLocaleString();
}

export default function App() {
  const [token, setToken] = useState(getStoredToken);
  const [user, setUser] = useState(getStoredUser);

  // Auth form state
  const [authMode, setAuthMode] = useState("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authLoading, setAuthLoading] = useState(false);
  const [authError, setAuthError] = useState("");
  const [authMessage, setAuthMessage] = useState("");

  // Dashboard state
  const [items, setItems] = useState([]);
  const [itemsLoading, setItemsLoading] = useState(false);
  const [dashboardError, setDashboardError] = useState("");
  const [dashboardMessage, setDashboardMessage] = useState("");

  // Upload form state
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState(CATEGORIES[0]);
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [fileInputKey, setFileInputKey] = useState(0);

  // --- START TEMP DEBUG QUERY ---
  const [debugOpen, setDebugOpen] = useState(false);
  const [debugSql, setDebugSql] = useState("SHOW TABLES;");
  const [debugLoading, setDebugLoading] = useState(false);
  const [debugError, setDebugError] = useState("");
  const [debugResult, setDebugResult] = useState(null);
  // --- END TEMP DEBUG QUERY ---

  async function loadItems() {
    setItemsLoading(true);
    setDashboardError("");
    try {
      const data = await fetchItems();
      setItems(data.items || []);
    } catch (err) {
      if (err.status === 401) {
        handleLogout();
        setAuthError("Session expired. Please sign in again.");
      } else {
        setDashboardError(err.message);
      }
    } finally {
      setItemsLoading(false);
    }
  }

  useEffect(() => {
    if (token) {
      loadItems();
    }
  }, [token]);

  function handleLogout() {
    clearAuth();
    setToken("");
    setUser(null);
    setItems([]);
    setDashboardError("");
    setDashboardMessage("");
  }

  async function handleAuthSubmit(e) {
    e.preventDefault();
    setAuthError("");
    setAuthMessage("");
    setAuthLoading(true);

    try {
      if (authMode === "register") {
        await registerUser({ username, email, password });
        setAuthMessage("Account created! You can now sign in.");
        setAuthMode("login");
        setPassword("");
      } else {
        const data = await loginUser({ email, password });
        saveAuth(data.access_token, data.user);
        setToken(data.access_token);
        setUser(data.user);
        setUsername("");
        setEmail("");
        setPassword("");
      }
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleUpload(e) {
    e.preventDefault();
    setDashboardError("");
    setDashboardMessage("");

    if (!file) {
      setDashboardError("Please choose a file to upload.");
      return;
    }

    const contentType = file.type || "application/octet-stream";
    setUploading(true);
    try {
      // Step 1: Request presigned PUT URL & create item metadata in MySQL
      const presigned = await requestUploadUrl({
        title: title.trim(),
        category,
        filename: file.name,
        content_type: contentType,
      });

      // Step 2: Upload binary directly to S3 with matching Content-Type
      await uploadFileToS3(presigned.upload_url, file, presigned.content_type || contentType);

      setTitle("");
      setCategory(CATEGORIES[0]);
      setFile(null);
      setFileInputKey((prev) => prev + 1);
      setDashboardMessage("Document uploaded successfully.");
      await loadItems();
    } catch (err) {
      if (err.status === 401) {
        handleLogout();
        setAuthError("Session expired. Please sign in again.");
      } else {
        setDashboardError(err.message);
      }
    } finally {
      setUploading(false);
    }
  }

  async function handleViewDownload(itemId) {
    setDashboardError("");
    try {
      const data = await fetchDownloadUrl(itemId);
      window.open(data.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      if (err.status === 401) {
        handleLogout();
        setAuthError("Session expired. Please sign in again.");
      } else {
        setDashboardError(err.message);
      }
    }
  }

  // --- START TEMP DEBUG QUERY ---
  async function handleDebugQuery(e) {
    e.preventDefault();
    setDebugError("");
    setDebugResult(null);
    setDebugLoading(true);
    try {
      const data = await runDebugQuery(debugSql);
      setDebugResult(data);
    } catch (err) {
      setDebugError(err.message);
    } finally {
      setDebugLoading(false);
    }
  }
  // --- END TEMP DEBUG QUERY ---

  if (!token) {
    return (
      <div className="auth-wrapper">
        <div className="auth-card">
          <span className="brand-mark">Personal Document Vault</span>
          <h1>{authMode === "login" ? "Sign in" : "Create account"}</h1>
          <p className="subtitle">
            Securely store and retrieve your receipts and personal documents.
          </p>

          <div className="auth-toggle">
            <button
              type="button"
              className={`toggle-btn ${authMode === "login" ? "active" : ""}`}
              onClick={() => {
                setAuthMode("login");
                setAuthError("");
                setAuthMessage("");
              }}
            >
              Sign In
            </button>
            <button
              type="button"
              className={`toggle-btn ${authMode === "register" ? "active" : ""}`}
              onClick={() => {
                setAuthMode("register");
                setAuthError("");
                setAuthMessage("");
              }}
            >
              Create Account
            </button>
          </div>

          {authError && <div className="alert alert-error">{authError}</div>}
          {authMessage && <div className="alert alert-success">{authMessage}</div>}

          <form className="form-stack" onSubmit={handleAuthSubmit}>
            {authMode === "register" && (
              <div className="field">
                <label htmlFor="username">Username</label>
                <input
                  id="username"
                  type="text"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="aravind"
                  required
                />
              </div>
            )}

            <div className="field">
              <label htmlFor="email">Email</label>
              <input
                id="email"
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                required
              />
            </div>

            <div className="field">
              <label htmlFor="password">Password</label>
              <input
                id="password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimum 6 characters"
                minLength={authMode === "register" ? 6 : undefined}
                required
              />
            </div>

            <button className="btn btn-primary" type="submit" disabled={authLoading}>
              {authLoading
                ? "Please wait..."
                : authMode === "login"
                ? "Sign In"
                : "Create Account"}
            </button>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <header className="topbar">
        <div className="topbar-inner">
          <h1>Personal Document Vault</h1>
          <div className="topbar-right">
            <span className="user-pill">
              Signed in as <strong>{user?.username || user?.email}</strong>
            </span>
            <button type="button" className="btn btn-secondary btn-sm" onClick={handleLogout}>
              Logout
            </button>
          </div>
        </div>
      </header>

      <main className="container">
        {dashboardError && <div className="alert alert-error">{dashboardError}</div>}
        {dashboardMessage && <div className="alert alert-success">{dashboardMessage}</div>}

        <section className="card">
          <div className="card-header">
            <h2>Upload Document</h2>
          </div>
          <form className="upload-grid" onSubmit={handleUpload}>
            <div className="field">
              <label htmlFor="title">Title</label>
              <input
                id="title"
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Electricity Bill - Dec"
                required
              />
            </div>

            <div className="field">
              <label htmlFor="category">Category</label>
              <select
                id="category"
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              >
                {CATEGORIES.map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </div>

            <div className="field">
              <label htmlFor="file">File</label>
              <input
                key={fileInputKey}
                id="file"
                type="file"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
                required
              />
            </div>

            <button className="btn btn-primary" type="submit" disabled={uploading}>
              {uploading ? "Uploading..." : "Upload"}
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-header">
            <h2>My Documents</h2>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={loadItems}
              disabled={itemsLoading}
            >
              {itemsLoading ? "Refreshing..." : "Refresh"}
            </button>
          </div>

          {itemsLoading && items.length === 0 ? (
            <div className="empty-state">Loading documents...</div>
          ) : items.length === 0 ? (
            <div className="empty-state">
              No documents uploaded yet. Upload your first receipt above.
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Category</th>
                    <th>Filename</th>
                    <th>Uploaded Date</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.id}>
                      <td>{item.title}</td>
                      <td>
                        <span className="badge">{item.category}</span>
                      </td>
                      <td>{item.filename}</td>
                      <td>{formatDate(item.created_at)}</td>
                      <td>
                        <button
                          type="button"
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleViewDownload(item.id)}
                        >
                          View / Download
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* --- START TEMP DEBUG QUERY --- */}
        <section className="card">
          <div className="card-header">
            <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
              <h2>Admin DB Query (Temp)</h2>
              <span className="debug-badge">Temporary</span>
            </div>
            <button
              type="button"
              className="btn btn-secondary btn-sm"
              onClick={() => setDebugOpen((prev) => !prev)}
            >
              {debugOpen ? "Hide" : "Open"}
            </button>
          </div>

          {debugOpen && (
            <>
              {debugError && <div className="alert alert-error">{debugError}</div>}
              <form className="form-stack" onSubmit={handleDebugQuery}>
                <div className="field">
                  <label htmlFor="debug-sql">SQL Query</label>
                  <textarea
                    id="debug-sql"
                    rows={3}
                    value={debugSql}
                    onChange={(e) => setDebugSql(e.target.value)}
                    placeholder="SELECT * FROM users;"
                    required
                  />
                </div>
                <div>
                  <button className="btn btn-primary btn-sm" type="submit" disabled={debugLoading}>
                    {debugLoading ? "Running..." : "Execute Query"}
                  </button>
                </div>
              </form>
              {debugResult !== null && (
                <pre className="json-output">{JSON.stringify(debugResult, null, 2)}</pre>
              )}
            </>
          )}
        </section>
        {/* --- END TEMP DEBUG QUERY --- */}
      </main>
    </div>
  );
}
