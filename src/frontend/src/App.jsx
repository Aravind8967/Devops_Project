import { useEffect, useState } from "react";
import { api, uploadToS3 } from "./api";

const CATEGORIES = ["Receipt", "Invoice", "ID Document", "Contract", "Tax", "Other"];

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("vault_token") || "");
  const [user, setUser] = useState(() => JSON.parse(localStorage.getItem("vault_user") || "null"));

  const [mode, setMode] = useState("login");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [loading, setLoading] = useState(false);

  const [items, setItems] = useState([]);
  const [file, setFile] = useState(null);

  // --- START TEMP DEBUG QUERY ---
  const [debugOpen, setDebugOpen] = useState(false);
  const [debugSql, setDebugSql] = useState("SHOW TABLES;");
  const [debugResult, setDebugResult] = useState(null);
  // --- END TEMP DEBUG QUERY ---

  function logout() {
    localStorage.removeItem("vault_token");
    localStorage.removeItem("vault_user");
    setToken("");
    setUser(null);
    setItems([]);
  }

  async function loadItems() {
    try {
      const data = await api("/api/items");
      setItems(data.items || []);
    } catch (err) {
      if (err.status === 401) {
        logout();
        setError("Session expired. Please sign in again.");
      } else {
        setError(err.message);
      }
    }
  }

  useEffect(() => {
    if (token) loadItems();
  }, [token]);

  async function handleAuth(e) {
    e.preventDefault();
    setError("");
    setMessage("");
    setLoading(true);
    const form = new FormData(e.target);

    try {
      if (mode === "register") {
        await api("/api/auth/register", {
          method: "POST",
          body: JSON.stringify({
            username: form.get("username"),
            email: form.get("email"),
            password: form.get("password"),
          }),
        });
        setMessage("Account created! Please sign in.");
        setMode("login");
        e.target.reset();
      } else {
        const data = await api("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: form.get("email"),
            password: form.get("password"),
          }),
        });
        localStorage.setItem("vault_token", data.access_token);
        localStorage.setItem("vault_user", JSON.stringify(data.user));
        setToken(data.access_token);
        setUser(data.user);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) return;
    setError("");
    setMessage("");
    setLoading(true);

    const form = new FormData(e.target);
    const contentType = file.type || "application/octet-stream";

    try {
      const presigned = await api("/api/items/upload-url", {
        method: "POST",
        body: JSON.stringify({
          title: form.get("title"),
          category: form.get("category"),
          filename: file.name,
          content_type: contentType,
        }),
      });
      await uploadToS3(presigned.upload_url, file, presigned.content_type);
      e.target.reset();
      setFile(null);
      setMessage("Uploaded successfully.");
      await loadItems();
    } catch (err) {
      if (err.status === 401) logout();
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleDownload(itemId) {
    setError("");
    try {
      const data = await api(`/api/items/${itemId}/download-url`);
      window.open(data.download_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      if (err.status === 401) logout();
      setError(err.message);
    }
  }

  // --- START TEMP DEBUG QUERY ---
  async function handleDebugQuery(e) {
    e.preventDefault();
    setError("");
    setDebugResult(null);
    try {
      const data = await api("/api/debug/query", {
        method: "POST",
        body: JSON.stringify({ query: debugSql }),
      });
      setDebugResult(data);
    } catch (err) {
      setError(err.message);
    }
  }
  // --- END TEMP DEBUG QUERY ---

  if (!token) {
    return (
      <div className="auth-wrapper">
        <div className="auth-card">
          <span className="brand-mark">Document Vault</span>
          <h1>{mode === "login" ? "Sign in" : "Create account"}</h1>
          <p className="subtitle">AWS DevOps showcase app</p>

          <div className="auth-toggle">
            <button
              type="button"
              className={`toggle-btn ${mode === "login" ? "active" : ""}`}
              onClick={() => { setMode("login"); setError(""); setMessage(""); }}
            >
              Sign In
            </button>
            <button
              type="button"
              className={`toggle-btn ${mode === "register" ? "active" : ""}`}
              onClick={() => { setMode("register"); setError(""); setMessage(""); }}
            >
              Register
            </button>
          </div>

          {error && <div className="alert alert-error">{error}</div>}
          {message && <div className="alert alert-success">{message}</div>}

          <form className="form-stack" onSubmit={handleAuth}>
            {mode === "register" && (
              <div className="field">
                <label>Username</label>
                <input name="username" type="text" placeholder="aravind" required />
              </div>
            )}
            <div className="field">
              <label>Email</label>
              <input name="email" type="email" placeholder="you@example.com" required />
            </div>
            <div className="field">
              <label>Password</label>
              <input name="password" type="password" placeholder="Min 6 characters" required />
            </div>
            <button className="btn btn-primary" type="submit" disabled={loading}>
              {loading ? "Please wait..." : mode === "login" ? "Sign In" : "Create Account"}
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
              <strong>{user?.username || user?.email}</strong>
            </span>
            <button className="btn btn-secondary btn-sm" onClick={logout}>Logout</button>
          </div>
        </div>
      </header>

      <main className="container">
        {error && <div className="alert alert-error">{error}</div>}
        {message && <div className="alert alert-success">{message}</div>}

        <section className="card">
          <div className="card-header">
            <h2>Upload Document</h2>
          </div>
          <form className="upload-grid" onSubmit={handleUpload}>
            <div className="field">
              <label>Title</label>
              <input name="title" type="text" placeholder="Electricity Bill" required />
            </div>
            <div className="field">
              <label>Category</label>
              <select name="category" defaultValue={CATEGORIES[0]}>
                {CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div className="field">
              <label>File</label>
              <input type="file" onChange={(e) => setFile(e.target.files?.[0] || null)} required />
            </div>
            <button className="btn btn-primary" type="submit" disabled={loading}>
              {loading ? "Uploading..." : "Upload"}
            </button>
          </form>
        </section>

        <section className="card">
          <div className="card-header">
            <h2>My Documents</h2>
            <button className="btn btn-secondary btn-sm" onClick={loadItems}>Refresh</button>
          </div>

          {items.length === 0 ? (
            <div className="empty-state">No documents yet.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Title</th>
                    <th>Category</th>
                    <th>Filename</th>
                    <th>Uploaded</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.id}>
                      <td>{item.title}</td>
                      <td><span className="badge">{item.category}</span></td>
                      <td>{item.filename}</td>
                      <td>{new Date(item.created_at).toLocaleString()}</td>
                      <td>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => handleDownload(item.id)}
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
            <h2>Admin DB Query <span className="debug-badge">Temp</span></h2>
            <button className="btn btn-secondary btn-sm" onClick={() => setDebugOpen(!debugOpen)}>
              {debugOpen ? "Hide" : "Open"}
            </button>
          </div>
          {debugOpen && (
            <>
              <form className="form-stack" onSubmit={handleDebugQuery}>
                <textarea
                  rows={3}
                  value={debugSql}
                  onChange={(e) => setDebugSql(e.target.value)}
                  required
                />
                <div>
                  <button className="btn btn-primary btn-sm" type="submit">Execute Query</button>
                </div>
              </form>
              {debugResult && (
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
