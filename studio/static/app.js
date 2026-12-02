const state = { form: null, options: null, youtube: null, step: 0 };

const $ = (id) => document.getElementById(id);

const LEVELS = [
  { id: "A1", title: "Just starting", text: "First words and short phrases." },
  { id: "A2", title: "Getting comfortable", text: "Simple talk about daily life." },
  { id: "B1", title: "Can hold a conversation", text: "Longer sentences and small stories." },
  { id: "B2", title: "More fluent", text: "Clearer explanations and detail." },
];
const MODES = [
  { id: "dialogue", title: "A conversation", text: "Two people talk in a real situation." },
  { id: "words", title: "Useful words", text: "A small set of words and how to use them." },
  { id: "compare", title: "Side by side", text: "Two words or two forms, so the difference is clear." },
  { id: "mistakes", title: "A common mistake", text: "Show the error, then the right way to say it." },
  { id: "quiz", title: "A quiz", text: "Questions that check the lesson." },
  { id: "conjugation", title: "Verb forms", text: "One verb through I, you, we, and they." },
  { id: "past", title: "Talking about the past", text: "Today's sentence next to the past." },
  { id: "lives", title: "One word, different lives", text: "The same word used by different people." },
];
const QUIZZES = [
  { id: "vocabulary", title: "Word meanings", text: "Match a word with what it means." },
  { id: "completion", title: "Finish the sentence", text: "The student fills the missing word." },
  { id: "natural", title: "Say it naturally", text: "The wording a real person would use." },
  { id: "grammar", title: "Grammar", text: "The rule behind the sentence." },
  { id: "situation", title: "A real situation", text: "What would you say here?" },
  { id: "listening", title: "Listening", text: "Hear it, then answer." },
];
const COMPARES = [
  { id: "situation", title: "Two words", text: "Like ti amo and ti voglio bene." },
  { id: "pp", title: "Past and present", text: "The same idea, now and before." },
  { id: "pf", title: "Now and later", text: "From the present into the future." },
];
const FORMATS = [
  { id: "short", title: "Phone video", text: "Tall video, one lesson, good for Shorts." },
  { id: "video", title: "Normal YouTube video", text: "Wide video. It can include more than one part." },
];
const VOICES = [
  { id: "female", title: "A woman's voice", text: "The teacher sounds like a woman." },
  { id: "male", title: "A man's voice", text: "The teacher sounds like a man." },
];
const STYLES = [
  { id: "whiteboard", title: "Whiteboard", text: "Clean board, easy to read." },
  { id: "comic", title: "Comic", text: "Drawn like a comic page." },
  { id: "2d_cartoon", title: "Cartoon", text: "Flat, colorful characters." },
  { id: "3d", title: "3D", text: "Rounder, more solid pictures." },
  { id: "cinematic", title: "Like a film", text: "A more movie-like scene." },
];
const PRIVACY = [
  { id: "private", title: "Only me", text: "The video stays on your account." },
  { id: "unlisted", title: "Anyone with the link", text: "It is not listed on your channel." },
  { id: "public", title: "Everyone", text: "It goes on your channel for anyone to find." },
];
const QUIZ_STYLES = [
  { id: "", label: "Mix both card types" },
  { id: "word_meaning", label: "Word on the front, meaning on the back" },
  { id: "meaning_in_context", label: "Meaning inside a sentence" },
];
const SHOWS = [
  { id: "bella ciao", label: "Bella Ciao" },
  { id: "animix italia", label: "Animix Italia" },
  { id: "amore studio", label: "Amore Studio" },
];
const WRITERS = [
  { id: "auto", label: "Let the bot decide" },
  { id: "llm", label: "Write it fresh online" },
  { id: "offline", label: "Use only the saved lessons" },
];
const STOPS = [
  { id: "conversation", label: "Stop after the script" },
  { id: "storyboard", label: "Stop after the plan" },
  { id: "frames", label: "Stop after the pictures" },
  { id: "voice", label: "Stop after the voice" },
  { id: "video", label: "Make the full video" },
  { id: "metadata", label: "Make the video and the YouTube title" },
  { id: "prompt", label: "Only prepare the instructions" },
];

async function api(path, payload) {
  const response = await fetch(path, {
    method: payload ? "POST" : "GET",
    headers: payload ? { "Content-Type": "application/json" } : {},
    body: payload ? JSON.stringify(payload) : undefined,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || "That did not work. Please try again.");
  return data;
}

function fillSelect(id, items, selected) {
  const node = $(id);
  node.innerHTML = "";
  items.forEach((item) => {
    const option = document.createElement("option");
    option.value = item.id;
    option.textContent = item.label;
    node.appendChild(option);
  });
  node.value = selected ?? "";
}

function picks(container, items, selected, multiple) {
  const chosen = new Set(Array.isArray(selected) ? selected : [selected].filter((item) => item !== undefined && item !== null));
  container.innerHTML = "";
  items.forEach((item) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "pick";
    button.dataset.id = item.id;
    button.innerHTML = `<strong>${item.title}</strong><span>${item.text}</span>`;
    button.setAttribute("aria-pressed", chosen.has(item.id) ? "true" : "false");
    button.addEventListener("click", () => {
      if (multiple) {
        const on = button.getAttribute("aria-pressed") === "true";
        button.setAttribute("aria-pressed", on ? "false" : "true");
      } else {
        [...container.children].forEach((child) => child.setAttribute("aria-pressed", "false"));
        button.setAttribute("aria-pressed", "true");
      }
      const selectId = container.dataset.select;
      if (selectId && !multiple) $(selectId).value = item.id;
      showConditional();
      paintSummary();
    });
    container.appendChild(button);
  });
}

function pressed(container) {
  return [...container.querySelectorAll('[aria-pressed="true"]')].map((node) => node.dataset.id);
}

function renderTopics(topics) {
  const box = $("topics");
  box.innerHTML = "";
  (topics.length ? topics : [""]).forEach((topic, index) => {
    const row = document.createElement("div");
    row.className = "topic-row";
    const input = document.createElement("input");
    input.type = "text";
    input.value = topic;
    input.placeholder = index === 0 ? "For example: ordering a coffee" : "Another topic in the same video";
    input.dataset.topic = "1";
    input.addEventListener("input", paintSummary);
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "ghost";
    remove.textContent = "Remove";
    remove.addEventListener("click", () => {
      const current = [...box.querySelectorAll("[data-topic]")].map((node) => node.value);
      current.splice(index, 1);
      renderTopics(current.length ? current : [""]);
    });
    row.append(input, remove);
    box.appendChild(row);
  });
}

function showConditional() {
  const modes = pressed($("modes"));
  $("quiz-box").classList.toggle("hidden", !modes.includes("quiz"));
  $("compare-box").classList.toggle("hidden", !modes.includes("compare"));
}

function lengthLabel(count) {
  const n = Number(count) || 6;
  if (n <= 6) return `Short. About ${n} spoken lines.`;
  if (n <= 12) return `Medium. About ${n} spoken lines.`;
  return `Long. About ${n} spoken lines.`;
}

function applyForm(form) {
  state.form = form;
  renderTopics(form.topics || [""]);
  const languages = (state.options.languages || []).map((item) => ({ id: item.id, label: item.label }));
  fillSelect("learner_language", languages, form.learner_language);
  fillSelect("target_language", languages, form.target_language);
  fillSelect("level", LEVELS.map((item) => ({ id: item.id, label: item.title })), form.level);
  fillSelect("format", FORMATS.map((item) => ({ id: item.id, label: item.title })), form.format);
  fillSelect("voice", VOICES.map((item) => ({ id: item.id, label: item.title })), form.voice);
  fillSelect("style", STYLES.map((item) => ({ id: item.id, label: item.title })), form.style || "whiteboard");
  fillSelect("channel", SHOWS, form.channel);
  fillSelect("provider", WRITERS, form.provider);
  fillSelect("stop_after", STOPS, form.stop_after);
  fillSelect("quiz_style", QUIZ_STYLES, form.quiz_style || "");
  picks($("level-picks"), LEVELS, form.level, false);
  $("level-picks").dataset.select = "level";
  picks($("modes"), MODES, form.modes, true);
  picks($("quizzes"), QUIZZES, form.quizzes && form.quizzes.length ? form.quizzes : [form.quiz || "situation"], true);
  picks($("compare"), COMPARES, form.compare || "situation", false);
  picks($("format-picks"), FORMATS, form.format, false);
  $("format-picks").dataset.select = "format";
  picks($("voice-picks"), VOICES, form.voice, false);
  $("voice-picks").dataset.select = "voice";
  picks($("style-picks"), STYLES, form.style || "whiteboard", false);
  $("style-picks").dataset.select = "style";
  $("line_count").value = form.line_count || 6;
  $("length-label").textContent = lengthLabel(form.line_count);
  ["header", "headline", "learner_name", "local_name", "source_text", "extra_instructions"].forEach((id) => {
    $(id).value = form[id] || "";
  });
  ["include_examples", "include_quiz", "include_labels", "show_hand", "show_stick", "reset", "outside_source"].forEach((id) => {
    $(id).checked = Boolean(form[id]);
  });
  showConditional();
  paintSummary();
}

function collect() {
  const topics = [...document.querySelectorAll("[data-topic]")].map((node) => node.value.trim()).filter(Boolean);
  const modes = pressed($("modes"));
  const quizzes = pressed($("quizzes"));
  const compare = pressed($("compare"))[0] || "";
  return {
    topics,
    format: $("format").value,
    modes,
    quizzes,
    quiz: quizzes[0] || "situation",
    compare: modes.includes("compare") ? compare : "",
    line_count: Number($("line_count").value),
    level: $("level").value,
    learner_language: $("learner_language").value,
    target_language: $("target_language").value,
    style: $("style").value,
    voice: $("voice").value,
    header: $("header").value,
    headline: $("headline").value,
    channel: $("channel").value,
    include_quiz: $("include_quiz").checked,
    include_examples: $("include_examples").checked,
    include_labels: $("include_labels").checked,
    show_hand: $("show_hand").checked,
    show_stick: $("show_stick").checked,
    stop_after: $("stop_after").value,
    reset: $("reset").checked,
    source_text: $("source_text").value,
    outside_source: $("outside_source").checked,
    quiz_style: $("quiz_style").value,
    learner_name: $("learner_name").value,
    local_name: $("local_name").value,
    extra_instructions: $("extra_instructions").value,
    provider: $("provider").value,
    upload_after: $("upload_after").checked,
    privacy: $("privacy").value || "unlisted",
  };
}

function labelOf(list, id) {
  return (list.find((item) => item.id === id) || {}).title || (list.find((item) => item.id === id) || {}).label || id;
}

function paintSummary() {
  const data = collect();
  const learning = labelOf(state.options?.languages || [], data.target_language);
  const known = labelOf(state.options?.languages || [], data.learner_language);
  const topics = data.topics.length ? data.topics.join(", ") : "No topic yet";
  const kinds = data.modes.map((id) => labelOf(MODES, id)).join(", ") || "No lesson type yet";
  $("summary").innerHTML = [
    `The student speaks ${known || "their language"} and is learning ${learning || "a new language"} at “${labelOf(LEVELS, data.level)}”.`,
    `The video teaches: ${topics}.`,
    `It is ${kinds}, shown as a ${labelOf(FORMATS, data.format) || "video"}.`,
    `${lengthLabel(data.line_count)} The voice is ${labelOf(VOICES, data.voice).toLowerCase()}, and the pictures are ${labelOf(STYLES, data.style).toLowerCase()}.`,
  ].map((line) => `<p>${line}</p>`).join("");
}

function paintJob(job) {
  const pill = $("job-pill");
  const labels = { idle: "Waiting", running: "Working", done: "Ready", error: "Needs a look" };
  pill.textContent = labels[job.status] || "Waiting";
  pill.className = "status-pill" + (job.status === "error" ? " error" : job.status === "running" ? " run" : "");
  $("log").textContent = job.logs.length ? job.logs.join("\n") : "Nothing is running. When you make a lesson, each step shows up here.";
  $("log").scrollTop = $("log").scrollHeight;
  $("job-error").classList.toggle("hidden", !job.error);
  $("job-error").textContent = job.error || "";
  const link = $("upload-link");
  if (job.upload && job.upload.url) {
    link.classList.remove("hidden");
    const who = { public: "everyone", unlisted: "anyone with the link", private: "only you" }[job.upload.privacy] || job.upload.privacy;
    link.innerHTML = `The video is on YouTube for ${who}: <a href="${job.upload.url}" target="_blank" rel="noreferrer">${job.upload.title}</a>`;
  }
  $("generate").disabled = job.status === "running";
  $("upload").disabled = job.status === "running";
  const text = job.logs.join(" ").toLowerCase();
  const marks = [
    /writing|prompt|topic|script|conversation/.test(text),
    /picture|frame|storyboard/.test(text),
    /voice|clip/.test(text),
    /video ready|uploaded|stopped after video|stopped after metadata/.test(text) || job.status === "done",
  ];
  [...$("rail").children].forEach((node, index) => node.classList.toggle("on", Boolean(marks[index])));
}

function paintPreview(preview) {
  const video = preview.video || {};
  const bits = [];
  if (video.topic) bits.push(video.topic);
  if (video.seconds) bits.push(`${video.seconds} seconds`);
  if (preview.metadata && preview.metadata.title) bits.push(preview.metadata.title);
  $("preview-meta").textContent = bits.join(" · ") || "Pictures and the video show up here after you make a lesson.";
  $("script").textContent = preview.conversation || "No script yet.";
  const frames = $("frames");
  frames.innerHTML = "";
  (preview.frames || []).forEach((name) => {
    const image = document.createElement("img");
    image.src = `/media/frames/${encodeURIComponent(name)}`;
    image.alt = "A picture from the lesson";
    frames.appendChild(image);
  });
  frames.classList.toggle("hidden", !(preview.frames || []).length);
  const player = $("player");
  const empty = $("video-empty");
  if (video.ready) {
    if (!player.src.includes("/media/video")) player.src = `/media/video?t=${Date.now()}`;
    player.classList.remove("hidden");
    empty.classList.add("hidden");
  } else {
    player.classList.add("hidden");
    player.removeAttribute("src");
    empty.classList.remove("hidden");
  }
  const box = $("home-status");
  if (video.ready) {
    box.innerHTML = `<h2>Your latest lesson is ready</h2><p>${bits.join(" · ") || "A video is waiting."}</p><button class="primary" type="button" id="home-watch">Watch it</button>`;
    $("home-watch").addEventListener("click", () => showView("video"));
  } else {
    box.innerHTML = `<h2>No video yet</h2><p>Start with a language and a topic. The first lesson usually takes a few minutes.</p>`;
  }
}

function paintYouTube(youtube) {
  state.youtube = youtube;
  const box = $("channel-card");
  const channel = youtube.channel || {};
  if (youtube.connected) {
    box.className = "card";
    box.innerHTML = `<div class="channel">${channel.thumbnail ? `<img src="${channel.thumbnail}" alt="">` : ""}<div><strong>${channel.title || "Channel connected"}</strong><div class="hint">${channel.url || "Signed in and ready to upload."}</div></div></div>`;
    if (youtube.wanted_url && !youtube.matches) {
      box.insertAdjacentHTML("beforeend", `<p class="banner">The account you signed into does not match ${youtube.wanted_url}. You can use this channel anyway, or sign in with the account that owns the link.</p>`);
    }
  } else {
    box.className = "card";
    box.innerHTML = `<strong>No channel connected yet.</strong><p class="hint">You only need to do this once on this computer.</p>`;
  }
  $("accept").classList.toggle("hidden", !(youtube.connected && !youtube.accepted));
  if (youtube.wanted_url) $("channel_url").value = youtube.wanted_url;
}

function showView(name) {
  document.querySelectorAll("[data-view]").forEach((node) => node.classList.toggle("hidden", node.dataset.view !== name));
  document.querySelectorAll("[data-go]").forEach((node) => {
    if (node.classList.contains("brand") || node.classList.contains("door")) return;
    if (node.dataset.go === name) node.setAttribute("aria-current", "page");
    else node.removeAttribute("aria-current");
  });
  if (location.hash !== `#${name}`) history.replaceState(null, "", `#${name}`);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function showStep(index) {
  state.step = Math.max(0, Math.min(4, index));
  document.querySelectorAll("[data-step]").forEach((node) => node.classList.toggle("hidden", Number(node.dataset.step) !== state.step));
  document.querySelectorAll("[data-step-jump]").forEach((node) => {
    node.setAttribute("aria-current", Number(node.dataset.stepJump) === state.step ? "step" : "false");
  });
  $("back").classList.toggle("hidden", state.step === 0);
  $("next").classList.toggle("hidden", state.step === 4);
  $("next").textContent = state.step === 3 ? "Review the lesson" : "Continue";
  if (state.step === 4) paintSummary();
}

function checkStep() {
  const data = collect();
  if (state.step === 1 && !data.topics.length && !data.source_text.trim()) {
    return "Add a topic, or paste the words you want taught.";
  }
  if (state.step === 2 && !data.modes.length) return "Choose at least one kind of lesson.";
  if (state.step === 2 && data.modes.includes("quiz") && !data.quizzes.length) return "Choose what kind of quiz you want.";
  if (state.step === 2 && data.modes.includes("compare") && !data.compare) return "Choose what the lesson should compare.";
  return "";
}

function lessonProblems() {
  const data = collect();
  if (!data.topics.length && !data.source_text.trim()) return "Add a topic, or paste the words you want taught.";
  if (!data.modes.length) return "Choose at least one kind of lesson.";
  if (data.modes.includes("quiz") && !data.quizzes.length) return "Choose what kind of quiz you want.";
  if (data.modes.includes("compare") && !data.compare) return "Choose what the lesson should compare.";
  return "";
}

async function refreshPreview() {
  const data = await api("/api/state");
  paintPreview(data.preview);
  paintYouTube(data.youtube);
  paintJob(data.job);
}

function note(message, bad = false) {
  const node = $("form-note");
  node.textContent = message;
  node.style.color = bad ? "#8d311d" : "#2f5d45";
}

function youtubeNote(message) {
  const node = $("youtube-error");
  node.textContent = message || "";
  node.classList.toggle("hidden", !message);
}

function poll() {
  const timer = setInterval(async () => {
    try {
      const job = await api("/api/job");
      paintJob(job);
      if (job.status !== "running") {
        clearInterval(timer);
        await refreshPreview();
        if (job.status === "done") $("player").src = `/media/video?t=${Date.now()}`;
      }
    } catch (error) {
      clearInterval(timer);
      note(error.message, true);
    }
  }, 1500);
}

document.querySelectorAll("[data-go]").forEach((node) => {
  node.addEventListener("click", () => showView(node.dataset.go));
});
document.querySelectorAll("[data-step-jump]").forEach((node) => {
  node.addEventListener("click", () => {
    const target = Number(node.dataset.stepJump);
    if (target > state.step) {
      const problem = checkStep();
      if (problem) {
        note(problem, true);
        return;
      }
    }
    note("");
    showStep(target);
  });
});
$("back").addEventListener("click", () => showStep(state.step - 1));
$("next").addEventListener("click", () => {
  const problem = checkStep();
  if (problem) {
    note(problem, true);
    return;
  }
  note("");
  showStep(state.step + 1);
});
$("add-topic").addEventListener("click", () => {
  const current = [...document.querySelectorAll("[data-topic]")].map((node) => node.value);
  current.push("");
  renderTopics(current);
});
$("line_count").addEventListener("input", () => {
  $("length-label").textContent = lengthLabel($("line_count").value);
  paintSummary();
});
["learner_language", "target_language", "header"].forEach((id) => {
  $(id).addEventListener("input", paintSummary);
  $(id).addEventListener("change", paintSummary);
});

$("save").addEventListener("click", async () => {
  note("");
  try {
    const saved = await api("/api/form", collect());
    applyForm(saved.form);
    note("Saved. You can come back to this lesson later.");
  } catch (error) {
    note(error.message, true);
  }
});

$("lesson").addEventListener("submit", async (event) => {
  event.preventDefault();
  note("");
  youtubeNote("");
  const problem = lessonProblems();
  if (problem) {
    note(problem, true);
    if (!collect().topics.length && !collect().source_text.trim()) showStep(1);
    else showStep(2);
    return;
  }
  try {
    const job = await api("/api/generate", collect());
    paintJob(job);
    showView("video");
    poll();
  } catch (error) {
    note(error.message, true);
  }
});

$("connect").addEventListener("click", async () => {
  youtubeNote("");
  try {
    const data = await api("/api/youtube/connect", { channel_url: $("channel_url").value });
    const popup = window.open(data.auth_url, "youtube-connect", "width=520,height=720");
    if (!popup) window.location.href = data.auth_url;
    const timer = setInterval(async () => {
      try {
        const next = await api("/api/state");
        if (next.youtube.connected) {
          clearInterval(timer);
          paintYouTube(next.youtube);
        }
      } catch {
        clearInterval(timer);
      }
    }, 2000);
    setTimeout(() => clearInterval(timer), 180000);
  } catch (error) {
    youtubeNote(error.message);
  }
});

$("accept").addEventListener("click", async () => {
  youtubeNote("");
  try { paintYouTube(await api("/api/youtube/accept", {})); }
  catch (error) { youtubeNote(error.message); }
});

$("disconnect").addEventListener("click", async () => {
  youtubeNote("");
  try { paintYouTube(await api("/api/youtube/disconnect", {})); }
  catch (error) { youtubeNote(error.message); }
});

$("upload").addEventListener("click", async () => {
  youtubeNote("");
  try {
    const result = await api("/api/youtube/upload", { privacy: $("privacy").value || "unlisted" });
    $("upload-link").classList.remove("hidden");
    const who = { public: "everyone", unlisted: "anyone with the link", private: "only you" }[result.privacy] || result.privacy;
    $("upload-link").innerHTML = `The video is on YouTube for ${who}: <a href="${result.url}" target="_blank" rel="noreferrer">${result.title}</a>`;
    showView("video");
  } catch (error) {
    youtubeNote(error.message);
  }
});

async function boot() {
  const data = await api("/api/state");
  state.options = data.options;
  fillSelect("privacy", PRIVACY.map((item) => ({ id: item.id, label: item.title })), "unlisted");
  picks($("privacy-picks"), PRIVACY, "unlisted", false);
  $("privacy-picks").dataset.select = "privacy";
  applyForm(data.form);
  paintPreview(data.preview);
  paintYouTube(data.youtube);
  paintJob(data.job);
  const asked = (location.hash || "#home").slice(1);
  showView(["home", "lesson", "video", "youtube"].includes(asked) ? asked : "home");
  showStep(0);
  if (data.job.status === "running") {
    showView("video");
    poll();
  }
}

boot().catch((error) => {
  document.querySelector("main").insertAdjacentHTML("afterbegin", `<p class="banner bad">${error.message}</p>`);
});
