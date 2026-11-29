"""Evolution's message list (its ETable/ETree, not a GtkTreeView) for Linda.

Two gaps in Linda for that list:
- The list never carries the focused state (the canvas around it holds the keyboard), so Linda drops
  every object:active-descendant-changed it sends as stale, and arrowing says nothing.
- It has no toolkit=gtk attribute, so Linda reads only the one cell the cursor is in, not the row.
- Its cells have no TableCell interface, so Linda cannot find their row and reads them as empty; the
  list's Table interface gives the row and column from the cell's index instead.
- Its rows never carry the selected state, so every one was read as "not selected".

In the Preferences window, Tab in the section list goes to the next section, which GTK 3's list box
selects and so switches the page: tabbing walked every section and always landed on the last. Tab and
Shift+Tab there go to the current section's page instead.

A row is read bluntly: "unread" when it is, then sender name, subject, date. Every answer that does
not change while the list is open is kept, since each question to Evolution is a round trip over the
accessibility bus and it answers slowly while it syncs.
"""

import api
import globalPluginHandler
from logHandler import log
from linuxPlatform.atspi import handler
from linuxPlatform.atspi.client import Node, NodeGone
import NVDAObjects.AtSpi as atspiObjects
from linuxPlatform.atspi import client as atspiClient
from linuxPlatform.atspi.client import Atspi, call
from controlTypes import Role, State

from .rows import _READ_COLUMNS, rowText

_EVOLUTION = "evolution"
_pidNames: dict[int, str] = {}
#: Whether a node is Evolution's list, by node key. Table nodes live as long as the folder view.
_listCache: dict[object, bool] = {}
#: Per list: the column index of each header that is read.
_columnCache: dict[object, dict[str, int]] = {}
_CACHE_LIMIT = 512


def _isEvolution(node: Node) -> bool:
	try:
		pid = handler.processIDOf(node)
	except Exception:
		return False
	name = _pidNames.get(pid)
	if name is None:
		try:
			with open(f"/proc/{pid}/comm") as f:
				name = f.read().strip()
		except OSError:
			name = ""
		_pidNames[pid] = name
	return name == _EVOLUTION


def isEvolutionList(node: Node) -> bool:
	"""Evolution's own e-table list: a table or tree table that manages its rows but, unlike a GTK 3
	tree view, names no toolkit."""
	known = _listCache.get(node.key)
	if known is not None:
		return known
	c = handler.client()
	try:
		result = (
			c.role(node) in ("table", "tree table")
			and _isEvolution(node)
			and "manages-descendants" in c.states(node)
			and "toolkit" not in c.attributes(node)
			and "Table" in c.interfaces(node)
		)
	except NodeGone:
		return False
	if len(_listCache) >= _CACHE_LIMIT:
		_listCache.clear()
	_listCache[node.key] = result
	return result


def _columns(table: Node) -> dict[str, int]:
	# shortcut: a column moved or added while the list is open is not seen until Linda restarts or the
	# folder view is rebuilt; ask again per key if that turns out to matter.
	columns = _columnCache.get(table.key)
	if columns is None:
		c = handler.client()
		_rows, count = c.tableSize(table)
		columns = {}
		for column in range(count):
			header = c.columnHeader(table, column)
			if header in _READ_COLUMNS and header not in columns:
				columns[header] = column
		if len(_columnCache) >= _CACHE_LIMIT:
			_columnCache.clear()
		_columnCache[table.key] = columns
	return columns


def _patch(module, name, makeWrapper):
	original = getattr(module, name)
	if getattr(original, "_evolutionFixes", False):
		return None
	wrapper = makeWrapper(original)
	wrapper._evolutionFixes = True
	setattr(module, name, wrapper)
	return original


def _wrapFocusCandidate(original):
	def _focusCandidate(event):
		node = original(event)
		if node is not None:
			if _isEvolution(node):
				row = _cursorRowIn(node)
				if row != node:
					log.debug(f"evolutionFixes: focus on {node} taken to the selected message {row}")
				return row
			return node
		if event[0] != "object:active-descendant-changed":
			return node
		source, anyData = event[1], event[4]
		if isinstance(anyData, Node) and isEvolutionList(source):
			# The list's row cursor moved; it is the focus even though the list says it is not focused.
			return anyData
		return None

	return _focusCandidate


def _wrapRowTableColumns(original):
	def _gtkRowTableColumns(node, tableRole, states):
		columns = original(node, tableRole, states)
		if columns is not None or not isEvolutionList(node):
			return columns
		try:
			_rows, columns = handler.client().tableSize(node)
		except NodeGone:
			return None
		return columns if columns <= atspiObjects.GTK_ROW_TABLE_COLUMN_LIMIT else None

	return _gtkRowTableColumns


def _wrapCellPosition(original):
	def cellPosition(self, node):
		if "TableCell" in self.interfaces(node):
			return original(self, node)
		table = self.parent(node)
		if table is None or not isEvolutionList(table):
			return original(self, node)
		index = self.indexInParent(node)
		return (
			call(table, Atspi.Table.get_row_at_index, index),
			call(table, Atspi.Table.get_column_at_index, index),
		)

	return cellPosition


class EvolutionRow(atspiObjects.TableRowItem):
	def _get_name(self) -> str:
		# Bluntly: the attachment and flag columns carry their own column name as text whether set or
		# not, so they say nothing, and the status column only matters when the message is unread.
		c = handler.client()
		table = self.atspiParentNode
		try:
			columns = _columns(table)
			if not columns:
				return super().name
			row, _column = c.cellPosition(self.node)
			texts = {}
			for header, column in columns.items():
				cell = c.cellAt(table, row, column)
				texts[header] = c.name(cell) if cell is not None else ""
		except NodeGone:
			return ""
		return rowText(texts)

	def _get_states(self):
		states = super().states
		# The row the cursor is on is the selection; Evolution never says so.
		states.discard(State.SELECTABLE)
		return states


PREFERENCES_TITLE = "Evolution Preferences"
#: Controls looked through for the first one of a page; a page has a few dozen.
_PAGE_SEARCH_LIMIT = 400
#: Containers that take the keyboard in GTK but are no control to land on.
_CONTAINER_ROLES = frozenset({"scroll pane", "viewport", "panel", "filler", "scroll bar"})


def _firstFocusable(c, node: Node) -> Node | None:
	"""The first control in node, depth first, that takes the keyboard."""
	seen = 0
	stack = [node]
	while stack and seen < _PAGE_SEARCH_LIMIT:
		current = stack.pop()
		seen += 1
		states = c.states(current)
		if "showing" not in states:
			continue
		if (
			current is not node
			and {"focusable", "sensitive"} <= states
			and c.role(current) not in _CONTAINER_ROLES
		):
			return current
		children = atspiObjects.childNodes(current, states)
		stack.extend(reversed(children))
	return None


class PreferencesSection(atspiObjects.AtSpi):
	"""A section in the list on the left of Evolution's Preferences window."""

	def _pageNode(self) -> Node | None:
		# list item -> list box -> viewport -> scroll pane; the page is the scroll pane's sibling.
		c = handler.client()
		node = self.node
		for _ in range(3):
			node = c.parent(node)
			if node is None:
				return None
		scrollPane = c.parent(node) if c.role(node) != "scroll pane" else node
		if scrollPane is None:
			return None
		container = c.parent(scrollPane)
		if container is None:
			return None
		for child in atspiObjects.childNodes(container):
			if child != scrollPane:
				return child
		return None

	def script_toPage(self, gesture):
		c = handler.client()
		try:
			page = self._pageNode()
			target = _firstFocusable(c, page) if page is not None else None
			if target is not None and c.grabFocus(target):
				return
		except NodeGone:
			pass
		gesture.send()


def _isPreferencesSection(obj) -> bool:
	if obj.role != Role.LISTITEM or getattr(obj, "atspiParentRole", None) != "list box":
		return False
	node = getattr(obj, "node", None)
	if node is None or not _isEvolution(node):
		return False
	c = handler.client()
	try:
		window = c.topLevel(node)
		return window is not None and c.name(window) == PREFERENCES_TITLE
	except NodeGone:
		return False


#: Evolution's message list beside each canvas or panel the focus was found on, by that node's key.
_listNear: dict[object, Node | None] = {}
#: Levels looked up from the focus, and down from each, for the message list; the canvas around it
#: is five up and three down from it.
_NEAR_UP = 6
_NEAR_DOWN = 4
_NEAR_WIDTH = 6


def _messageListNear(node: Node) -> Node | None:
	"""Evolution's message list close to node, which is the canvas or panel around it."""
	if node.key in _listNear:
		return _listNear[node.key]
	c = handler.client()
	found = None
	ancestor = node
	try:
		for _ in range(_NEAR_UP):
			frontier = [ancestor]
			for _depth in range(_NEAR_DOWN):
				following = []
				for candidate in frontier:
					if isEvolutionList(candidate):
						found = candidate
						break
					following.extend(atspiObjects.childNodes(candidate, limit=_NEAR_WIDTH))
				if found is not None:
					break
				frontier = following
			if found is not None:
				break
			ancestor = c.parent(ancestor)
			if ancestor is None:
				break
	except NodeGone:
		return None
	if len(_listNear) >= _CACHE_LIMIT:
		_listNear.clear()
	_listNear[node.key] = found
	return found


def _cursorRowIn(found: Node) -> Node:
	"""For a focus on the canvas or panel around Evolution's message list, which is what has the
	keyboard as its window comes back, the selected message's row; otherwise found itself."""
	c = handler.client()
	try:
		if c.role(found) not in ("layered pane", "panel"):
			return found
		table = _messageListNear(found)
		if table is None:
			log.debug(f"evolutionFixes: no message list near {found}")
			return found
		rows = call(table, Atspi.Table.get_selected_rows) or []
		if not rows:
			log.debug(f"evolutionFixes: no message selected in {table}")
			return found
		cell = c.cellAt(table, rows[0], 0)
		return cell or found
	except NodeGone:
		return found


#: The focus last found in each Evolution window, by the window's node key.
_lastFocusIn: dict[object, Node] = {}


def _wrapFocusIn(original):
	def _focusIn(window):
		# On Alt+Tab back, Linda searches the whole window for the focused object, and in Evolution that
		# walks the message list's tens of thousands of rows (250 ms and more). The focus is usually
		# where it was, which one question confirms.
		if not _isEvolution(window):
			return original(window)
		c = handler.client()
		known = _lastFocusIn.get(window.key)
		if known is not None:
			try:
				if "focused" in c.states(known):
					return _cursorRowIn(handler.activeDescendant(known) or known)
			except NodeGone:
				pass
		try:
			if "active" not in c.states(window):
				# Nothing in a window that is not active has the focus yet: asked as a message window
				# closes, before its main window is active again, the search found nothing and cost
				# hundreds of milliseconds. The window's activation follows and asks again.
				return None
		except NodeGone:
			return None
		found = original(window)
		if found is not None:
			# The object that holds the focused state, not the row inside it, is what is asked next time.
			holder = found
			try:
				for _ in range(4):
					if "focused" in c.states(holder):
						break
					holder = c.parent(holder)
					if holder is None:
						break
				else:
					holder = None
			except NodeGone:
				holder = None
			if holder is not None:
				if len(_lastFocusIn) >= _CACHE_LIMIT:
					_lastFocusIn.clear()
				_lastFocusIn[window.key] = holder
			return _cursorRowIn(found)
		return found

	return _focusIn


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		self._originals = []
		for module, name, wrap in (
			(handler, "_focusCandidate", _wrapFocusCandidate),
			(atspiObjects, "_gtkRowTableColumns", _wrapRowTableColumns),
			(atspiClient.Client, "cellPosition", _wrapCellPosition),
			(handler, "_focusIn", _wrapFocusIn),
		):
			try:
				original = _patch(module, name, wrap)
				if original is not None:
					self._originals.append((module, name, original))
			except Exception:
				log.error(f"evolutionFixes: could not patch {name}", exc_info=True)

	#: Linda keeps from the application only the keys a global plugin binds, so Tab is bound here, and
	#: only while a Preferences section has the focus: bound everywhere, every Tab would wait on NVDA.
	_SECTION_GESTURES = {"kb:tab": "sectionTab", "kb:shift+tab": "sectionTab"}

	def event_gainFocus(self, obj, nextHandler):
		inSection = isinstance(obj, PreferencesSection)
		if inSection != bool(self._gestureMap):
			if inSection:
				self.bindGestures(self._SECTION_GESTURES)
			else:
				self.clearGestureBindings()
		nextHandler()

	def script_sectionTab(self, gesture):
		focus = api.getFocusObject()
		if isinstance(focus, PreferencesSection):
			focus.script_toPage(gesture)
		else:
			gesture.send()

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		if atspiObjects.AtSpi in clsList and _isPreferencesSection(obj):
			clsList.insert(0, PreferencesSection)
			return
		if atspiObjects.TableRowItem in clsList:
			table = getattr(obj, "atspiParentNode", None)
			if table is not None and isEvolutionList(table):
				clsList.insert(0, EvolutionRow)

	def terminate(self):
		for module, name, original in self._originals:
			setattr(module, name, original)
		super().terminate()
