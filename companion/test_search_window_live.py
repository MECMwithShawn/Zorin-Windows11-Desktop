"""The real Search window, index and engine together, with a disposable home folder."""

if __name__ != '__main__':
    import unittest
    raise unittest.SkipTest('Run this GUI integration fixture directly.')

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

FOLDERS = ('Desktop','Documents','Downloads','Pictures','Music','Videos')
if '--private' not in sys.argv:
    with tempfile.TemporaryDirectory() as private:
        home=Path(private)/'home'
        for name in FOLDERS:(home/name).mkdir(parents=True)
        (home/'.config').mkdir()
        (home/'.config/user-dirs.dirs').write_text(''.join(f'XDG_{key}_DIR="$HOME/{name}"\n' for key,name in zip(
            ('DESKTOP','DOCUMENTS','DOWNLOAD','PICTURES','MUSIC','VIDEOS'),FOLDERS)))
        env={k:v for k,v in os.environ.items() if not k.startswith(('XDG_','WAYLAND','ZORIN11','DBUS'))}
        env.update(HOME=str(home),GDK_BACKEND='x11',GTK_USE_PORTAL='0',GSETTINGS_BACKEND='memory',ZORIN11_APP_ID='local.zorin11.SearchTest',
                   XDG_RUNTIME_DIR=private,XDG_CURRENT_DESKTOP='',NO_AT_BRIDGE='1')
        raise SystemExit(subprocess.run(['xvfb-run','-a','-s','-screen 0 1400x900x24','dbus-run-session','--','/usr/bin/python3',__file__,'--private',*sys.argv[1:]],
            env=env,timeout=85).returncode)

import cairo
import zipfile
from PIL import Image
import app
import accessible_appearance
from gi.repository import GLib

output=Path(sys.argv[sys.argv.index('--output')+1]) if '--output' in sys.argv else None
if output:output.mkdir(parents=True,exist_ok=True)
home=Path.home()
def pdf(path,*lines):
    surface=cairo.PDFSurface(str(path),420,560);context=cairo.Context(surface)
    context.set_source_rgb(1,1,1);context.paint();context.set_source_rgb(.1,.1,.15);context.set_font_size(20)
    for i,line in enumerate(lines):context.move_to(40,60+30*i);context.show_text(line)
    surface.finish()
pdf(home/'Documents/Alex Resume 2026.pdf','Alex Example','Network engineer','Azure and Intune')
pdf(home/'Downloads/scan0042.pdf','Quarterly invoice','Zebra Supplies')
with zipfile.ZipFile(home/'Documents/Alex Resume draft.docx','w') as archive:
    archive.writestr('word/document.xml','<w:document><w:t>Draft resume for Alex</w:t></w:document>')
(home/'Documents/resume notes.txt').write_text('Things to add')
for i,colour in enumerate(['#d9534f','#5b9bd5','#70ad47','#ffc000','#8064a2','#4bacc6','#e07b39','#44546a']):
    Image.new('RGB',(640,420),colour).save(home/f'Pictures/Beach day {i+1}.jpg')
(home/'Projects/site').mkdir(parents=True);(home/'Projects/site/package.json').write_text('{}')
for i in range(40):(home/f'Projects/site/resume-{i}.js').touch()
(home/'.secret').mkdir();(home/'.secret/hidden resume.pdf').touch()
subprocess.run(['/usr/bin/python3',str(app.BASE/'file_index.py')],check=True)

if '--glass' in sys.argv:  # Preview the GNOME finish on a display without GNOME Shell.
    original=accessible_appearance.configure_web
    def configure(window,manager):
        original(window,manager)
        from gi.repository import WebKit2
        manager.add_style_sheet(WebKit2.UserStyleSheet((app.BASE/'midnight/desktop.css').read_text(),WebKit2.UserContentInjectedFrames.TOP_FRAME,
            WebKit2.UserStyleLevel.USER,None,None))
    accessible_appearance.configure_web=configure
hub=app.Hub();failures=[];opened=[]

def main(task):
    done=threading.Event();value=[]
    def run():
        try:value.append(task())
        except Exception as error:value.append(error)
        done.set();return False
    GLib.idle_add(run);assert done.wait(10),'The desktop stopped responding'
    if isinstance(value[0],Exception):raise value[0]
    return value[0]
def js(code):
    done=threading.Event();result=[]
    def evaluated(view,res,*_):
        try:result.append(json.loads(view.evaluate_javascript_finish(res).to_string()))
        except Exception as error:result.append(error)
        done.set()
    main(lambda:hub.search.web.evaluate_javascript('JSON.stringify(('+code+')??null)',-1,None,None,None,evaluated,None))
    assert done.wait(8),'WebKit evaluation timed out'
    if isinstance(result[0],Exception):raise result[0]
    return result[0]
def until(check,what,seconds=12):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        value=check()
        if value:return value
        time.sleep(.05)
    raise AssertionError('Timed out: '+what+' '+json.dumps(js('document.body.innerText.slice(0,900)')))
def type_text(text):
    js('(()=>{const i=document.querySelector(".search-window input");Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,"value").set.call(i,'+json.dumps(text)+');i.dispatchEvent(new Event("input",{bubbles:true}));return 1})()')
    until(lambda:js('(()=>{const m=document.querySelector(".search-window");return m.dataset.query==='+json.dumps(text.strip())+'&&m.dataset.searching==="false"})()'),'results for '+text)
def names():return js('[...document.querySelectorAll(".search-row strong")].map(e=>e.textContent)')
def click(selector,text):
    assert js('(()=>{const b=[...document.querySelectorAll('+json.dumps(selector)+')].find(b=>b.textContent.trim()==='+json.dumps(text)+');b?.click();return !!b})()'),text
def key(name,**extra):js('(()=>{document.activeElement.dispatchEvent(new KeyboardEvent("keydown",'+json.dumps(dict(key=name,bubbles=True,cancelable=True,**extra))+'));return 1})()')
def capture(name):
    if output:time.sleep(.5);subprocess.run(['ffmpeg','-v','error','-y','-f','x11grab','-video_size','1400x900','-i',os.environ['DISPLAY'],'-frames:v','1',str(output/(name+'.png'))],check=True)

def test():
    try:
        end=time.monotonic()+15
        while not main(lambda:bool(getattr(hub,'search',None) and hub.search.ready)):
            assert time.monotonic()<end,'Search did not load';time.sleep(.1)
        # Recent apps are there before the first answer. They must not stop the window from appearing.
        recent=main(lambda:[i for i in hub.apps][:3]);assert recent
        main(lambda:hub.store.state.__setitem__('recent',recent));main(lambda:hub.toggle_search());assert main(lambda:hub.search.get_visible() and not hub.start.get_visible())
        until(lambda:len(names())>=8+len(recent),'recent apps and files');assert 'Recent apps' in js('document.body.innerText');capture('home')
        type_text('resume + pdf');assert names()==['Alex Resume 2026.pdf'],names()
        assert 'PDF' in js('document.querySelector(".search-notes").innerText')
        until(lambda:js('!!document.querySelector(".preview-content img")'),'the PDF preview')
        until(lambda:js('[...document.querySelectorAll(".photo-thumbnail")].some(i=>i.complete&&i.naturalWidth>0)'),'a PDF thumbnail');capture('resume-pdf')
        type_text('resume');found=names()
        assert set(found[:3])=={'Alex Resume 2026.pdf','Alex Resume draft.docx','resume notes.txt'},found
        assert 'hidden resume.pdf' not in found and len(found)>30
        click('.search-types button','DOCX');until(lambda:names()==['Alex Resume draft.docx'],'the DOCX filter');capture('resume-docx')
        click('.search-types button','DOCX');until(lambda:len(names())>30,'the filter to clear')
        type_text('resmue');assert all('resume' in n.lower() for n in names()[:3]);assert 'Showing results for resume' in js('document.querySelector(".search-notes").innerText')
        type_text('zebra invoice');assert names()==['scan0042.pdf'],names();assert 'Found inside the file' in js('document.querySelector(".search-row").innerText')
        type_text('volume');assert 'Sound' in ' '.join(names())
        type_text('');click('.search-tabs button','Photos');until(lambda:len(names())==8,'photos')
        until(lambda:js('[...document.querySelectorAll(".grid .photo-thumbnail")].filter(i=>i.complete&&i.naturalWidth>0).length')==8,'photo thumbnails');capture('photos')
        key('ArrowRight');assert js('document.querySelector("[aria-selected=true]").id')=='search-item-1'
        # A file saved while Search is open appears without retyping.
        click('.search-tabs button','All');type_text('orchid');assert names()==[]
        (home/'Downloads/Orchid plan.md').write_text('new');main(lambda:(setattr(hub,'indexed_at',-60),hub.refresh_index()))
        until(lambda:names()==['Orchid plan.md'],'the new file')
        (home/'Downloads/Orchid plan.md').unlink();type_text('orchid ');type_text('orchid p');assert names()==[],names()
        type_text('resume notes');main(lambda:setattr(hub,'open_explorer',opened.append));key('Enter',ctrlKey=True)
        until(lambda:opened==[str(home/'Documents')],'the file location');assert not main(lambda:hub.search.get_visible())
        main(lambda:hub.toggle_search());until(lambda:js('document.querySelector(".search-window input").value')=='','a fresh search')
        type_text('beach');main(lambda:hub.search.send({'type':'escape'}));until(lambda:js('document.querySelector(".search-window input").value')=='','Escape to clear')
        main(lambda:hub.search.send({'type':'escape'}));until(lambda:not main(lambda:hub.search.get_visible()),'Escape to close')
        # Typing in Start uses the same engine.
        main(lambda:hub.show_start());time.sleep(.3);assert main(lambda:hub.start.get_visible() and not hub.search.get_visible())
        print('PASS: Search opens on its own, with recent apps; PDF, DOCX and photo filters, typo, document text, previews, thumbnails, new and deleted files, keyboard, Escape',flush=True)
    except Exception:
        import traceback;traceback.print_exc();failures.append(1);capture('failure')
    finally:
        GLib.idle_add(lambda:(hub.quit(),False)[1])
threading.Thread(target=test,daemon=True).start()
hub.run([sys.argv[0],'--background'])
os._exit(bool(failures))
