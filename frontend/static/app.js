const API = ""; // same origin as FastAPI

const field = (id, label, attrs) =>
  `<label for="${id}">${label}<input id="${id}" name="${id}" ${attrs}></label>`;
const password = (id, label, auto) =>
  field(id, label, `type="password" autocomplete="${auto}" required ${auto === "new-password" ? 'minlength="8"' : ""} maxlength="128"`);

const views = {
  "employer-setup": {
    title: "Set up your company",
    sub: "Use your work email. Its domain becomes your organization’s domain.",
    fields: field("name", "Company name", 'required maxlength="100" autocomplete="organization"')
      + field("registered_email", "Work email", 'type="email" required maxlength="100" autocomplete="email" placeholder="you@company.com"')
      + field("industry", "Industry <small>(optional)</small>", 'maxlength="100"'),
    button: "Set up company",
    links: [["signin", "Sign in instead"]],
    path: "/organization",
    body: d => ({ name: d.name.trim(), registered_email: d.registered_email.trim(), industry: d.industry.trim() || null }),
    done: r => go(r.next || url("set-password"), "Company set up. Check your email for the code.")
  },
  signin: {
    title: "Sign in",
    sub: "Welcome back.",
    fields: field("email", "Email", 'type="email" required autocomplete="username"')
      + password("password", "Password", "current-password"),
    button: "Sign in",
    links: [["first-sign-in", "First time signing in?"], ["employer-setup", "Set up a company"]],
    path: "/auth/account/login",                 // not built on the server yet
    body: d => ({ email: d.email.trim(), password: d.password }),
    done: r => go(r.next || "/", "You’re signed in.")
  },
  "first-sign-in": {
    title: "First time signing in?",
    sub: "Enter your work email to continue. You’ll need the code we emailed you.",
    fields: field("email", "Email", 'type="email" required maxlength="100" autocomplete="username"'),
    button: "Continue",
    links: [["signin", "Back to sign in"]],
    path: "/auth/account/first-sign-in",
    body: d => ({ email: d.email.trim() }),
    done: r => go(r.next || url("set-password"), "Enter the code from your invitation email.")
  },
  "set-password": {
    title: "Set your password",
    sub: "Enter the code from your email. If it has expired, ask your organization admin for a new one.",
    verifyPath: "/auth/account/verify-code",
    fields: field("token", "Code from your email", 'required minlength="43" maxlength="43" spellcheck="false" autocomplete="off"')
      + password("password", "New password", "new-password")
      + password("confirm", "Type it again", "new-password"),
    button: "Check code",
    links: [["signin", "Back to sign in"]],
    path: "/auth/account/set-password",          // not built on the server yet
    body: d => ({ token: d.token.trim(), password: d.password }),
    check: d => d.password !== d.confirm && "The two passwords don’t match.",
    done: r => go(r.next || "/", "Password set. You’re signed in.")
  }
};

// page addresses, matching the backend routes
const PAGES = {
  home: "/",
  signin: "/signin",
  "employer-setup": "/signup",
  "first-sign-in": "/auth/account/first-sign-in/",
  "set-password": "/auth/account/set-password/"
};
const url = name => PAGES[name];
let flash = sessionStorage.getItem("flash") || "";
sessionStorage.removeItem("flash");
const $ = s => document.querySelector(s);

function say(text, ok) {
  const el = $(".msg");
  el.textContent = text;
  el.className = "msg" + (ok ? " ok" : "");
}

function go(name, message) {
  sessionStorage.setItem("flash", message);
  location.href = name;
}

function explain(status, detail) {
  if (status === 405 || (status === 404 && (!detail || detail === "Not Found"))) return "This feature isn’t available on the server yet.";
  if (Array.isArray(detail)) return detail.map(e => `${e.loc.at(-1)}: ${e.msg}`).join(". ");
  return detail || "Something went wrong. Try again.";
}

function renderHome() {
  $("#view").innerHTML = `<h1>Timesheets</h1>
    <p class="sub">Log your week and get it approved by your manager.</p>
    <a class="go" href="${url("signin")}">Sign in</a>
    <a class="alt" href="${url("employer-setup")}">Set up your company</a>
    <p class="msg" role="status"></p>`;
  if (flash) say(flash, true);
  flash = "";
  showSignedIn();
}

async function showSignedIn() {
  try {
    const res = await fetch(API + "/auth/account/me", { credentials: "same-origin" });
    if (!res.ok) return;
    const me = await res.json();
    $("#view").innerHTML = `<h1></h1><p class="sub"></p>
      <button class="go">Sign out</button><p class="msg" role="status"></p>`;
    $("h1").textContent = `Hello, ${me.name || me.email}`;
    $(".sub").textContent = `${me.email} (${me.role})`;
    $(".go").onclick = async () => {
      try {
        const out = await fetch(API + "/auth/account/logout", { method: "POST", credentials: "same-origin" });
        if (out.ok) location.reload();
        else say("Couldn’t sign you out. Try again.");
      } catch {
        say("Can’t reach the server. Check that it’s running.");
      }
    };
  } catch {}
}

function render() {
  const route = document.body.dataset.page;
  const v = views[route];
  if (!v) return renderHome();
  const hasPassword = v.fields.includes('type="password"');

  $("#view").innerHTML = `<h1>${v.title}</h1><p class="sub">${v.sub}</p>
    <form novalidate>${v.fields}
      ${hasPassword ? '<button type="button" class="show" aria-pressed="false">Show password</button>' : ""}
      <button class="go">${v.button}</button>
      <p class="msg" role="status"></p>
    </form>
    <nav><a href="/">Home</a>${v.links.map(([h, t]) => `<a href="${url(h)}">${t}</a>`).join("")}</nav>`;

  if (flash) say(flash, true);
  flash = "";

  const form = $("form"), token = $("#token"), count = $("#count");
  const update = () => { if (count) count.textContent = `${token.value.trim().length} of 43`; };
  if (token) {
    token.value = new URLSearchParams(location.search).get("token") || "";
    token.addEventListener("input", () => { token.value = token.value.trim(); update(); });
    token.addEventListener("paste", e => {
      e.preventDefault();
      token.value = e.clipboardData.getData("text").trim();
      update();
    });
    update();
  }

  const show = $(".show");
  if (show) show.onclick = () => {
    const on = show.getAttribute("aria-pressed") !== "true";
    show.setAttribute("aria-pressed", on);
    show.textContent = on ? "Hide password" : "Show password";
    form.querySelectorAll("#password,#confirm").forEach(i => i.type = on ? "text" : "password");
  };

  // Set password has two stages: the password fields appear only after the server accepts the code
  let verified = false;
  const setStage = ok => {
    verified = ok;
    form.querySelectorAll("#password,#confirm").forEach(i => {
      i.disabled = !ok;
      i.labels[0].hidden = !ok;
      if (!ok) i.value = "";
    });
    show.hidden = !ok;
    form.querySelector(".go").textContent = ok ? "Set password" : v.button;
  };
  if (v.verifyPath) {
    setStage(false);
    let checked = "";
    token.addEventListener("input", () => { if (verified && token.value !== checked) setStage(false); });
    token.addEventListener("paste", () => { if (verified) setStage(false); });
    form.addEventListener("verified", () => { checked = token.value; setStage(true); $("#password").focus(); });
  }

  form.onsubmit = async e => {
    e.preventDefault();
    const bad = form.querySelector("input:invalid");
    if (bad) {
      bad.focus();
      const name = bad.labels[0].firstChild.textContent.trim();
      return say(`${name}: ${bad.validationMessage}`);
    }
    const data = Object.fromEntries(new FormData(form));
    const checking = v.verifyPath && !verified;
    const problem = !checking && v.check && v.check(data);
    if (problem) return say(problem);

    const button = form.querySelector(".go");
    button.disabled = true;
    say("Working…", true);
    try {
      const res = await fetch(API + (checking ? v.verifyPath : v.path), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(checking ? { token: data.token.trim() } : v.body(data))
      });
      const json = await res.json().catch(() => ({}));
      if (!form.isConnected) return;
      if (res.ok && checking) {
        // ignore the answer if the code was edited while we were waiting
        if (token.value !== data.token) return say("");
        form.dispatchEvent(new Event("verified"));
        say("Code accepted. Choose a password of at least 8 characters.", true);
      } else if (res.ok) v.done(json);
      else {
        if (v.verifyPath && res.status === 400) setStage(false);
        say(explain(res.status, json.detail));
      }
    } catch {
      say("Can’t reach the server. Check that it’s running.");
    } finally {
      button.disabled = false;
    }
  };
}

render();
