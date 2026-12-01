# Changelog

## 1.2.1

- The add-on package now carries this version's changes in its manifest, so the NVDA Add-on Store shows them as the version's What's new. No change to how Linda reads Evolution's message list.

## 1.2.0

- Alt+Tab back into Evolution is faster: Linda checks the control that had the focus before searching the whole window, a search that took about 250 ms in a large mailbox.
- Alt+Tab into Evolution reads the selected message in the list, not "layered pane", and the list has the focus at once.
- Closing a message window no longer makes Linda search the main window before it is active again.

## 1.1.0

- Preferences window: Tab and Shift+Tab in the section list go to the current section's settings. Before, Tab went to the next section and switched to it, so tabbing always ended on Appearance.

## 1.0.0

- Linda reads Evolution's message list as you arrow through it. Before, it said nothing.
- Each message reads as: unread (when it is), sender name, subject, date.
- No "not selected" on every message.
