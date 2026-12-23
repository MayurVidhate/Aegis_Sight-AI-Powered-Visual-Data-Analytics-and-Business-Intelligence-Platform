import type {
  JobSummary,
  ModelStatus,
  SafetyDocument,
  SafetyRule,
  Violation,
} from "../types";

export type InspectionDayPoint = {
  date: string;
  label: string;
  total: number;
  completed: number;
  failed: number;
  active: number;
};

export type OutcomeSlice = {
  status: "completed" | "failed" | "processing" | "pending";
  label: string;
  count: number;
};

export type ViolationTrendPoint = {
  date: string;
  label: string;
  total: number;
  potential_violation: number;
  confirmed_violation: number;
  cleared: number;
  needs_review: number;
};

export type RuleFindingRow = {
  ruleKey: string;
  ruleName: string;
  shortLabel: string;
  enabled: boolean | null;
  classAvailable: boolean | null;
  potential_violation: number;
  needs_review: number;
  confirmed_violation: number;
  cleared: number;
  total: number;
  statusSummary: string;
};

export type EquipmentCoverageState =
  | "has_findings"
  | "configured_zero"
  | "model_only"
  | "unavailable";

export type EquipmentCoverageItem = {
  key: string;
  label: string;
  state: EquipmentCoverageState;
  ruleConfigured: boolean;
  ruleEnabled: boolean | null;
  modelClassMatched: boolean;
  matchedModelClasses: string[];
  findingsCount: number;
  detail: string;
};

export type SafetyActivityEvent = {
  id: string;
  kind: "job" | "violation" | "document";
  title: string;
  detail: string;
  status: string;
  timestamp: string;
  to: string;
};

function toUtcDayKey(isoString: string | null | undefined): string | null {
  if (!isoString) return null;
  const parsed = new Date(isoString);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed.toISOString().slice(0, 10);
}

export function formatShortDay(isoDay: string): string {
  const parts = isoDay.split("-");
  if (parts.length !== 3) return isoDay;
  const date = new Date(Date.UTC(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2])));
  if (Number.isNaN(date.getTime())) return isoDay;
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  });
}

function getLast7DayKeys(referenceDates: string[]): string[] {
  if (referenceDates.length > 0) {
    return referenceDates;
  }
  const keys: string[] = [];
  const now = new Date();
  for (let offset = 6; offset >= 0; offset -= 1) {
    const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() - offset));
    keys.push(d.toISOString().slice(0, 10));
  }
  return keys;
}

export function buildInspectionActivitySeries(
  jobs: JobSummary[],
  fallbackDays: { date: string; jobs: number }[]
): InspectionDayPoint[] {
  const dayKeys = getLast7DayKeys(fallbackDays.map((row) => row.date));
  const map = new Map<string, InspectionDayPoint>();

  for (const day of dayKeys) {
    map.set(day, {
      date: day,
      label: formatShortDay(day),
      total: 0,
      completed: 0,
      failed: 0,
      active: 0,
    });
  }

  if (jobs.length === 0) {
    for (const row of fallbackDays) {
      const target = map.get(row.date);
      if (target) target.total = row.jobs;
    }
    return Array.from(map.values());
  }

  for (const job of jobs) {
    const dayKey = toUtcDayKey(job.created_at);
    if (!dayKey) continue;
    const bucket = map.get(dayKey);
    if (!bucket) continue;

    bucket.total += 1;
    if (job.status === "completed") {
      bucket.completed += 1;
    } else if (job.status === "failed") {
      bucket.failed += 1;
    } else if (job.status === "processing" || job.status === "pending") {
      bucket.active += 1;
    }
  }

  return Array.from(map.values());
}

export function buildInspectionOutcomeDistribution(
  jobs: JobSummary[],
  fallbackCounts: { completed: number; failed: number }
): OutcomeSlice[] {
  if (jobs.length === 0) {
    return [
      { status: "completed", label: "Completed", count: fallbackCounts.completed },
      { status: "failed", label: "Failed", count: fallbackCounts.failed },
      { status: "processing", label: "Processing", count: 0 },
      { status: "pending", label: "Pending", count: 0 },
    ];
  }

  const counts: Record<OutcomeSlice["status"], number> = {
    completed: 0,
    failed: 0,
    processing: 0,
    pending: 0,
  };

  for (const job of jobs) {
    if (job.status === "completed") counts.completed += 1;
    else if (job.status === "failed") counts.failed += 1;
    else if (job.status === "processing") counts.processing += 1;
    else if (job.status === "pending") counts.pending += 1;
  }

  return [
    { status: "completed", label: "Completed", count: counts.completed },
    { status: "failed", label: "Failed", count: counts.failed },
    { status: "processing", label: "Processing", count: counts.processing },
    { status: "pending", label: "Pending", count: counts.pending },
  ];
}

export function buildViolationTrendSeries(
  violations: Violation[],
  fallbackDays: { date: string; violations: number }[]
): ViolationTrendPoint[] {
  const dayKeys = getLast7DayKeys(fallbackDays.map((row) => row.date));
  const map = new Map<string, ViolationTrendPoint>();

  for (const day of dayKeys) {
    map.set(day, {
      date: day,
      label: formatShortDay(day),
      total: 0,
      potential_violation: 0,
      confirmed_violation: 0,
      cleared: 0,
      needs_review: 0,
    });
  }

  if (violations.length === 0) {
    for (const row of fallbackDays) {
      const target = map.get(row.date);
      if (target) target.total = row.violations;
    }
    return Array.from(map.values());
  }

  for (const item of violations) {
    const dayKey = toUtcDayKey(item.created_at);
    if (!dayKey) continue;
    const bucket = map.get(dayKey);
    if (!bucket) continue;

    bucket.total += 1;
    if (item.status === "potential_violation") bucket.potential_violation += 1;
    else if (item.status === "confirmed_violation") bucket.confirmed_violation += 1;
    else if (item.status === "cleared") bucket.cleared += 1;
    else if (item.status === "needs_review") bucket.needs_review += 1;
  }

  return Array.from(map.values());
}

function normalizeToken(name: string): string {
  return name.toLowerCase().replaceAll("-", "_").replace(/[^a-z0-9_]/g, "");
}

function toShortCategoryLabel(ruleName: string, ruleKey: string): string {
  const base = (ruleName || ruleKey.replaceAll("_", " "))
    .replace(/\s+required$/i, "")
    .trim();
  return base.replace(/\b\w/g, (ch) => ch.toUpperCase());
}

function summarizeRuleStatus(
  total: number,
  enabled: boolean | null,
  classAvailable: boolean | null
): string {
  if (total > 0) {
    if (enabled === false) {
      return `Rule disabled · ${total.toLocaleString()} stored finding${total === 1 ? "" : "s"}`;
    }
    return `Active rule · ${total.toLocaleString()} stored finding${total === 1 ? "" : "s"}`;
  }
  if (classAvailable === false) {
    return "Model class unavailable · 0 findings";
  }
  if (enabled === false) {
    return "Disabled in Settings · 0 findings";
  }
  if (enabled === true) {
    return "Active rule · 0 findings";
  }
  return "0 stored findings";
}

export function buildRuleFindingsBreakdown(
  violations: Violation[],
  rules: SafetyRule[] = [],
  fallbackCategories: { category: string; count: number }[] = []
): RuleFindingRow[] {
  const map = new Map<string, RuleFindingRow>();
  const ruleOrder = new Map<string, number>();

  rules.forEach((rule, index) => {
    const key = rule.rule_key;
    ruleOrder.set(key, index);
    map.set(key, {
      ruleKey: key,
      ruleName: rule.name,
      shortLabel: toShortCategoryLabel(rule.name, key),
      enabled: rule.enabled,
      classAvailable: rule.class_available,
      potential_violation: 0,
      needs_review: 0,
      confirmed_violation: 0,
      cleared: 0,
      total: 0,
      statusSummary: summarizeRuleStatus(0, rule.enabled, rule.class_available),
    });
  });

  if (violations.length > 0) {
    for (const item of violations) {
      const key = item.rule_key || item.rule_name || "unknown";
      let row = map.get(key);
      if (!row) {
        const displayName = item.rule_name || key.replaceAll("_", " ");
        row = {
          ruleKey: key,
          ruleName: displayName,
          shortLabel: toShortCategoryLabel(displayName, key),
          enabled: null,
          classAvailable: null,
          potential_violation: 0,
          needs_review: 0,
          confirmed_violation: 0,
          cleared: 0,
          total: 0,
          statusSummary: "",
        };
        map.set(key, row);
      }

      row.total += 1;
      if (item.status === "potential_violation") row.potential_violation += 1;
      else if (item.status === "needs_review") row.needs_review += 1;
      else if (item.status === "confirmed_violation") row.confirmed_violation += 1;
      else if (item.status === "cleared") row.cleared += 1;
    }
  } else {
    for (const cat of fallbackCategories) {
      const key = cat.category || "unknown";
      let row = map.get(key);
      if (!row) {
        const displayName = key.replaceAll("_", " ");
        row = {
          ruleKey: key,
          ruleName: displayName,
          shortLabel: toShortCategoryLabel(displayName, key),
          enabled: null,
          classAvailable: null,
          potential_violation: 0,
          needs_review: 0,
          confirmed_violation: 0,
          cleared: 0,
          total: 0,
          statusSummary: "",
        };
        map.set(key, row);
      }
      row.total = Math.max(row.total, cat.count);
    }
  }

  for (const row of map.values()) {
    row.statusSummary = summarizeRuleStatus(row.total, row.enabled, row.classAvailable);
  }

  return Array.from(map.values()).sort((a, b) => {
    if (b.total !== a.total) return b.total - a.total;
    const orderA = ruleOrder.get(a.ruleKey) ?? Number.MAX_SAFE_INTEGER;
    const orderB = ruleOrder.get(b.ruleKey) ?? Number.MAX_SAFE_INTEGER;
    return orderA - orderB;
  });
}

export type PpeCategoryTotal = {
  ruleKey: string;
  ruleName: string;
  shortLabel: string;
  count: number;
  statusSummary: string;
};

export function buildViolationsByCategorySeries(
  rules: SafetyRule[],
  categoryCounts: { category: string; count: number }[]
): PpeCategoryTotal[] {
  const countMap = new Map<string, number>();
  for (const item of categoryCounts) {
    const key = item.category || "unknown";
    countMap.set(key, (countMap.get(key) ?? 0) + Number(item.count || 0));
  }

  const map = new Map<string, PpeCategoryTotal>();
  const ruleOrder = new Map<string, number>();

  rules.forEach((rule, index) => {
    ruleOrder.set(rule.rule_key, index);
    const count = countMap.get(rule.rule_key) ?? 0;
    map.set(rule.rule_key, {
      ruleKey: rule.rule_key,
      ruleName: rule.name,
      shortLabel: toShortCategoryLabel(rule.name, rule.rule_key),
      count,
      statusSummary: summarizeRuleStatus(count, rule.enabled, rule.class_available),
    });
  });

  for (const [key, count] of countMap.entries()) {
    if (map.has(key)) continue;
    const displayName = key.replaceAll("_", " ");
    map.set(key, {
      ruleKey: key,
      ruleName: displayName,
      shortLabel: toShortCategoryLabel(displayName, key),
      count,
      statusSummary: summarizeRuleStatus(count, null, null),
    });
  }

  return Array.from(map.values()).sort((a, b) => {
    if (b.count !== a.count) return b.count - a.count;
    const orderA = ruleOrder.get(a.ruleKey) ?? Number.MAX_SAFE_INTEGER;
    const orderB = ruleOrder.get(b.ruleKey) ?? Number.MAX_SAFE_INTEGER;
    return orderA - orderB;
  });
}

const PPE_EQUIPMENT_CATALOG: { key: string; label: string; aliases: string[] }[] = [
  {
    key: "helmet",
    label: "Helmet",
    aliases: ["helmet", "hardhat", "hard_hat", "safety_helmet", "head_protection", "hat"],
  },
  {
    key: "vest",
    label: "Safety Vest",
    aliases: ["vest", "safety_vest", "hi_vis", "high_vis", "highvis", "reflective_vest", "jacket"],
  },
  {
    key: "goggles",
    label: "Safety Goggles",
    aliases: ["goggles", "goggle", "safety_goggles", "glasses", "safety_glasses", "eye_protection"],
  },
  {
    key: "gloves",
    label: "Safety Gloves",
    aliases: ["gloves", "glove", "hand_gloves", "safety_gloves", "protective_gloves"],
  },
  {
    key: "boots",
    label: "Safety Boots",
    aliases: ["boots", "boot", "safety_boots", "work_boots", "steel_toe_boots", "footwear"],
  },
  {
    key: "face_shield",
    label: "Face Shield",
    aliases: ["face_shield", "faceshield", "shield", "visor"],
  },
  {
    key: "mask",
    label: "Respirator / Mask",
    aliases: ["mask", "respirator", "face_mask", "n95", "dust_mask"],
  },
  {
    key: "ear_protection",
    label: "Ear Protection",
    aliases: ["ear_protection", "earmuffs", "earplugs", "hearing_protection"],
  },
];

export function buildPpeCoverageCatalog(
  rules: SafetyRule[],
  model: ModelStatus,
  ruleRows: RuleFindingRow[]
): EquipmentCoverageItem[] {
  const modelClassNames = model.class_names ?? [];
  const normalizedModelClasses = modelClassNames.map((name) => ({
    raw: name,
    norm: normalizeToken(name),
  }));

  const rowMap = new Map(ruleRows.map((row) => [row.ruleKey, row]));
  const ruleByKey = new Map(rules.map((rule) => [rule.rule_key, rule]));
  const coveredRuleKeys = new Set<string>();

  const items: EquipmentCoverageItem[] = PPE_EQUIPMENT_CATALOG.map((entry) => {
    const rule = ruleByKey.get(entry.key);
    if (rule) {
      coveredRuleKeys.add(rule.rule_key);
    }

    const row = rowMap.get(entry.key);
    const findingsCount = row?.total ?? 0;

    const aliasSet = new Set([
      ...entry.aliases.map(normalizeToken),
      ...(rule?.class_aliases.map(normalizeToken) ?? []),
    ]);

    const matchedModelClasses = normalizedModelClasses
      .filter((cls) => aliasSet.has(cls.norm))
      .map((cls) => cls.raw);

    const modelClassMatched =
      matchedModelClasses.length > 0 || rule?.class_available === true;

    let state: EquipmentCoverageState;
    let detail: string;

    if (rule && findingsCount > 0) {
      state = "has_findings";
      detail = `${rule.enabled ? "Rule enabled" : "Rule disabled"} · Model class ${
        modelClassMatched ? "matched" : "missing"
      } · ${findingsCount} finding${findingsCount === 1 ? "" : "s"}`;
    } else if (rule) {
      state = "configured_zero";
      if (!rule.enabled) {
        detail = `Rule disabled in Settings · ${
          modelClassMatched ? `Model class "${matchedModelClasses[0] ?? entry.key}" present` : "Model class unavailable"
        } · 0 findings`;
      } else if (rule.class_available === false || !modelClassMatched) {
        detail = "Rule enabled, but YOLO weights lack a matching class · 0 findings";
      } else {
        detail = `Rule enabled · Model class "${matchedModelClasses[0] ?? entry.key}" present · 0 findings`;
      }
    } else if (modelClassMatched) {
      state = "model_only";
      detail = `Detected by model (${matchedModelClasses.join(", ")}) · No SafetyRule configured`;
    } else {
      state = "unavailable";
      detail = "Unavailable — no SafetyRule and no matching class in active model";
    }

    return {
      key: entry.key,
      label: rule ? toShortCategoryLabel(rule.name, rule.rule_key) : entry.label,
      state,
      ruleConfigured: Boolean(rule),
      ruleEnabled: rule ? rule.enabled : null,
      modelClassMatched,
      matchedModelClasses,
      findingsCount,
      detail,
    };
  });

  // Include any additional custom SafetyRule rows not part of the fixed catalog
  for (const rule of rules) {
    if (coveredRuleKeys.has(rule.rule_key)) continue;
    const row = rowMap.get(rule.rule_key);
    const findingsCount = row?.total ?? 0;
    const aliasSet = new Set(rule.class_aliases.map(normalizeToken));
    const matchedModelClasses = normalizedModelClasses
      .filter((cls) => aliasSet.has(cls.norm))
      .map((cls) => cls.raw);
    const modelClassMatched = matchedModelClasses.length > 0 || rule.class_available === true;

    items.push({
      key: rule.rule_key,
      label: toShortCategoryLabel(rule.name, rule.rule_key),
      state: findingsCount > 0 ? "has_findings" : "configured_zero",
      ruleConfigured: true,
      ruleEnabled: rule.enabled,
      modelClassMatched,
      matchedModelClasses,
      findingsCount,
      detail: summarizeRuleStatus(findingsCount, rule.enabled, rule.class_available),
    });
  }

  return items;
}

export function buildSafetyActivityFeed(
  jobs: JobSummary[],
  violations: Violation[],
  documents: SafetyDocument[],
  limit = 12
): SafetyActivityEvent[] {
  const events: SafetyActivityEvent[] = [];

  for (const job of jobs) {
    const ts = job.completed_at || job.created_at;
    const verb =
      job.status === "completed"
        ? "Inspection completed"
        : job.status === "failed"
          ? "Inspection failed"
          : "Inspection queued";
    events.push({
      id: `job-${job.id}`,
      kind: "job",
      title: `${verb}: ${job.original_filename}`,
      detail: `${job.detection_count} detections · ${job.violation_count} rule finding${
        job.violation_count === 1 ? "" : "s"
      }`,
      status: job.status,
      timestamp: ts,
      to: `/history/${job.id}`,
    });
  }

  for (const v of violations) {
    const ts = v.reviewed_at || v.created_at;
    const verb =
      v.status === "confirmed_violation"
        ? "Violation confirmed"
        : v.status === "cleared"
          ? "Finding cleared"
          : v.status === "needs_review"
            ? "Flagged for review"
            : "Potential violation identified";
    events.push({
      id: `violation-${v.id}`,
      kind: "violation",
      title: `${verb}: ${v.rule_name}`,
      detail: `${v.original_filename || "Media"} · Frame ${v.frame_index}`,
      status: v.status,
      timestamp: ts,
      to: `/violations?status=${encodeURIComponent(v.status)}`,
    });
  }

  for (const doc of documents) {
    const ts = doc.processed_at || doc.created_at;
    const verb =
      doc.status === "processed"
        ? "Document indexed"
        : doc.status === "failed"
          ? "Document processing failed"
          : "Document uploaded";
    events.push({
      id: `doc-${doc.id}`,
      kind: "document",
      title: `${verb}: ${doc.original_filename}`,
      detail:
        doc.page_count > 0
          ? `${doc.page_count} ${doc.file_ext === ".csv" ? "rows" : "pages"}`
          : "Pending extraction",
      status: doc.status,
      timestamp: ts,
      to: "/documents",
    });
  }

  return events
    .filter((item) => !Number.isNaN(new Date(item.timestamp).getTime()))
    .sort((a, b) => new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime())
    .slice(0, limit);
}
