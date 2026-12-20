(() => {
  const NAV_ITEMS = [
    { key: "toolbox", label: "Toolbox", href: "https://www.webmethodman.com/p/toolbox" },
    { key: "vectors", label: "Vector Explorer", href: "../vectors/index.html" },
    { key: "calculator", label: "Header Calculator", href: "../calculator/index.html" },
    { key: "inspector", label: "Inspector", href: "../inspector/index.html" },
    { key: "repo", label: "GitHub Repo", href: "https://github.com/webMethodMan/wimse-delegation-interop-profile", external: true }
  ];

  const TITLES = {
    vectors: {
      title: "WIMSE Conformance Vector Explorer",
      subtitle: "Interactive reference utility for draft-ezell-wimse-delegation-interop-profile"
    },
    calculator: {
      title: "WIMSE Header Size & Wire-Overhead Calculator",
      subtitle: "Interactive reference utility for draft-ezell-wimse-delegation-interop-profile"
    },
    inspector: {
      title: "MCP Request & Policy Inspector",
      subtitle: "Interactive reference utility for draft-ezell-wimse-delegation-interop-profile"
    }
  };

  function ensureModal() {
    let backdrop = document.getElementById("eaiHelpBackdrop");
    if (backdrop) return backdrop;

    backdrop = document.createElement("div");
    backdrop.id = "eaiHelpBackdrop";
    backdrop.className = "eai-help-backdrop";
    backdrop.setAttribute("role", "dialog");
    backdrop.setAttribute("aria-modal", "true");
    backdrop.setAttribute("aria-hidden", "true");
    backdrop.style.cssText = [
      "position:fixed",
      "inset:0",
      "background:rgba(2,6,23,0.72)",
      "display:none",
      "align-items:center",
      "justify-content:center",
      "padding:16px",
      "z-index:999"
    ].join(";");

    backdrop.innerHTML = `
      <div class="eai-help-modal" style="background:#ffffff;color:#0f172a;border-radius:10px;max-width:720px;width:100%;max-height:85vh;overflow:auto;padding:20px 24px;border-top:4px solid #00a8cc;box-shadow:0 20px 50px rgba(0,0,0,0.35);">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px;">
          <strong style="font-size:1rem;color:#000042;">Tool Help</strong>
          <button id="eaiHelpClose" type="button" style="border:1px solid #cbd5e1;background:#f8fafc;color:#0f172a;border-radius:6px;padding:6px 12px;font-weight:600;cursor:pointer;">Close</button>
        </div>
        <div id="eaiHelpBody" style="font-size:0.9rem;line-height:1.55;color:#334155;"></div>
      </div>
    `;

    document.body.appendChild(backdrop);

    const closeModal = () => {
      backdrop.style.display = "none";
      backdrop.setAttribute("aria-hidden", "true");
    };

    backdrop.addEventListener("click", (ev) => {
      if (ev.target === backdrop) closeModal();
    });
    backdrop.querySelector("#eaiHelpClose").addEventListener("click", closeModal);
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && backdrop.getAttribute("aria-hidden") === "false") closeModal();
    });

    return backdrop;
  }

  async function openHelpModal(relativePath = "./help.html") {
    const backdrop = ensureModal();
    const body = backdrop.querySelector("#eaiHelpBody");
    body.innerHTML = "<p>Loading help...</p>";
    backdrop.style.display = "flex";
    backdrop.setAttribute("aria-hidden", "false");

    try {
      const res = await fetch(relativePath, { cache: "no-cache" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const html = await res.text();
      const doc = new DOMParser().parseFromString(html, "text/html");
      const content = doc.querySelector("main, article, .help-content") || doc.body;
      body.innerHTML = content ? content.innerHTML : html;
    } catch (err) {
      body.innerHTML = `<p>Could not load <code>${relativePath}</code> (${err.message}). If opening from <code>file://</code>, serve the <code>docs/</code> folder over HTTP.</p>`;
    }
  }

  function renderHeader(pageKey) {
    if (document.querySelector("header.eai-chrome-header")) return;
    const meta = TITLES[pageKey] || {
      title: "webMethodMan Toolbox",
      subtitle: "Browser-based reference utilities"
    };

    const header = document.createElement("header");
    header.className = "eai-chrome-header";
    header.style.cssText = "background:linear-gradient(135deg,#000042,#0b132b);color:#fff;padding:16px 24px;border-bottom:3px solid #00a8cc;";

    const navHtml = NAV_ITEMS.map((item) => {
      const active = item.key === pageKey ? ' aria-current="page" style="color:#fff;font-weight:700;text-decoration:underline;text-underline-offset:4px;"' : ' style="color:#cbd5e1;text-decoration:none;"';
      const target = item.external ? ' target="_blank" rel="noopener noreferrer"' : "";
      return `<a href="${item.href}"${active}${target}>${item.label}</a>`;
    }).join("");

    header.innerHTML = `
      <div style="max-width:1320px;margin:0 auto;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:flex-end;gap:12px;">
        <div>
          <div style="display:flex;align-items:center;gap:10px;">
            <img src="../shared/EAI-logo-lt-trans.png" alt="Ezell Applied Intelligence" style="height:28px;width:auto;" />
            <h1 style="margin:0;font-size:1.25rem;color:#fff;">${meta.title}</h1>
          </div>
          <p style="margin:4px 0 0;font-size:0.86rem;color:#cbd5e1;">${meta.subtitle}</p>
        </div>
        <nav aria-label="Primary" style="display:flex;flex-wrap:wrap;align-items:center;gap:16px;font-size:0.9rem;">
          ${navHtml}
          <button type="button" data-help-src="./help.html" style="border:1px solid rgba(255,255,255,0.35);background:rgba(255,255,255,0.08);color:#fff;border-radius:6px;padding:4px 10px;font-size:0.82rem;font-weight:600;cursor:pointer;">Help</button>
        </nav>
      </div>
    `;

    document.body.prepend(header);
  }

  document.addEventListener("DOMContentLoaded", () => {
    const pageKey = document.body?.dataset?.page || "";
    renderHeader(pageKey);
    ensureModal();

    document.addEventListener("click", (ev) => {
      const trigger = ev.target.closest("[data-help-src], #openInspectorHelp");
      if (!trigger) return;
      ev.preventDefault();
      openHelpModal(trigger.getAttribute("data-help-src") || "./help.html");
    });
  });

  window.EaiChrome = { openHelpModal };
})();
