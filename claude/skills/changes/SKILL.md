---
name: changes
description: Write a short list of what changed in a release or since a version, for one audience. Use when the user asks for a change list, "what changed since", release notes for non-technical colleagues, or the breaking and new API changes for the mobile developer. Takes a version or range and an audience.
---

# Changes

1. Find the range.
   - A named version (`v1.49.0`): the previous tag to that tag.
   - "Since 1.49.0": that tag to `HEAD`. Add uncommitted work only when the user asks for it, and label it as not committed.
   - No version: the latest tag to `HEAD`.
   Run `git fetch --tags -q` first. State the range and the release date in the title.
2. Find the audience: colleagues (non-technical) or mobile (API). If the request does not say, use colleagues.
3. Read the commits with `git log --no-merges <from>..<to>`. A title is not enough: read the diff of each commit that can matter to the audience. Help text, rule files, routes and API resources show the real behaviour. Never state an effect that the diff does not show.
4. If the user already got a list in this session, leave out those items when they ask for what is new.
5. Write the list in the chat, ready to paste. Use 10 bullets at most, the most important first, and one or two sentences for each. Do not include commit hashes.

## Colleagues

- Say what a member, a creator or a moderator can now do or see.
- Use no technical words: no package, queue, server or class names.
- Put all invisible work in one line at the end, or leave it out. Skip lint, cleanup and tests.
- Say when something was improved, not new.

## Mobile

- Use two groups: **Breaking** and **New**. Write "Breaking: none" when there are none.
- Compare `routes/api.php`, API resources, Data classes, form requests, enums, status codes and broadcast events between the two ends of the range.
- For each item, give the method and path, the field, and the old and new behaviour. Say what the app must change.
- Leave out web-only changes.
