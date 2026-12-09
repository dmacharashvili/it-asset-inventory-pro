// Login / register page logic.
import { api, auth } from "./api.js";
import { $, toast } from "./ui.js";
import { LANGS, applyStatic, otherLang, setLang, t, tr } from "./i18n.js";

if (auth.token) location.href = "app.html";

applyStatic();
$("#langBtn").textContent = `🌐 ${LANGS[otherLang()]}`;
$("#langBtn").onclick = () => setLang(otherLang());

const loginForm = $("#loginForm");
const registerForm = $("#registerForm");
const err = $("#loginError");

// Message from a previous session (timeout, sign-out)
const msg = sessionStorage.getItem("login_message");
if (msg) { err.textContent = tr(msg); sessionStorage.removeItem("login_message"); }

// Hide "Register" when self-registration is off; show the password policy
api("/auth/settings").then(s => {
  if (!s.allow_self_register) $("#showRegister").parentElement.classList.add("hidden");
  const hint = $("#pwPolicy"); if (hint) hint.textContent = tr(s.password_policy);
}).catch(() => {});

$(".pw-toggle").onclick = () => {
  const i = loginForm.password;
  i.type = i.type === "password" ? "text" : "password";
};
$("#showRegister").onclick = e => { e.preventDefault(); loginForm.classList.add("hidden"); registerForm.classList.remove("hidden"); };
$("#showLogin").onclick = e => { e.preventDefault(); registerForm.classList.add("hidden"); loginForm.classList.remove("hidden"); };

loginForm.onsubmit = async e => {
  e.preventDefault();
  err.textContent = "";
  const btn = loginForm.querySelector("button[type=submit]");
  btn.disabled = true; btn.textContent = t("Signing in…");
  try {
    const data = await api("/auth/login", { method: "POST", form: { username: loginForm.email.value, password: loginForm.password.value } });
    auth.save(data);
    location.href = "app.html";
  } catch (ex) {
    err.textContent = tr(ex.message);
  } finally { btn.disabled = false; btn.textContent = t("Sign in"); }
};

registerForm.onsubmit = async e => {
  e.preventDefault();
  try {
    await api("/auth/register", { method: "POST", body: Object.fromEntries(new FormData(registerForm)) });
    toast("Account created — please sign in");
    loginForm.email.value = registerForm.email.value;
    $("#showLogin").click();
  } catch (ex) { toast(tr(ex.message), "error"); }
};
