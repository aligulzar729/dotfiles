# The question page

One Artifact per feature, republished each round. The page shows every question of the round and saves each pick, so Claude reads the answers back instead of the user typing them.

## Before the first publish

1. Call the Artifact tool with `action: "quickstart"` and `intent: "other"`, then load the `artifact-design` skill. Load `artifact-capabilities` too, because the page uses the `db` capability.
2. Write the page to the scratchpad as `grill-<feature>.html`.
3. Open the local file in Playwright and check the console for errors before every publish. Outside claude.ai `claude.use` does not exist, so the page must render without it (see "Saving picks"). A republish with a syntax error breaks the whole page.

## Layout

- A header with the feature goal, the round number, and "answered x of n".
- One card per question, in dependency order. Each card has:
  - the question and the problem it settles,
  - the options, each with its consequence; the recommended option is labelled "Recommended" in words, with the reason,
  - a free-text "Other" answer and a note field,
  - a "Saved" state after the pick is stored.
- Earlier rounds are collapsed at the bottom, read-only, showing each pick.
- A short line at the end: "Reply done in the chat when you have picked."

## Visual options

A visual option must let the user judge it the way they will see it in the app.

- Build each option as real markup with the project's own tokens: copy the colour variables, fonts, radii and spacing from the project's theme file, and reproduce the sibling component's real structure. Never use generic stand-ins for the surrounding UI.
- Show each option at real size inside its real context (a card in a grid, a row in a toolbar, a panel on a page), not floating alone.
- Give every visual question the toggles that its checklist items name: width (for example 320, 360, 390, 768, 1024 and 1440px containers), light and dark, hover and touch (touch shows the tap state and the hit area), and each role and data state that changes the result.
- Make motion and hover work live. Respect `prefers-reduced-motion` in the mockup too.
- For a choice between a few options, show them side by side at the same width so they can be compared. For many options, use a grid with one shared set of toggles.
- When the user asked for more or better ideas, add options to the same question instead of opening a new one.

## Saving picks

Declare `capabilities: {db: {}}` when publishing. Store one document per question at `answers/<questionId>`:

```js
const state = { db: null };

async function connect() {
  const db = await window.claude?.use?.("db");
  if (!db) {
    document.body.dataset.offline = "true"; // show: "Picks cannot be saved here. Answer in the chat."
    return;
  }
  state.db = db;
  const snapshot = await db.collection("answers").get();
  snapshot.docs.forEach((doc) => restorePick(doc.id, doc.data()));
}

async function savePick(questionId, pick) {
  if (!state.db) return;
  await state.db.doc(`answers/${questionId}`).set({
    round: pick.round,
    choice: pick.choice, // the option id, or "other"
    other: pick.other ?? "",
    note: pick.note ?? "",
    savedAt: new Date().toISOString(),
  });
  markSaved(questionId);
}

connect();
```

- Save when a pick changes, and debounce text fields (about 600ms). Write one document at a time, only when the value changed.
- Use a 10 second timeout on loading, and show the offline note if it passes.
- Set every value from the saved data with `textContent`, never as HTML.
- Question ids are stable across rounds (`r1-price-input`), so a republish keeps the earlier answers. Data in `db` survives a republish.

## Reading the answers

When the user says "done", call `ArtifactData` with `action: "list"` and `path: "answers"` on the page URL. Compare against the round's question ids: a missing id is an unanswered question, so ask about it in the chat in one line. Then read every note and "Other" answer before writing the next round.

After the first publish, run that `list` once to confirm the collection is reachable, and tell the user in one line what was checked.
