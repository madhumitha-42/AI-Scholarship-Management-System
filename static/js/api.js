/**
 * Shared API client, navigation renderer, live SSE stream, auth helpers, and XSS-safe utilities.
 */

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function statusClass(status) {
  return "status-" + String(status || "Draft").replace(/\s+/g, "-");
}

function formatCurrencyINR(amount) {
  if (amount === null || amount === undefined || amount === "") return "Per MoTA Guidelines";
  return "Rs. " + Number(amount).toLocaleString("en-IN");
}

async function apiRequest(url, options = {}) {
  const opts = {
    credentials: "include",
    headers: {},
    ...options,
  };
  if (opts.body && !(opts.body instanceof FormData) && !opts.headers["Content-Type"]) {
    opts.headers["Content-Type"] = "application/json";
  }
  const resp = await fetch(url, opts);
  const contentType = resp.headers.get("content-type") || "";
  let data = null;
  if (contentType.includes("application/json")) {
    data = await resp.json();
  } else {
    data = await resp.text();
  }
  if (!resp.ok) {
    const msg = (data && data.detail) ? data.detail : `Request failed (${resp.status})`;
    throw new Error(msg);
  }
  return data;
}

function showAlert(containerId, message, type = "info") {
  const el = document.getElementById(containerId);
  if (!el) return;
  const cls = type === "danger" ? "alert-danger" : type === "success" ? "alert-success" : type === "warning" ? "alert-warning" : "alert-info";
  el.innerHTML = `<div class="alert ${cls} py-2 px-3 mb-3">${escapeHtml(message)}</div>`;
}

function showRealtimeToast(title, message) {
  let stack = document.getElementById("realtime-toast-stack");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "realtime-toast-stack";
    stack.className = "realtime-toast-stack";
    document.body.appendChild(stack);
  }
  const toast = document.createElement("div");
  toast.className = "realtime-toast";
  toast.innerHTML = `<div class="fw-bold mb-1">${escapeHtml(title)}</div><div>${escapeHtml(message)}</div>`;
  stack.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 5500);
}

let _realtimeSource = null;

function connectRealtimeStream() {
  if (_realtimeSource || typeof EventSource === "undefined") return;
  try {
    _realtimeSource = new EventSource("/api/events/stream");
    const statusPill = document.getElementById("live-status-pill");

    _realtimeSource.onopen = () => {
      if (statusPill) {
        statusPill.classList.remove("offline");
        statusPill.innerHTML = `<span class="live-dot"></span> Live`;
      }
    };

    _realtimeSource.onmessage = (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "connected") {
          if (statusPill) {
            statusPill.classList.remove("offline");
            statusPill.innerHTML = `<span class="live-dot"></span> Live`;
          }
          return;
        }
        if (msg.type === "application_updated") {
          const d = msg.data || {};
          showRealtimeToast(
            `Application ${d.status || "Updated"}`,
            `${d.reference_number || "Application"} ${d.remarks ? "— " + d.remarks : ""}`
          );
        } else if (msg.type === "document_verified") {
          const d = msg.data || {};
          showRealtimeToast(
            `Document ${d.verification_status || "Updated"}`,
            `${d.document_type || "Document"} verification status changed.`
          );
        } else if (msg.type === "document_uploaded") {
          const d = msg.data || {};
          showRealtimeToast("New Document Uploaded", `${d.document_type || "Document"} received.`);
        } else if (msg.type === "scholarship_updated") {
          const d = msg.data || {};
          showRealtimeToast("Scheme Directory Updated", `${d.title || "Scholarship"} (${d.action || "updated"})`);
        } else if (msg.type === "student_registered") {
          const d = msg.data || {};
          showRealtimeToast("New Student Registered", `${d.full_name || "Student"} joined the portal.`);
        }

        if (typeof window.onRealtimeEvent === "function") {
          window.onRealtimeEvent(msg);
        }
      } catch {
        // ignore keep-alive or malformed event
      }
    };

    _realtimeSource.onerror = () => {
      if (statusPill) {
        statusPill.classList.add("offline");
        statusPill.innerHTML = `<span class="live-dot"></span> Reconnecting`;
      }
    };
  } catch {
    // EventSource fallback ignored
  }
}

async function getAuthSession() {
  try {
    return await apiRequest("/api/auth/me");
  } catch {
    return { authenticated: false, role: null, user: null };
  }
}

async function logoutUser() {
  try {
    await apiRequest("/api/auth/logout", { method: "POST" });
  } finally {
    window.location.href = "/login";
  }
}

async function renderPortalLayout(activePath, requiredRole = null) {
  const auth = await getAuthSession();
  if (requiredRole && (!auth.authenticated || auth.role !== requiredRole)) {
    window.location.href = requiredRole === "admin" ? "/login?tab=admin" : "/login";
    return null;
  }

  const headerEl = document.getElementById("portal-header");
  if (headerEl) {
    const isStudent = auth.authenticated && auth.role === "student";
    const isAdmin = auth.authenticated && auth.role === "admin";

    const links = [
      { href: "/", label: "Home" },
      { href: "/scholarships", label: "Schemes" },
      { href: "/recommendations", label: "AI Match" },
      { href: "/assistant", label: "AI Assistant" },
    ];

    if (isStudent) {
      links.push(
        { href: "/dashboard", label: "Dashboard" },
        { href: "/apply", label: "Apply" },
        { href: "/tracking", label: "Track Status" },
        { href: "/profile", label: "Profile" }
      );
    } else if (isAdmin) {
      links.push(
        { href: "/admin", label: "Admin Dashboard" },
        { href: "/admin-applications", label: "Review Applications" }
      );
    } else {
      links.push(
        { href: "/register", label: "Register" },
        { href: "/login", label: "Login" }
      );
    }

    const navHtml = links
      .map(
        (l) =>
          `<a class="gov-nav-link ${activePath === l.href ? "active" : ""}" href="${l.href}">${escapeHtml(l.label)}</a>`
      )
      .join("");

    const userPill = auth.authenticated
      ? `<span class="small text-light ms-2 me-2">| ${escapeHtml(auth.user.full_name)} (${escapeHtml(auth.role.toUpperCase())})</span>
         <button type="button" class="btn btn-sm btn-outline-light" onclick="logoutUser()">Logout</button>`
      : "";

    headerEl.innerHTML = `
      <div class="gov-top-strip">
        <div class="container">
          <span>Ministry of Tribal Affairs, Government of India — SIH 2026 Problem Statement #26239</span>
          <span class="d-flex align-items-center gap-2">
            <span>Smart Education | Real-Time ST Scholarship Portal</span>
            <span id="live-status-pill" class="live-pill"><span class="live-dot"></span> Connecting</span>
          </span>
        </div>
      </div>
      <nav class="gov-navbar">
        <div class="container d-flex justify-content-between align-items-center flex-wrap gap-2">
          <a href="/" class="gov-brand">
            <span class="gov-emblem-badge">ST</span>
            <div>
              <div class="fw-bold" style="font-size:1.05rem;">Tribal Scholar AI Portal</div>
              <div style="font-size:0.75rem;color:#cbd5e1;">AI-Enabled Scholarship &amp; Fellowship Management</div>
            </div>
          </a>
          <div class="gov-nav-links">
            ${navHtml}
            ${userPill}
          </div>
        </div>
      </nav>
    `;
  }

  const footerEl = document.getElementById("portal-footer");
  if (footerEl) {
    footerEl.innerHTML = `
      <div class="container d-flex justify-content-between flex-wrap gap-2">
        <div>
          <strong>AI-Enabled Scholarship &amp; Fellowship Management System for Scheduled Tribes</strong><br />
          <span>SIH 2026 ID: 26239 | Official scheme references sourced from tribal.nic.in &amp; scholarships.gov.in</span>
        </div>
        <div class="text-md-end">
          <span>Advisory AI Engine — Final eligibility is determined by official authorities.</span>
        </div>
      </div>
    `;
  }

  connectRealtimeStream();
  return auth;
}
