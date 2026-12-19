
import os
import re
import glob
import glib
import gtk
import gobject
import xdg.BaseDirectory
import fcntl
import atexit
import threading
import traceback
from .files import *
import __main__


MOUSE_BUTTON_LEFT = 1
MOUSE_BUTTON_MIDDLE = 2
MOUSE_BUTTON_RIGHT = 3

def icondir2size(path):
	match = re.findall(r'/([0-9]+)x[0-9]+', path)
	if not match: return -1
	return match[0]

def find_icon_file(iconname, preferred_size_px):
	dirs = []
	for categ in gtk.settings_get_default().props.gtk_icon_theme_name, 'hicolor', 'locolor', 'gnome':
		directory = os.path.join('/usr/share/icons', categ)
		small = []
		for icondir in sorted(glob.glob(directory+'/*x*/*/'), key = icondir2size):
			if icondir2size(icondir) < preferred_size_px:
				small.insert(0, icondir)
			else:
				dirs.append(icondir)
		for icondir in glob.glob(directory+'/scalable/*/'):
			dirs.append(icondir)
		dirs.extend(small)
	dirs.append('/usr/share/pixmaps/')
	
	for icondir in dirs:
		iconpath_test = None
		for ext in 'png', 'xpm', 'svg':
			if iconname.find(os.path.extsep) != -1:
				iconpath_test = os.path.join(icondir, iconname)
			else:
				iconpath_test = os.path.join(icondir, iconname) + os.path.extsep + ext
			if os.path.exists(iconpath_test):
				return iconpath_test
			if iconname.find(os.path.extsep) != -1:
				break

def get_pixbuf_from_file_at_size(filepath, width_px, height_px):
	pixbuf = gtk.gdk.pixbuf_new_from_file(filepath)
	w = pixbuf.get_width()
	h = pixbuf.get_height()
	if width_px != w or height_px != h:
		scale = min(float(width_px)/w, float(height_px)/h)
		resized_w = int(w * scale)
		resized_h = int(h * scale)
		pixbuf = pixbuf.scale_simple(resized_w, resized_h, gtk.gdk.INTERP_HYPER)
	return pixbuf

def configured_object(obj, configsteps):
	for step in configsteps:
		if callable(step):
			step(obj)
		else:
			methodname, args = step[:]
			method = getattr(obj, methodname)
			method(*args)
	return obj


class Label(gtk.Label):
	def __init__(self, *pargs, **kwargs):
		gtk_kwargs = {}
		if 'str' in kwargs: gtk_kwargs['str'] = kwargs['str']
		super(Label, self).__init__(*pargs, **gtk_kwargs)
		if 'markup' in kwargs:
			self.set_markup(kwargs['markup'])
			self.set_use_markup(True)
		self.set_alignment(0, 0)

class Image(gtk.Image):
	def __init__(self, *pargs, **kwargs):
		super(Image, self).__init__(*pargs, **kwargs)
		self._icon_size = None
	@property
	def icon_size(self):
		return self._icon_size
	@icon_size.setter
	def icon_size(self, new):
		self._icon_size = new  # TODO resize already loaded icon
	@property
	def icon(self):
		return self._icon
	@icon.setter
	def icon(self, icon):
		if isinstance(icon, tuple):
			icon, self._icon_size = icon[:]
		
		if icon.find(os.path.sep)>=0 and os.path.isfile(icon):
			if self._icon_size is not None:
				width_px, height_px = gtk.icon_size_lookup(self._icon_size)
				pixbuf = get_pixbuf_from_file_at_size(icon, width_px, height_px)
				self.set_from_pixbuf(pixbuf)
			else:
				self.set_from_file(icon)
		elif icon in gtk.stock_list_ids():
			self.set_from_stock(icon, self._icon_size)
		elif gtk.icon_theme_get_default().lookup_icon(icon, self._icon_size, 0) is not None:
			self.set_from_icon_name(icon, self._icon_size)
		else:
			width_px, height_px = gtk.icon_size_lookup(self._icon_size)
			iconfile = find_icon_file(icon, width_px)
			if iconfile is not None:
				pixbuf = get_pixbuf_from_file_at_size(iconfile, width_px, height_px)
				self.set_from_pixbuf(pixbuf)
				self._icon_file = iconfile
		self._icon = icon
		return self

class GSignalHandlerManager(object):
	def __init__(self, parent):
		self.parent = parent
		self.handlers = []
	def connect_once(self, signalname, handler, *handler_args):
		return self._connect({
			'signal': signalname,
			'repeat': False,
			'handler': handler,
			'args': handler_args,
		})
	def connect_after_once(self, signalname, handler, *handler_args):
		return self._connect({
			'signal': signalname,
			'after': True,
			'repeat': False,
			'handler': handler,
			'args': handler_args,
		})
	def connect(self, signalname, handler, *handler_args):
		return self._connect({
			'signal': signalname,
			'repeat': True,
			'handler': handler,
			'args': handler_args,
		})
	def connect_after(self, signalname, handler, *handler_args):
		return self._connect({
			'signal': signalname,
			'after': True,
			'repeat': True,
			'handler': handler,
			'args': handler_args,
		})
	def _connect(self, cb_data):
		method = 'connect'
		if cb_data.get('after'): method = 'connect_after'
		cb_data['id'] = getattr(self.parent, method)(cb_data['signal'], self._handler, cb_data)
		self.handlers.append(cb_data)
		return cb_data['id']
	def _disconnect(self, cb_data):
		self.parent.disconnect(cb_data['id'])
		self.handlers.remove(cb_data)
	def _handler(self, *gobject_args):
		cb_data = gobject_args[-1]
		signal_args = gobject_args[0:-1]
		if not cb_data['repeat']:
			self._disconnect(cb_data)
		return cb_data['handler'](*signal_args+cb_data['args'])

class Window(gtk.Window):
	__gsignals__ =  {
		'user-resize': (gobject.SIGNAL_RUN_LAST, gobject.TYPE_BOOLEAN, (int, int)),
		'user-move': (gobject.SIGNAL_RUN_LAST, gobject.TYPE_BOOLEAN, (int, int)),
	}

	def __init__(self, opt):
		self._programmatic_resize = (None, None)
		self._programmatic_move = (None, None)
		self._default_position = (None, None)
		self._last_config = {'size': (None, None), 'position': (None, None)}

		super(Window, self).__init__(*opt.get('gtk-args', []))
		if opt.get('default-size'):
			self.set_default_size(*opt.get('default-size'))
		
		self.gsignalhandlermanager = GSignalHandlerManager(self)
		self.gsignalhandlermanager.connect('configure-event', self._on_configure_event)
		self.gsignalhandlermanager.connect('map-event', self._on_map_event)
		self.gsignalhandlermanager.connect_once('map-event', self._on_first_map_event)

		self.property_persistor = PropertyPersistor(self, opt.get('name', self.get_name()), [], appname=opt.get('appname'))
	
	def _on_map_event(self, widget, event):
		if self._default_position[0] is not None:
			self.move(*self._default_position)

	def _on_first_map_event(self, widget, event):
		self.property_persistor.add_properties([
			( 'geometry', 'user-resize', lambda wdg, width, height: [width, height], lambda wdg, value: wdg.set_window_size(*value) ),
			( 'position', 'user-move',   lambda wdg, pos_x, pos_y: [pos_x, pos_y],   lambda wdg, value: wdg.set_window_position(*value) ),
		])
		self.property_persistor.apply_saved_properties()

	def _on_configure_event(self, widget, event):
		if self.get_mapped():
			width, height = event.width, event.height
			if (width, height) != self._programmatic_resize and self._last_config['size'][0] is not None and (width, height) != self._last_config['size']:
				self.emit('user-resize', width, height)
			if self._last_config['position'][0] is not None and (event.x, event.y) != self._last_config['position']:
				#pos_x, pos_y = event.x, event.y  # this accounts for WM decorations too, but Window.move() does not.
				pos_x, pos_y = self.get_position()[:]
				if (pos_x, pos_y) != self._programmatic_move:
					self.emit('user-move', pos_x, pos_y)
		self._last_config = {
			'size': (event.width, event.height),
			'position': (event.x, event.y),
		}
	
	def set_window_size(self, width, height):
		if self.get_mapped():
			self.resize(width, height)
		else:
			self.set_default_size(width, height)
	
	def resize(self, width, height):
		self._programmatic_resize = (width, height)
		super(Window, self).resize(width, height)
	
	def set_window_position(self, pos_x, pos_y):
		if self.get_mapped():
			self.move(pos_x, pos_y)
		else:
			self.set_default_position(pos_x, pos_y)

	def move(self, pos_x, pos_y, is_programmatic=True):
		if is_programmatic:
			self._programmatic_move = (pos_x, pos_y)
		super(Window, self).move(pos_x, pos_y)

	def set_default_position(self, pos_x, pos_y):
		assert isinstance(pos_x, int)
		assert isinstance(pos_y, int)
		self._default_position = (pos_x, pos_y)

	@property
	def title(self):
		self.get_title()
	
	@title.setter
	def title(self, title):
		self.set_title(title)
	
	def set_icon_from_any(self, icon):
		if icon is None:
			self.set_icon(None)
		else:
			icon_size = gtk.icon_size_lookup(gtk.ICON_SIZE_LARGE_TOOLBAR)[0]
			iconfile = find_icon_file(icon, icon_size)
			if iconfile is None:
				self.set_icon(None)
			else:
				self.set_icon(gtk.gdk.pixbuf_new_from_file(iconfile))

class Scrollable(gtk.ScrolledWindow):
	def __init__(self, child = None):
		super(Scrollable, self).__init__()
		self.set_policy(gtk.POLICY_AUTOMATIC, gtk.POLICY_AUTOMATIC)
		if child is not None:
			if gobject.signal_lookup('set-scroll-adjustments', type(child)):
				self.add(child)
			else:
				self.add_with_viewport(child)
	def get_scrollable_window_size_request(self):
		child = self.get_child()
		child_w, child_h = child.size_request()
		vsb_w = self.get_vscrollbar().size_request()[0]        # width of the vertical scrollbar
		hsb_h = self.get_hscrollbar().size_request()[1]        # height of the horizontal scrollbar
		spacing = self.style_get_property('scrollbar-spacing')
		if spacing < 0:  # -1 means "use the built-in default"
			spacing = 3  # DEFAULT_SCROLLBAR_SPACING constant inside gtkscrolledwindow.c
		extra_w = vsb_w + spacing
		extra_h = hsb_h + spacing
		return child_w+extra_w, child_h+extra_h

class TreeViewSpacerColumn(gtk.TreeViewColumn):
	"""
	An empty column to be appended after the other columns of a TreeView, which then can keep their widths: it takes
	the free width of the view, and requests only 1 pixel, so it never makes the view scroll horizontally.
	It does not expand, since GtkTreeView gives the free width to the last column if none of the columns expands.
	(With an expanding column, GTK 2.x gives a negative width, at the next relayout, to a resizable column which the
	user dragged to its minimum width.)
	"""
	def __init__(self):
		super(TreeViewSpacerColumn, self).__init__()
		self.set_resizable(False)
		self.set_sizing(gtk.TREE_VIEW_COLUMN_FIXED)
		self.set_fixed_width(1)

class DeactivatedPropertyPersistorContext(object):
	def __init__(self, property_persistor):
		self.property_persistor = property_persistor
		self._suspend_counter = 0
		self._lock = threading.Lock()
	def __enter__(self):
		with self._lock:
			if self._suspend_counter == 0:
				self.original_active = self.property_persistor.active
			self._suspend_counter += 1
			self.property_persistor.active = False
		return self
	def __exit__(self, exc_type, exc_value, traceback):
		with self._lock:
			self._suspend_counter -= 1
			if self._suspend_counter <= 0:
				self.property_persistor.active = self.original_active
		return False

# Persistors holding changes which are not written to disk yet.
_persistors_with_pending_writes = set()

def _flush_pending_property_writes():
	for persistor in list(_persistors_with_pending_writes):
		try:
			persistor.flush()
		except Exception:
			traceback.print_exc()

# the changes of the last moments before exit are not lost
atexit.register(_flush_pending_property_writes)

class PropertyPersistor(object):
	def __init__(self, obj, obj_name, property_descriptors, appname=None, write_delay=1.0):
		"""
		appname: the properties are saved under this application name. Defaults to the APPNAME global variable
			of the main program, if there is one.
		write_delay: seconds to wait with writing to disk after the last change, so that a burst of changes
			(eg. the user dragging a window) is written only once. No waiting if it is not positive.
		"""
		if appname is None:
			appname = getattr(__main__, 'APPNAME', None)
		assert isinstance(appname, basestring) and appname, "Pass appname, or set APPNAME global variable."
		self.obj = obj
		self.obj_name = obj_name
		self.appname = appname
		self.write_delay = write_delay
		self._pending = {}
		self._write_timer = None
		self._filepath = os.path.join(xdg.BaseDirectory.save_config_path(appname), 'auto-properties.ini')
		self._inifile = None
		self.triggers = {}
		self.applicators = {}
		self.active = True
		self.Deactivated = DeactivatedPropertyPersistorContext(self)
		self.currently_applicating = False
		self.add_properties(property_descriptors)
	
	def activate(self):
		self.active = True

	def deactivate(self):
		self.active = False

	def add_properties(self, property_descriptors):
		for prop_name, trigger_signal, getter, applicator in property_descriptors:
			if trigger_signal not in self.triggers:
				self.triggers[trigger_signal] = []
				self.obj.connect(trigger_signal, self.on_trigger, trigger_signal)
			self.triggers[trigger_signal].append((prop_name, getter))
			if applicator is not None:
				self.applicators[prop_name] = applicator
	
	def on_trigger(self, widget, *cb_args):
		if not self.active: return
		if self.currently_applicating: return
		signal_args = cb_args[0:-1]
		trigger_signal = cb_args[-1]
		changed_props = {}
		for prop_name, getter in self.triggers[trigger_signal]:
			value = getter(widget, *signal_args)
			changed_props[prop_name] = value
		self.persist_later(changed_props)

	def persist_later(self, properties):
		"""
		Save the properties when `write_delay` seconds passed since the last call, with all the properties given
		meanwhile. Until then, self.props already reflects them.
		"""
		self.props.update(properties)
		if self.write_delay <= 0:
			self.persist(properties)
			return
		self._pending.update(properties)
		if self._write_timer is not None:
			glib.source_remove(self._write_timer)
		self._write_timer = glib.timeout_add(int(self.write_delay * 1000), self._on_write_timer)
		_persistors_with_pending_writes.add(self)

	def flush(self):
		"""Write the pending properties now."""
		if self._write_timer is not None:
			glib.source_remove(self._write_timer)
			self._write_timer = None
		_persistors_with_pending_writes.discard(self)
		pending, self._pending = self._pending, {}
		if pending:
			self.persist(pending)

	def _on_write_timer(self):
		self._write_timer = None
		self.flush()
		return False  # not to repeat
	
	def persist(self, properties):
		dirpath = os.path.dirname(self._filepath)
		if not os.path.exists(dirpath):
			os.makedirs(dirpath)
		
		with openfile(self._filepath, os.O_RDWR | os.O_CREAT, 'r+') as fh:
			fcntl.flock(fh, fcntl.LOCK_EX)
			self._inifile = IniFile(fh)
			before = str(self._inifile)
			self._inifile[self.obj_name].update(properties)
			after = str(self._inifile)
			
			if before != after:
				try:
					fh.seek(0)
					fh.write(str(self._inifile))
					fh.truncate()
				except:
					traceback.print_exc()
	
	def load_inifile(self):
		self._inifile = IniFile(self._filepath)
	
	@property
	def props(self):
		if self._inifile is None: self.load_inifile()
		return self._inifile[self.obj_name]
		# TODO combine ini files with less specific appname to fall back to the app's base instance properties if this app instance does not have a certain prop
	
	def apply_saved_properties(self):
		self.currently_applicating = True
		for prop_name, value in self.props.iteritems():
			if prop_name in self.applicators:
				try:
					self.applicators[prop_name](self.obj, value)
				except:
					traceback.print_exc()
		self.currently_applicating = False

def widget_coordinates(widget, corner):
	assert isinstance(corner, gtk.CornerType)
	X, Y = widget.window.get_origin()
	x, y, w, h = widget.get_allocation()
	if corner == gtk.CORNER_TOP_LEFT:
		return (X + x, Y + y)
	elif corner == gtk.CORNER_TOP_RIGHT:
		return (X + x + w, Y + y)
	elif corner == gtk.CORNER_BOTTOM_LEFT:
		return (X + x, Y + y + h)
	elif corner == gtk.CORNER_BOTTOM_RIGHT:
		return (X + x + w, Y + y + h)

def move_within_screen(window, x, y, visible_px=100):
	"""Window.move(), but not out of the screen, which may be smaller than when the position was saved."""
	screen = window.get_screen()
	window.move(max(0, min(int(x), screen.get_width() - visible_px)), max(0, min(int(y), screen.get_height() - visible_px)))
