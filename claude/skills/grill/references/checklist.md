# Decision checklist

Walk every category. Each item ends as a fact (with its source), N/A (with one line why), or a question. Skip categories that cannot apply to the stack, such as visual states for a CLI or a backend job, with one line saying so.

The examples in brackets are real gaps that caused rework when they were left open.

## 1. Goal and scope

- The problem in the user's words, and how the user will know it is solved.
- What is out of scope for this change.
- Which surfaces show the feature: every page, screen, view, email, notification, API response, admin panel and mobile client that reads the same data.

## 2. Consistency with what exists

- The sibling component or flow that already does something similar, and whether this one matches it exactly. [A drawer was approved, then rebuilt to match the comments panel.]
- Where shared UI goes: toasts, dialogs, close buttons, help buttons, menus. [The coupon result had to move to "the usual place, bottom right".]
- Whether this should be one shared component used everywhere instead of a copy per surface. [Verdict logic was copied into the wall and drifted.]
- Earlier decisions, rules or memory notes that this request touches or contradicts. Quote them. [The score was "shown to every reader" in a rule and "hidden until voted" in the same day's pick.]
- Conventions that apply to the work itself: commit message style, file placement, naming, test layout.

## 3. Behaviour and interaction

- How each input is entered and submitted: typed, picked, stepped, Enter, a button, auto-save. [The price input got a "Use" button that the user did not want.]
- Limits and validation: minimum, maximum, format, and where each is enforced (client, server, both). [A custom price had no maximum.]
- What the user sees for each error, and where.
- Undo, edit, delete and finality: what can be changed afterwards, and for how long.
- What happens to the user's place after a redirect, sign-in or reload (scroll position, an open panel, a URL hash). [The `#market-signal` hash was lost on sign-in.]
- Loading, optimistic updates, and what happens when a request fails.
- Keyboard, focus order, screen-reader announcements.

## 4. Roles and states

- What each role sees and can do: guest, signed-in user, owner or author, admin, a blocked or limited user.
- Data states: empty, one item, many, very long text, missing optional fields, under a threshold, over a limit.
- Time states: before an action, during, just after, and later.

## 5. Visual and layout (UI work only)

- Widths: the smallest supported phone width (check 320 and 360px), a common phone, a tablet, about 1024px, and desktop. Say what changes at each. [Rows broke at 320 and 360px; auth panels broke at 1024px.]
- Short viewports where the content must fit without scrolling. [The guest vote panel needed a scroll.]
- Light and dark theme, if the app has both.
- Hover and touch: what replaces hover on a touch screen, and the hit area of each target. [Clicks landed in the wrong place on the card icon.]
- Motion: what moves, when, for how long, and the reduced-motion version.
- Copy: every visible string, its length on the smallest width, and which helper text is not needed. [Extra copy such as "You can undo this" was added unasked and removed later.]
- Icons and imagery: which icon, its meaning, and whether it is used elsewhere for a different meaning.

## 6. Data and backend

- The data shape, and whether an existing column, table or field already holds the fact.
- Migrations, defaults, and what happens to existing rows.
- Permissions and policies at the trust boundary.
- Performance: queries per request, caching, indexes, and payload size.
- Jobs, events and notifications that fire, and how often.

## 7. Stack and dependencies

- The documented API for the installed version of each library involved, with the doc reference.
- A built-in feature of the framework, the platform or CSS that removes custom code.
- Any new dependency, why it is needed, and the option of building without it. [lottie-web was planned, then dropped as unneeded.]

## 8. Measurement and rollout

- How success is measured, and whether existing analytics already answer the question. [Questions that existing analytics data already answered were asked anyway.]
- Feature flags, gradual rollout, and the mobile app or API clients that must keep working.

## 9. Verification

- The end-to-end test of the main user flow.
- A property test for any round-trip, invariant or bound.
- The exact screenshots that prove each visual decision: surface, width, theme, role and state.
