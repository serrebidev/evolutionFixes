# Evolution Message List Fixes
**Retired.** Linda itself now does all of this: getlinda/linda#90 (focus, row reading, Preferences Tab, Alt+Tab) and getlinda/linda#122 (no "not selected", no self-naming columns). Evolution 3.64 also describes its message list icons itself (GNOME/evolution!263). Uninstall this add-on; with it, Linda patches the same code twice.


A Linda (NVDA on Linux) add-on that makes Evolution's mail list usable.

Without it, Linda says nothing as you arrow through Evolution's messages, and with Linda's own row
reading it would say "Unseen; Attachment: Attachment; Flagged: Flagged; From: ..." for every one.

With it, each message reads bluntly:

unread, Google, Security alert, Today 11:02

"unread" is only said for unread messages, and the sender's email address is left out when they have a
name.

## Preferences window

Up and Down in the section list switch sections. Tab or Shift+Tab then goes to that section's first
setting. Without the add-on, Tab moves to the next section and switches to it.

## Install

Download the `.nvda-addon` file from the latest release and open it with Linda, then restart Linda.

## Tip

Turn off Evolution's preview pane (View, Preview, Show Message Preview, or Ctrl+M) so arrowing through
the list does not load every message. Press Enter to open one.

## Why it is needed

Evolution's list is its own widget (ETable), not a GTK tree view. It never says it has the focus, has
no TableCell interface on its cells, and never marks a row selected, so Linda drops its row changes and
cannot find a cell's row. The add-on fills those gaps for Evolution only. The same fixes are offered to
Linda upstream so this add-on can shrink to the row wording.

## Release

Bump `version` in `addon/manifest.ini`, add a `## <version>` section to `CHANGELOG.md`, push, then run
the `release` workflow on GitHub (`gh workflow run release.yml -f dry_run=false`). It tests, builds and
publishes the release on Forgejo.
