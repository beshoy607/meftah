// Matching and planning, ported from src/meftah. tests/test_web.py checks that both agree.

const DEGREES = ["bachelor", "master", "phd"];
const MAX_STEPS = 5;
const FOUNDATION_SHARE = 0.6;

const byName = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
const normalize = (text) => text.toLowerCase().replace(/[\s-]+/g, " ");

export function createVocabulary({ implies, aliases, aliasPattern, caseSkills, casePattern }) {
  const byAlias = new Map(Object.entries(aliases));

  function find(text) {
    const found = [];
    for (const match of text.matchAll(new RegExp(aliasPattern, "gi"))) {
      const skill = byAlias.get(normalize(match[0]));
      if (skill) found.push({ start: match.index, end: match.index + match[0].length, skill });
    }
    for (const match of text.matchAll(new RegExp(casePattern, "g"))) {
      const group = match.slice(1).findIndex((part) => part !== undefined);
      found.push({ start: match.index, end: match.index + match[0].length, skill: caseSkills[group] });
    }
    found.sort((a, b) => a.start - b.start || b.end - a.end);

    const skills = new Set();
    let lastEnd = 0;
    for (const { start, end, skill } of found) {
      if (start < lastEnd) continue;
      skills.add(skill);
      lastEnd = end;
    }
    return [...skills];
  }

  function expand(skills) {
    const known = new Set(skills);
    // A Set visits items added while it is being iterated, so this is transitive.
    for (const skill of known) (implies[skill] || []).forEach((s) => known.add(s));
    return known;
  }

  return { find, expand, names: Object.keys(implies) };
}

const isMet = (group, known) => group.some((skill) => known.has(skill));
const coverage = (job, known) => job.required.filter((group) => isMet(group, known)).length / job.required.length;

export const missing = (job, known) => job.required.filter((group) => !isMet(group, known));
export const isReady = (job, known, threshold) => coverage(job, known) >= threshold;

export const isNear = (job, known, vocabulary, threshold) =>
  !isReady(job, known, threshold) &&
  missing(job, known).some((group) =>
    group.some((skill) => isReady(job, vocabulary.expand([...known, skill]), threshold)));

export function selectJobs(jobs, { levels, degree, experience, location }) {
  const places = location.toLowerCase().split(",").map((p) => p.trim()).filter(Boolean);
  return jobs.filter((job) =>
    levels.includes(job.level) &&
    (job.degree === null || DEGREES.indexOf(job.degree) <= DEGREES.indexOf(degree)) &&
    (job.years === null || job.years <= experience) &&
    (!places.length || job.locations.some((l) => places.some((p) => l.toLowerCase().includes(p)))));
}

export function planSkills(jobs, skills, vocabulary, threshold) {
  let known = vocabulary.expand(skills);
  const steps = [];
  while (steps.length < MAX_STEPS) {
    const locked = jobs.filter((job) => !isReady(job, known, threshold));
    const wanted = new Set(locked.flatMap((job) => missing(job, known).flat()));
    if (!wanted.size) break;

    const candidates = [...vocabulary.expand(wanted)].filter((skill) => !known.has(skill));
    const gains = new Map(candidates.map((skill) => [skill, gain(locked, known, vocabulary.expand([...known, skill]), threshold)]));
    const skill = bestSkill(gains, vocabulary);
    const after = vocabulary.expand([...known, skill]);
    const learned = new Set([...after].filter((s) => !known.has(s)));
    known = after;
    steps.push({
      skill,
      covers: [...learned].filter((s) => s !== skill).sort(byName),
      unlocked: gains.get(skill).unlocked,
      total: jobs.filter((job) => isReady(job, known, threshold)).length,
      demand: jobs.filter((job) => job.required.some((group) => isMet(group, learned))).length,
    });
  }
  return steps;
}

function gain(locked, before, after, threshold) {
  const progress = locked.reduce((sum, job) => sum + (coverage(job, after) - coverage(job, before)), 0);
  return {
    unlocked: locked.filter((job) => isReady(job, after, threshold)).length,
    progress: Math.round(progress * 1e9) / 1e9,
  };
}

function bestSkill(gains, vocabulary) {
  const best = (skills) => [...skills].sort((a, b) =>
    gains.get(b).unlocked - gains.get(a).unlocked || gains.get(b).progress - gains.get(a).progress || byName(a, b))[0];

  const winner = best(gains.keys());
  const needed = FOUNDATION_SHARE * gains.get(winner).unlocked;
  const foundations = [...vocabulary.expand([winner])].filter((skill) =>
    skill !== winner && gains.get(skill)?.unlocked && gains.get(skill).unlocked >= needed);
  return foundations.length ? best(foundations) : winner;
}
