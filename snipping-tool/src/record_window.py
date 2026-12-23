"""Records like gst-launch-1.0, but cuts the picture to the window in it.

GNOME sends a single window inside a picture the size of the screen. Everything around it is clear except its soft shadow.
The cut is made on the first picture with something in it, because a window that isn't changing may not send another.
"""
import os
import signal
import sys
import time


def edges(line):
    """The first and last edge on one line of the picture, given how solid each pixel is.

    An edge is a sudden change, which also holds for black and see-through windows. Outside the picture counts as clear.
    """
    line = b'\0' + line + b'\0'

    def change(i):
        return abs(line[i] - line[i - 1])
    start, end = len(line) - len(line.lstrip(b'\0')), len(line.rstrip(b'\0'))
    found = [i for i in (next((i for i in way if change(i) >= 20), None)
                         for way in (range(start, end + 1), range(end, start - 1, -1))) if i]
    if len(found) < 2:
        return None
    # Many windows have a thin outline in their shadow. The edge beside it stands out more.
    first = max(range(found[0], min(found[0] + 4, len(line))), key=change)
    last = max(range(max(found[1] - 3, 1), found[1] + 1), key=change)
    return first - 1, last - 1


def window_area(picture, width, height):
    """How much to cut off the left, top, right and bottom of a BGRA picture, or None without a window in it."""
    row = len(picture) // height
    across = [e for y in range(0, height, 8) if (e := edges(picture[y * row + 3:y * row + width * 4:4]))]
    down = [e for x in range(0, width, 8) if (e := edges(picture[x * 4 + 3:height * row:row]))]
    if not across or not down:
        return None
    (left, right), (top, bottom) = ((min(e[0] for e in side), max(e[1] for e in side)) for side in (across, down))
    right, bottom = right - (right - left) % 2, bottom - (bottom - top) % 2  # video sizes are even
    if min(right - left, bottom - top) < 32:
        return None
    return left, top, width - right, height - bottom


def main(pipeline):
    try:
        import gi
        gi.require_version('Gst', '1.0')
        from gi.repository import GLib, Gst
    except (ImportError, ValueError):
        os.execvp('gst-launch-1.0', ['gst-launch-1.0', '-e', '-q', *pipeline])  # the whole picture
    Gst.init(None)
    recorder = Gst.parse_launchv(pipeline)
    crop, loop = recorder.get_by_name('window'), GLib.MainLoop()
    deadline, failed = None, False

    def picture_ready(pad, info):
        nonlocal deadline
        size, picture = pad.get_current_caps().get_structure(0), info.get_buffer()
        area = window_area(picture.extract_dup(0, picture.get_size()), size.get_value('width'), size.get_value('height'))
        deadline = deadline or time.monotonic() + 2.5
        if not area and time.monotonic() < deadline:
            return Gst.PadProbeReturn.DROP  # the first pictures can still be empty
        for side, cut in zip(('left', 'top', 'right', 'bottom'), area or ()):
            crop.set_property(side, cut)
        return Gst.PadProbeReturn.REMOVE

    def message(_bus, message):
        nonlocal failed
        if message.type == Gst.MessageType.ERROR:
            print(*message.parse_error(), file=sys.stderr)
            failed = True
        if message.type in (Gst.MessageType.ERROR, Gst.MessageType.EOS):
            loop.quit()

    crop.get_static_pad('sink').add_probe(Gst.PadProbeType.BUFFER, picture_ready)
    recorder.get_bus().add_signal_watch()
    recorder.get_bus().connect('message', message)
    GLib.unix_signal_add(GLib.PRIORITY_HIGH, signal.SIGINT, lambda: recorder.send_event(Gst.Event.new_eos()) or True)
    recorder.set_state(Gst.State.PLAYING)
    loop.run()
    recorder.set_state(Gst.State.NULL)
    return failed


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
