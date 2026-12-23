import data from "./data.mjs";
import { createVocabulary, isNear, isReady, missing, planSkills, selectJobs } from "./core.mjs";

const MAX_FILE_BYTES = 10 * 1024 * 1024;
const SUGGESTIONS = 14;
const PAGE_SIZE = 25;

const vocabulary = createVocabulary(data.vocabulary);
const byId = (id) => document.getElementById(id);
const jobsWord = (n) => `${n.toLocaleString("en")} ${n === 1 ? "job" : "jobs"}`;

let skills = new Set();
let view = "ready";
let shownLimit = PAGE_SIZE;

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// ---------- Reading the CV ----------

async function readPdf(file) {
  const pdfjs = await import("./vendor/pdf.min.mjs");
  pdfjs.GlobalWorkerOptions.workerSrc = new URL("./vendor/pdf.worker.min.mjs", import.meta.url).href;
  const task = pdfjs.getDocument({ data: await file.arrayBuffer() });
  try {
    const pdf = await task.promise;
    const pages = [];
    for (let number = 1; number <= pdf.numPages; number += 1) {
      const { items } = await (await pdf.getPage(number)).getTextContent();
      pages.push(items.map((item) => item.str + (item.hasEOL ? "\n" : "")).join(""));
    }
    return pages.join("\n");
  } finally {
    await task.destroy();
  }
}

async function readCv(file) {
  if (file.size > MAX_FILE_BYTES) return fail("That file is over 10 MB. Choose a smaller one.");
  const isPdf = /\.pdf$/i.test(file.name);
  if (!isPdf && !/\.(txt|md)$/i.test(file.name)) return fail("Choose a PDF or text file. In Word, use Save as PDF.");

  say("Reading your CV…");
  let text;
  try {
    text = isPdf ? await readPdf(file) : await file.text();
  } catch (error) {
    console.error(error);
    return fail("This file could not be read. It may be damaged or locked with a password.");
  }
  const found = vocabulary.find(text);
  if (!found.length) {
    return fail(text.trim()
      ? "No known skills found. Add yours below."
      : "This PDF has no text, so it is probably a scanned image. Add your skills below.");
  }
  skills = new Set(found);
  say(`Found ${found.length} ${found.length === 1 ? "skill" : "skills"}. Check them under “Your profile”.`);
  open();
  byId("workspace").scrollIntoView({ block: "start" });
}

function say(message) {
  byId("status").textContent = message;
}

function fail(message) {
  say(message);
  open();
}

function open() {
  byId("workspace").hidden = false;
  update();
}

// ---------- Results ----------

const readProfile = () => ({
  levels: [...document.querySelectorAll("[name=level]:checked")].map((box) => box.value),
  degree: byId("degree").value,
  experience: Number(byId("experience").value),
  location: byId("location").value,
});

function skillChip(skill, label, action) {
  const chip = el("button", "chip", skill);
  chip.setAttribute("aria-label", `${label} ${skill}`);
  chip.addEventListener("click", () => { action(skill); update(); });
  return chip;
}

const addSkill = (skill) => { skills = new Set([...skills, skill]); };
const removeSkill = (skill) => { skills = new Set([...skills].filter((s) => s !== skill)); };

function renderProfile(jobs, known) {
  const mine = [...skills].sort().map((skill) => {
    const chip = skillChip(skill, "Remove", removeSkill);
    chip.append(" ×");
    return chip;
  });
  byId("mine").replaceChildren(...(mine.length ? mine : [el("p", "muted", "None yet. Add some below.")]));

  const demand = new Map();
  jobs.forEach((job) => new Set(job.required.flat()).forEach((s) => demand.set(s, (demand.get(s) || 0) + 1)));
  const suggested = [...demand].filter(([s]) => !known.has(s)).sort((a, b) => b[1] - a[1]).slice(0, SUGGESTIONS);
  byId("suggested").replaceChildren(...suggested.map(([skill, count]) => {
    const chip = skillChip(skill, "Add", addSkill);
    chip.title = `Asked for by ${jobsWord(count)}`;
    return chip;
  }));
}

function renderResult(jobs, readyNow, steps) {
  const [first] = steps;
  const headline = !jobs.length ? "No jobs match these filters."
    : !first ? "Your skills match every job here."
    : first.unlocked ? `Learn ${first.skill} next. It unlocks ${jobsWord(first.unlocked)}.`
    : `Start with ${first.skill}. These jobs need more than one new skill.`;
  byId("headline").textContent = headline;
  byId("summary").textContent = jobs.length
    ? `${jobsWord(jobs.length)} fit your level, degree and experience. You have at least ${Math.round(data.threshold * 100)}% of the listed skills for ${readyNow} of them today.`
    : "Try another place, more job levels or more experience.";
  byId("live").textContent = `Your skills match ${readyNow} of ${jobsWord(jobs.length)}`;
  byId("plan").hidden = !steps.length;

  const rows = [{ skill: "Today", covers: [], unlocked: 0, total: readyNow }, ...steps];
  const max = Math.max(1, ...rows.map((row) => row.total));
  byId("bars").replaceChildren(...rows.map((row, i) => renderRow(row, i, max)));
}

function renderRow(row, index, max) {
  const label = el("div", "", index ? `+ ${row.skill}` : row.skill);
  if (row.covers.length) label.append(el("small", "", `includes ${row.covers.join(", ")}`));
  const track = el("div", "track");
  const parts = [[row.total - row.unlocked, "reach"], [row.unlocked, "new"]].filter(([n]) => n > 0);
  parts.forEach(([n, kind], i) => {
    const bar = el("div", `bar ${kind}${i === parts.length - 1 ? " end" : ""}`);
    bar.style.width = `${(n / max) * 85}%`;
    track.append(bar);
  });
  track.append(el("span", "total", row.total));
  const node = el("div", "row");
  if (index) node.title = `${row.skill}: ${row.unlocked} newly unlocked, asked for by ${jobsWord(row.demand)}`;
  node.append(label, track);
  return node;
}

function renderJob(job, known) {
  const item = el("li", "job");
  const link = el(job.url ? "a" : "strong", "", job.title);
  if (job.url) Object.assign(link, { href: job.url, target: "_blank", rel: "noopener noreferrer" });
  const gaps = missing(job, known).map((group) => group.join(" or "));
  item.append(link,
    el("p", "muted", [job.company, job.locations.join("; ")].filter(Boolean).join(", ")),
    el("p", "", gaps.length ? `Missing: ${gaps.join(", ")}` : "You have every listed skill"));
  const checks = [job.years ? `asks for ${job.years}+ years of experience` : "", ...job.conditions].filter(Boolean);
  if (checks.length) item.append(el("p", "check", `Check first: ${checks.join("; ")}`));
  return item;
}

function renderJobs(jobs, known) {
  const query = byId("search").value.trim().toLowerCase();
  const inView = {
    ready: (job) => isReady(job, known, data.threshold),
    near: (job) => isNear(job, known, vocabulary, data.threshold),
    all: () => true,
  }[view];
  const matches = jobs.filter((job) => inView(job) &&
    [job.title, job.company, ...job.locations].join(" ").toLowerCase().includes(query));
  byId("jobs").replaceChildren(...matches.slice(0, shownLimit).map((job) => renderJob(job, known)));
  if (!matches.length) byId("jobs").append(el("li", "muted", "No jobs here. Try another filter or add a skill above."));
  byId("more").hidden = matches.length <= shownLimit;
  byId("more").textContent = `Show more (${matches.length - shownLimit} left)`;
  document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === view));
}

function update() {
  const known = vocabulary.expand(skills);
  const jobs = selectJobs(data.jobs, readProfile());
  const readyNow = jobs.filter((job) => isReady(job, known, data.threshold)).length;
  renderProfile(jobs, known);
  renderResult(jobs, readyNow, planSkills(jobs, skills, vocabulary, data.threshold));
  renderJobs(jobs, known);
}

// ---------- Events ----------

const refreshJobs = () => renderJobs(selectJobs(data.jobs, readProfile()), vocabulary.expand(skills));

byId("cv").addEventListener("change", (event) => {
  const [file] = event.target.files;
  if (file) readCv(file);
  event.target.value = "";
});
byId("manual").addEventListener("click", () => { open(); byId("add").focus(); });

const drop = byId("drop");
// Without this, a CV dropped just outside the box would replace the page.
["dragover", "drop"].forEach((type) => window.addEventListener(type, (event) => event.preventDefault()));
drop.addEventListener("dragover", () => drop.classList.add("over"));
["dragleave", "drop"].forEach((type) => drop.addEventListener(type, () => drop.classList.remove("over")));
drop.addEventListener("drop", (event) => {
  const [file] = event.dataTransfer.files;
  if (file) readCv(file);
});

byId("add").addEventListener("input", (event) => {
  const typed = event.target.value.trim().toLowerCase();
  const skill = vocabulary.names.find((name) => name.toLowerCase() === typed);
  // Wait for Enter when a longer name starts the same way, as "Java" does with "JavaScript".
  const isPicked = event.inputType === "insertReplacementText" || !event.inputType;
  if (skill && isPicked) commitTyped(skill);
});
byId("add").addEventListener("change", (event) => {
  const typed = event.target.value.trim().toLowerCase();
  const skill = vocabulary.names.find((name) => name.toLowerCase() === typed) || vocabulary.find(event.target.value)[0];
  if (skill) commitTyped(skill);
});
function commitTyped(skill) {
  addSkill(skill);
  byId("add").value = "";
  update();
}

document.querySelectorAll("[name=level], #degree, #experience").forEach((input) => input.addEventListener("change", update));
byId("location").addEventListener("input", update);
byId("search").addEventListener("input", () => { shownLimit = PAGE_SIZE; refreshJobs(); });
document.querySelectorAll("[data-view]").forEach((button) => button.addEventListener("click", () => {
  view = button.dataset.view;
  shownLimit = PAGE_SIZE;
  refreshJobs();
}));
byId("more").addEventListener("click", () => { shownLimit += PAGE_SIZE; refreshJobs(); });

byId("all-skills").append(...[...vocabulary.names].sort().map((name) => {
  const option = el("option");
  option.value = name;
  return option;
}));
byId("job-count").textContent = data.jobs.length.toLocaleString("en");
byId("collected").textContent = `Postings collected ${data.collectedOn}.`;
