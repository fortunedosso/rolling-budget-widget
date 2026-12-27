// Variables used by Scriptable.
// These must be at the very top of the file. Do not edit.
// icon-color: blue; icon-glyph: dollar-sign;

/**
 * Spend Check — iOS Scriptable Home Screen Widget
 *
 * Fetches rolling 30-day purchase counts ($50+, $100+, $500+, $1K+) from an
 * AWS API Gateway -> Lambda -> DynamoDB backend and renders a compact Small
 * (2x2 grid) or Medium (4-column strip) Home Screen widget.
 *
 * Setup:
 *   1. Replace BASE_URL with your API Gateway HTTP API Invoke URL (no trailing slash).
 *   2. Replace API_KEY with the API_KEY configured in your Lambda environment variables.
 *   3. Do NOT commit your real URL or API key to a public repository.
 */

const BASE_URL = "https://YOUR_API_ID.execute-api.YOUR_REGION.amazonaws.com";
const API_KEY = "YOUR_API_KEY";

/**
 * Queries GET /purchases with the x-api-key header.
 * Returns a counts object on success, or null if the request/auth fails.
 */
async function fetchCounts() {
  const req = new Request(`${BASE_URL}/purchases`);
  // API Gateway / Lambda expects the shared secret in x-api-key.
  req.headers = { "x-api-key": API_KEY };

  try {
    const data = await req.loadJSON();
    // Guard against 401/error JSON payloads that lack a `counts` field.
    if (!data || !data.counts) {
      return null;
    }
    return data.counts;
  } catch (e) {
    console.error("Failed to fetch spend counts:", e);
    return null;
  }
}

/**
 * Adds a single rounded tier card (count + label) to the given row stack.
 */
function buildCell(row, label, count, hexColor) {
  const cell = row.addStack();
  cell.layoutVertically();
  cell.backgroundColor = new Color("#1c1c1e");
  cell.cornerRadius = 10;
  cell.setPadding(8, 8, 8, 8);
  cell.centerAlignContent();

  const numText = cell.addText(String(count));
  numText.font = Font.boldRoundedSystemFont(24);
  numText.textColor = new Color(hexColor);
  numText.centerAlignText();

  cell.addSpacer(2);

  const labelText = cell.addText(label);
  labelText.font = Font.mediumSystemFont(11);
  labelText.textColor = Color.gray();
  labelText.centerAlignText();
}

/**
 * Builds the ListWidget layout for Small (2x2) and Medium (1x4) widget families.
 */
async function createWidget() {
  const counts = await fetchCounts();
  const w = new ListWidget();
  w.backgroundColor = new Color("#000000");
  w.setPadding(12, 12, 12, 12);

  const title = w.addText("30-DAY SPEND");
  title.font = Font.semiboldSystemFont(10);
  title.textColor = Color.gray();
  w.addSpacer(8);

  if (!counts) {
    const err = w.addText("Offline / Auth Error");
    err.font = Font.systemFont(12);
    err.textColor = Color.red();
    return w;
  }

  const tiers = [
    { key: "50", label: "$50+", color: "#0a84ff" },
    { key: "100", label: "$100+", color: "#ff9f0a" },
    { key: "500", label: "$500+", color: "#ff453a" },
    { key: "1000", label: "$1K+", color: "#bf5af2" },
  ];

  if (config.widgetFamily === "medium") {
    // Medium widget: 4-column horizontal bar.
    const row = w.addStack();
    row.spacing = 8;
    for (const t of tiers) {
      buildCell(row, t.label, counts[t.key] ?? 0, t.color);
    }
  } else {
    // Small widget (default): 2x2 grid.
    const topRow = w.addStack();
    topRow.spacing = 8;
    buildCell(topRow, tiers[0].label, counts[tiers[0].key] ?? 0, tiers[0].color);
    buildCell(topRow, tiers[1].label, counts[tiers[1].key] ?? 0, tiers[1].color);

    w.addSpacer(8);

    const botRow = w.addStack();
    botRow.spacing = 8;
    buildCell(botRow, tiers[2].label, counts[tiers[2].key] ?? 0, tiers[2].color);
    buildCell(botRow, tiers[3].label, counts[tiers[3].key] ?? 0, tiers[3].color);
  }

  // Hint to iOS to refresh roughly every 30 minutes (exact timing is OS-managed).
  w.refreshAfterDate = new Date(Date.now() + 30 * 60 * 1000);
  return w;
}

const widget = await createWidget();

if (config.runsInWidget) {
  Script.setWidget(widget);
} else if (!config.runsInSiri && !config.runsFromHomeScreen) {
  // Show a preview when run manually inside the Scriptable app.
  // Tip: in your Apple Shortcut's "Run Script" action, toggle "Run in App" OFF
  // so it refreshes silently in the background without opening this modal.
  await widget.presentSmall();
}

Script.complete();
