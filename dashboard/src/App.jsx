import { useEffect, useRef, useState } from "react";
import { api } from "./api.js";

function Login({ onDone }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    try { await api.login(email, password); onDone(); } catch (err) { setError(err.message); }
  };
  return (
    <form className="card narrow" onSubmit={submit}>
      <h1>NoticeBot admin</h1>
      <input placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} />
      <input placeholder="Password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
      <button>Log in</button>
      {error && <p className="error">{error}</p>}
    </form>
  );
}

function Stats({ stats }) {
  if (!stats) return null;
  const n = stats.notices || {};
  const fb = stats.feedback || { up: 0, down: 0, total: 0, helpful_pct: 0 };
  return (
    <div className="row">
      <div className="card stat"><b>{n.active || 0}</b>active notices</div>
      <div className="card stat"><b>{stats.students}</b>students</div>
      <div className="card stat"><b>{stats.deliveries_sent}</b>delivered</div>
      <div className="card stat"><b>{stats.deliveries_failed}</b>failed</div>
      <div className="card stat"><b>{fb.total ? fb.helpful_pct + "%" : "-"}</b>found helpful ({fb.up} 👍 {fb.down} 👎)</div>
    </div>
  );
}

function Upload({ onDone }) {
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [msg, setMsg] = useState("");
  const submit = async (e) => {
    e.preventDefault();
    setMsg("Processing...");
    try {
      if (file) {
        const form = new FormData();
        form.append("title", title);
        form.append("file", file);
        await api.upload(form);
      } else {
        await api.uploadText(title, text);
      }
      setMsg("Sent to matching students."); setTitle(""); setText(""); setFile(null); onDone();
    } catch (err) { setMsg(err.message); }
  };
  return (
    <form className="card" onSubmit={submit}>
      <h2>Upload a notice</h2>
      <input placeholder="Title" value={title} onChange={(e) => setTitle(e.target.value)} />
      <textarea rows="5" placeholder="Paste notice text, or choose a PDF below" value={text}
                onChange={(e) => setText(e.target.value)} />
      <input type="file" accept=".pdf,.txt" onChange={(e) => setFile(e.target.files[0])} />
      <button>Summarise and send</button> <span>{msg}</span>
    </form>
  );
}

function Notices({ notices, reload }) {
  const [editing, setEditing] = useState(null);
  const editorRef = useRef(null);
  useEffect(() => {
    if (editing && editorRef.current) editorRef.current.scrollIntoView({ behavior: "smooth" });
  }, [editing && editing.notice_id]);
  const save = async () => {
    await api.correct(editing.notice_id, {
      title: editing.title, summary_en: editing.summary_en, summary_ml: editing.summary_ml,
      programme: editing.programme, semester: editing.semester,
    });
    setEditing(null); reload();
  };
  return (
    <div className="card">
      <h2>Notices</h2>
      <table>
        <thead><tr><th>Title</th><th>Audience</th><th>Status</th><th></th></tr></thead>
        <tbody>
          {notices.map((n) => (
            <tr key={n.notice_id}>
              <td>{n.title}</td>
              <td>{n.programme} / sem {n.semester}</td>
              <td>{n.status}</td>
              <td>
                <button onClick={async () => setEditing(await api.notice(n.notice_id))}>Edit</button>{" "}
                {n.status !== "withdrawn" && (
                  <button onClick={async () => { await api.withdraw(n.notice_id); reload(); }}>Withdraw</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {editing && (
        <div className="editor" ref={editorRef}>
          <h3>Correct notice number {editing.notice_id}</h3>
          {["title", "summary_en", "summary_ml", "programme", "semester"].map((f) => (
            <label key={f}>{f}
              <textarea rows={f.startsWith("summary") ? 3 : 1} value={editing[f] || ""}
                        onChange={(e) => setEditing({ ...editing, [f]: e.target.value })} />
            </label>
          ))}
          <button onClick={save}>Save</button> <button onClick={() => setEditing(null)}>Cancel</button>
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [authed, setAuthed] = useState(null);
  const [notices, setNotices] = useState([]);
  const [stats, setStats] = useState(null);
  const reload = async () => {
    setNotices(await api.notices()); setStats(await api.stats());
  };
  useEffect(() => {
    api.me().then(() => setAuthed(true)).catch(() => setAuthed(false));
  }, []);
  useEffect(() => { if (authed) reload(); }, [authed]);

  if (authed === null) return null;
  if (!authed) return <Login onDone={() => setAuthed(true)} />;
  return (
    <main>
      <header><h1>NoticeBot admin</h1>
        <button onClick={async () => { await api.logout(); setAuthed(false); }}>Log out</button></header>
      <Stats stats={stats} />
      <Upload onDone={reload} />
      <Notices notices={notices} reload={reload} />
    </main>
  );
}