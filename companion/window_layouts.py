"""Monitor-relative geometry for explicitly saved whole-desktop layouts."""
import gi
gi.require_version('Gdk','3.0')
from gi.repository import Gdk
from gnome_bridge import active as is_gnome, scale


def monitors():
    display=Gdk.Display.get_default();primary=display.get_primary_monitor();rows=[]
    factor=scale() if is_gnome() else 1
    for i in range(display.get_n_monitors()):
        m=display.get_monitor(i);a=m.get_workarea()
        rows.append(dict(index=i,model=m.get_model() or '',manufacturer=m.get_manufacturer() or '',
                         primary=m==primary,area=[a.x,a.y,a.width,a.height]))
        if factor>1:rows[-1]['scale']=factor
    return rows


def encode(rect,outputs):
    def overlap(m):
        x,y,w,h=m['area'];a,b,c,d=rect
        return max(0,min(x+w,a+c)-max(x,a))*max(0,min(y+h,b+d)-max(y,b))
    monitor=max(outputs,key=overlap);x,y,w,h=monitor['area'];a,b,c,d=rect
    return dict(monitor=monitor,rect=[(a-x)/w,(b-y)/h,c/w,d/h])


def repair(members,outputs):
    """Correct a layout that an older version saved on a 200% display.

    It kept windows in screen pixels, but displays in GTK's units of two pixels. Such a layout has
    no scale, belongs to a display as it is now, and has windows that reach past the display's edge."""
    factor=outputs[0].get('scale',1);areas=[m['area'] for m in outputs]
    if factor==1 or any('scale' in r['monitor'] or r['monitor']['area'] not in areas for r in members):return members
    if not any(a+c>1.01 or b+d>1.01 for a,b,c,d in (r['rect'] for r in members)):return members
    def corrected(member):
        x,y,w,h=member['monitor']['area'];a,b,c,d=member['rect']
        return {**member,**encode([v/factor for v in (x+a*w,y+b*h,c*w,d*h)],outputs)}
    return [corrected(r) for r in members]


def resolve_monitor(member,outputs):
    saved=member['monitor']
    matching=[m for m in outputs if m['model'] and (m['model'],m['manufacturer'])==(saved['model'],saved['manufacturer'])]
    monitor=next((m for m in matching if m['index']==saved['index']),matching[0] if matching else None)
    return monitor


def decode(member,outputs):
    monitor=resolve_monitor(member,outputs)
    if monitor is None:monitor=next((m for m in outputs if m['primary']),outputs[0])
    x,y,w,h=monitor['area'];a,b,c,d=member['rect']
    width=max(1,round(c*w));height=max(1,round(d*h));left=x+round(a*w);top=y+round(b*h)
    # Restored windows must fit the target work area, even when it is present.
    # Otherwise a larger external-screen frame can spill onto a laptop neighbour.
    width=min(width,w);height=min(height,h)
    left=max(x,min(left,x+w-width));top=max(y,min(top,y+h-height))
    return left,top,width,height
