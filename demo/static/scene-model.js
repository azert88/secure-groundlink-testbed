// Scene model of one recorded link scenario, built ONLY from the journal of the session (demo/model.link_view):
// one event per journal row, in journal order; empty slots only where the receiver reported missing counters.
// No DOM, no rendering: imported by scene.js (browser) and by tests (node).

export const KIND = {
  accepted: { color: "#5BD68A", label: "accepted, stored in the station log" },
  forged: { color: "#E5604D", label: "forged (bad_tag): stopped at the check" },
  replayed: { color: "#A8746E", label: "replay of an earlier frame or pass: stopped at the check" },
  stopped: { color: "#A8746E", label: "other rejection: stopped at the check" },
}

export function kindOf(row) {
  if (row.accepted) return "accepted"
  if (row.verdict === "bad_tag") return "forged"
  if (row.verdict === "replay" || row.verdict === "rollback") return "replayed"
  return "stopped"
}

// Counts recomputed from the journal rows (the reference when they differ from the stored summary).
export function journalCounts(rows) {
  const rejected = {}
  let accepted = 0, missing = 0
  for (const r of rows) {
    missing += r.missing || 0
    if (r.accepted) accepted += 1
    else rejected[r.verdict] = (rejected[r.verdict] || 0) + 1
  }
  return { received: rows.length, accepted, missing, rejected }
}

function sameRejected(a, b) {
  const ka = Object.keys(a || {}).sort(), kb = Object.keys(b || {}).sort()
  return ka.length === kb.length && ka.every((k, i) => k === kb[i] && a[k] === b[k])
}

// mode: "SIMULATION" | "NETWORK LINK (no radio)"; scenario: one entry of link_view().scenarios.
export function buildTimeline(scenario, mode) {
  const rows = (scenario && scenario.journal) || []
  const network = String(mode || "").startsWith("NETWORK")
  const events = [], slots = [], groups = {}
  rows.forEach((r, k) => {
    for (let m = 0; m < (r.missing || 0); m++) {
      slots.push({ state: "empty", counter: r.counter == null ? null : r.counter - r.missing + m, row: k })
    }
    const kind = kindOf(r)
    const ev = { row: k, kind, verdict: r.verdict, reason: r.reason || null, counter: r.counter, epoch: r.epoch,
                 origin: r.source === "attacker" ? "attacker" : "satellite", viaRelay: network && r.source !== "attacker" }
    if (kind === "accepted") {
      ev.slot = slots.length
      slots.push({ state: "filled", counter: r.counter, row: k })
    } else {
      const g = groups[r.verdict] || (groups[r.verdict] = { verdict: r.verdict, kind, reason: r.reason || null, rows: [], epochs: [] })
      ev.pile = { group: r.verdict, index: g.rows.length }
      g.rows.push(k)
      if (r.epoch != null && !g.epochs.includes(r.epoch)) g.epochs.push(r.epoch)
    }
    events.push(ev)
  })
  const counts = journalCounts(rows)
  const summary = { received: scenario && scenario.received, accepted: scenario && scenario.accepted,
                    missing: scenario && scenario.missing, rejected: scenario && scenario.rejected }
  const matchesSummary = summary.received === counts.received && summary.accepted === counts.accepted &&
    summary.missing === counts.missing && sameRejected(summary.rejected, counts.rejected)
  return { network, events, slots, groups: Object.values(groups), counts, summary, matchesSummary,
           kindsPresent: [...new Set(events.map((e) => e.kind))], hasEmptySlots: slots.some((s) => s.state === "empty") }
}

// State after the first `upto` journal rows (replay); upto = undefined -> whole scenario.
export function stateAt(tl, upto) {
  const n = upto === undefined ? tl.events.length : Math.max(0, Math.min(upto, tl.events.length))
  const shown = tl.events.slice(0, n)
  const rowsShown = new Set(shown.map((e) => e.row))
  return {
    n,
    events: shown,
    slots: tl.slots.filter((s) => rowsShown.has(s.row)),
    groups: tl.groups.map((g) => ({ ...g, count: g.rows.filter((r) => rowsShown.has(r)).length })).filter((g) => g.count),
    counts: {
      received: n,
      accepted: shown.filter((e) => e.kind === "accepted").length,
      missing: tl.slots.filter((s) => s.state === "empty" && rowsShown.has(s.row)).length,
      rejected: shown.filter((e) => e.kind !== "accepted").reduce((o, e) => ((o[e.verdict] = (o[e.verdict] || 0) + 1), o), {}),
    },
  }
}
