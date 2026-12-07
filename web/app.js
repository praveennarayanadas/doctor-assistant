const state = {
  token: sessionStorage.getItem("token") || "",
  name: sessionStorage.getItem("name") || "",
  conversationId: null,
};

const loginView = document.querySelector("#login-view");
const appView = document.querySelector("#app-view");
const transcript = document.querySelector("#transcript");

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function renderMarkdown(value) {
  let html = escapeHtml(value);
  html = html.replace(/```([\s\S]*?)```/g, "<pre><code>$1</code></pre>");
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(
    /\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
    '<a href="$2" rel="noreferrer">$1</a>',
  );
  return html.replace(/\n/g, "<br />");
}

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers });
  const payload = await response.json().catch(() => ({}));
  if (response.status === 401) {
    signOut();
    throw new Error(payload.error?.message || "Sign in again");
  }
  if (!response.ok) {
    throw new Error(payload.error?.message || "Request failed");
  }
  return payload.data;
}

function showApp() {
  loginView.classList.add("hidden");
  appView.classList.remove("hidden");
  document.querySelector("#patient-name").textContent = state.name || "Patient";
}

function signOut() {
  stopVoice();
  state.token = "";
  state.name = "";
  state.conversationId = null;
  sessionStorage.clear();
  appView.classList.add("hidden");
  loginView.classList.remove("hidden");
}

function scrollDown() {
  transcript.scrollTop = transcript.scrollHeight;
}

function addMessage(role, content, extras = {}) {
  const item = document.createElement("article");
  item.className = `bubble ${role}`;
  if (role === "assistant") {
    item.innerHTML = renderMarkdown(content || "");
    if (extras.transaction) {
      const note = document.createElement("p");
      note.className = "transaction";
      note.textContent = `${extras.transaction.reference} is ${extras.transaction.status}.`;
      item.append(note);
    }
    if (extras.cards?.length) item.append(renderCards(extras.cards));
  } else {
    item.textContent = content;
  }
  transcript.append(item);
  scrollDown();
}

function renderCards(cards) {
  const wrap = document.createElement("div");
  wrap.className = "cards";
  for (const card of cards) {
    const node = document.createElement("article");
    node.className = "card";
    if (card.type === "doctor") {
      node.innerHTML = `<h3>${escapeHtml(card.display_name)}</h3><p>${escapeHtml(card.specialty)}</p>`;
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = "See times";
      button.addEventListener("click", () => {
        const start = new Date();
        const end = new Date(start.getTime() + 7 * 24 * 60 * 60 * 1000);
        sendMessage(
          `Check availability for doctor ${card.doctor_id} (${card.display_name}) from ${start.toISOString()} to ${end.toISOString()}.`,
        );
      });
      node.append(button);
    } else if (card.type === "slot") {
      const when = new Date(card.start_at).toLocaleString();
      node.innerHTML = `<h3>${escapeHtml(card.doctor_name || "Doctor")}</h3><p>${escapeHtml(when)}</p><p>${escapeHtml(card.mode || "")}</p>`;
      node.append(confirmButton("Confirm this time", card.confirmed_action));
    } else if (card.type === "preview") {
      node.innerHTML = `<h3>Please confirm</h3><p>${escapeHtml(JSON.stringify(card.preview))}</p>`;
      node.append(confirmButton("Confirm", card.confirmed_action));
    } else if (card.type === "specialty") {
      node.innerHTML = `<h3>${escapeHtml(card.specialty || "Urgent")}</h3><p>${escapeHtml(card.disclaimer || card.message || "")}</p>`;
    }
    wrap.append(node);
  }
  return wrap;
}

function confirmButton(label, action) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.addEventListener("click", () => {
    sendMessage("I confirm this action.", action);
  });
  return button;
}

async function loadConversations() {
  const data = await api("/api/v1/conversations");
  const list = document.querySelector("#conversation-list");
  list.innerHTML = "";
  for (const conversation of data.conversations) {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = new Date(conversation.updated_at || conversation.created_at).toLocaleString();
    if (conversation.conversation_id === state.conversationId) button.setAttribute("aria-current", "true");
    button.addEventListener("click", () => openConversation(conversation.conversation_id));
    item.append(button);
    list.append(item);
  }
}

async function loadAppointments() {
  const data = await api("/api/v1/patients/me/appointments");
  const list = document.querySelector("#appointment-list");
  list.innerHTML = "";
  for (const appointment of data.appointments) {
    const item = document.createElement("li");
    item.className = "appointment";
    const when = appointment.start_at ? new Date(appointment.start_at).toLocaleString() : "Time on the slot";
    item.innerHTML = `<strong>${escapeHtml(appointment.reference)}</strong><p>${escapeHtml(appointment.status)} · ${escapeHtml(when)}</p>`;
    if (appointment.status === "confirmed") {
      item.append(
        confirmButton("Cancel", {
          tool: "cancel_appointment",
          arguments: { appointment_id: appointment.appointment_id, confirmation: true },
        }),
      );
    }
    list.append(item);
  }
}

async function openConversation(conversationId) {
  state.conversationId = conversationId;
  transcript.innerHTML = "";
  const data = await api(`/api/v1/conversations/${conversationId}/messages`);
  for (const message of data.messages) {
    if (message.role === "tool") continue;
    addMessage(message.role, message.content);
  }
  await loadConversations();
}

async function sendMessage(content, confirmedAction) {
  const pending = document.createElement("article");
  pending.className = "bubble typing";
  pending.textContent = "Checking the clinic records…";
  addMessage("user", content);
  transcript.append(pending);
  scrollDown();
  const body = { content };
  if (state.conversationId) body.conversation_id = state.conversationId;
  if (confirmedAction) body.confirmed_action = confirmedAction;
  try {
    const data = await api("/api/v1/chat", {
      method: "POST",
      body: JSON.stringify(body),
      headers: confirmedAction ? { "Idempotency-Key": crypto.randomUUID() } : {},
    });
    pending.remove();
    state.conversationId = data.conversation_id;
    addMessage("assistant", data.reply, data);
    await loadConversations();
    await loadAppointments();
  } catch (error) {
    pending.remove();
    addMessage("assistant", error.message);
  }
}

document.querySelector("#login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const error = document.querySelector("#login-error");
  error.textContent = "";
  try {
    const data = await api("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({
        email: document.querySelector("#email").value,
        password: document.querySelector("#password").value,
      }),
    });
    state.token = data.access_token;
    state.name = data.full_name;
    sessionStorage.setItem("token", state.token);
    sessionStorage.setItem("name", state.name);
    showApp();
    await loadConversations();
    await loadAppointments();
  } catch (err) {
    error.textContent = err.message;
  }
});

const messageField = document.querySelector("#message");
const voiceButton = document.querySelector("#voice-input");
const voiceStatus = document.querySelector("#voice-status");
const SpeechRecognitionApi = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let listening = false;
let textBeforeSpeech = "";

function setListening(active) {
  listening = active;
  voiceButton.classList.toggle("listening", active);
  voiceButton.setAttribute("aria-pressed", String(active));
  voiceButton.textContent = active ? "Stop" : "Speak";
  voiceButton.setAttribute("aria-label", active ? "Stop voice input" : "Start voice input");
  if (active) voiceStatus.textContent = "Listening… speak, then press Stop.";
}

function stopVoice() {
  if (!recognition || !listening) return;
  listening = false;
  recognition.stop();
  setListening(false);
}

if (!SpeechRecognitionApi) {
  voiceButton.disabled = true;
  voiceStatus.textContent = "Voice input is available in Chrome or Edge.";
} else {
  recognition = new SpeechRecognitionApi();
  recognition.lang = navigator.language || "en-IN";
  recognition.continuous = true;
  recognition.interimResults = true;

  recognition.onresult = (event) => {
    let finalText = "";
    let interimText = "";
    for (const result of event.results) {
      const spoken = result[0]?.transcript || "";
      if (result.isFinal) finalText += spoken;
      else interimText += spoken;
    }
    const spoken = `${finalText} ${interimText}`.replace(/\s+/g, " ").trim();
    messageField.value = [textBeforeSpeech, spoken].filter(Boolean).join(" ");
  };

  recognition.onerror = (event) => {
    if (event.error === "not-allowed") {
      voiceStatus.textContent = "Allow the microphone to use voice input.";
    } else if (event.error !== "aborted" && event.error !== "no-speech") {
      voiceStatus.textContent = "Voice input stopped. You can type instead.";
    }
    listening = false;
    setListening(false);
  };

  recognition.onend = () => {
    if (!listening) {
      if (!voiceStatus.textContent.startsWith("Allow")) voiceStatus.textContent = "";
      return;
    }
    try {
      recognition.start();
    } catch {
      setListening(false);
    }
  };

  voiceButton.addEventListener("click", () => {
    if (listening) {
      stopVoice();
      messageField.focus();
      return;
    }
    textBeforeSpeech = messageField.value.trim();
    setListening(true);
    try {
      recognition.start();
    } catch {
      setListening(false);
      voiceStatus.textContent = "Voice input could not start. Try again.";
    }
  });
}

document.querySelector("#composer").addEventListener("submit", async (event) => {
  event.preventDefault();
  stopVoice();
  const content = messageField.value.trim();
  if (!content) return;
  messageField.value = "";
  textBeforeSpeech = "";
  await sendMessage(content);
});

async function browseSpecialty(specialty) {
  addMessage("user", `Show open ${specialty} times.`);
  const pending = document.createElement("article");
  pending.className = "bubble typing";
  pending.textContent = "Checking the clinic records…";
  transcript.append(pending);
  scrollDown();
  try {
    const doctors = await api(`/api/v1/doctors?specialty=${encodeURIComponent(specialty)}`);
    const start = new Date();
    const end = new Date(start.getTime() + 7 * 24 * 60 * 60 * 1000);
    const cards = [];
    for (const doctor of doctors.doctors) {
      const slots = await api(
        `/api/v1/doctors/${doctor.doctor_id}/slots?date_from=${encodeURIComponent(start.toISOString())}&date_to=${encodeURIComponent(end.toISOString())}`,
      );
      for (const slot of slots.slots.slice(0, 3)) {
        cards.push({
          type: "slot",
          doctor_name: doctor.display_name,
          ...slot,
          confirmed_action: {
            tool: "book_appointment",
            arguments: {
              doctor_id: doctor.doctor_id,
              slot_id: slot.slot_id,
              confirmation: true,
            },
          },
        });
      }
    }
    pending.remove();
    addMessage(
      "assistant",
      cards.length
        ? "These times are open. Confirm one to book it."
        : "No open times in the next week.",
      { cards },
    );
  } catch (error) {
    pending.remove();
    addMessage("assistant", error.message);
  }
}

for (const button of document.querySelectorAll("[data-specialty]")) {
  button.addEventListener("click", () => browseSpecialty(button.dataset.specialty));
}

document.querySelector("#new-chat").addEventListener("click", async () => {
  const data = await api("/api/v1/conversations", { method: "POST" });
  transcript.innerHTML = "";
  state.conversationId = data.conversation_id;
  await loadConversations();
});

document.querySelector("#sign-out").addEventListener("click", signOut);

if (state.token) {
  showApp();
  loadConversations().catch(signOut);
  loadAppointments().catch(() => {});
}
