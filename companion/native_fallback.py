"""Open Zorin's own app when the companion cannot start. Standard library only."""
import os
import sys
import traceback

PANELS = {'sound': 'sound', 'display': 'display', 'devices': 'bluetooth', 'background': 'background'}
PLACES = {'::computer': 'computer:///', '::trash': 'trash:///'}


def command(args):
    """The native equivalent of companion arguments, or None when there is none."""
    if '--explorer' in args:
        places = [PLACES.get(item, item) for item in args[args.index('--explorer')+1:]]
        return ['nautilus', '--new-window', *(item for item in places if not item.startswith('::'))]
    if '--settings' in args:
        page = args[args.index('--settings')+1:][:1]
        return ['gnome-control-center', *(PANELS[item] for item in page if item in PANELS)]
    return None


def run(args):
    """Replace this process with the native app. Returns only if there is none."""
    argv = command(args)
    if not argv:
        return
    environment = {key: value for key, value in os.environ.items() if key != 'GDK_BACKEND'}
    try:
        os.execvpe(argv[0], argv, environment)
    except OSError as error:
        print('Native app unavailable:', error, file=sys.stderr)


def arm(args):
    """Until disarm(), a startup error opens the native app instead of nothing."""
    def failed(kind, value, trace):
        traceback.print_exception(kind, value, trace)
        sys.stderr.flush()
        if issubclass(kind, Exception):
            run(args)
    sys.excepthook = failed


def disarm():
    sys.excepthook = sys.__excepthook__
