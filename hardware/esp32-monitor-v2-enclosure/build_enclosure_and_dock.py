"""Build the ESP32 monitor enclosure from both KiCad boards, in millimetres.

Run with FreeCADCmd (via runpy) or FreeCAD 1.1/bin/python.exe.
The adjacent KiCad projects are read-only.
To revise a prototype edit Parameters in the FCStd file, save it, then run
    python build_enclosure_and_dock.py --parameters path/to/edited.FCStd
The script is the design history. No add-ons, network access or interactive desktop are required.
Parts in FCStd/assembly STEP use desktop coordinates. Individual STEP and STL
use the local part datum. Each STL is oriented on the build plane.

Handset coordinates: X right, Y up on the display, Z towards the viewer.
Z=0 is the host PCB F.Cu surface. Dock PCB F.Cu faces the viewer too.
World +Y points away from the viewer. The screen leans backwards.
"""
import argparse
import os
from itertools import combinations
from math import cos, sin, radians
from pathlib import Path
import re
import sys
import subprocess
import FreeCAD as App
import Part
import Mesh
import MeshPart
import Import

HERE = Path(__file__).resolve().parent
NAME = "esp32-monitor-v2-enclosure"
V = App.Vector
ZAX = V(0, 0, 1)
XAX = V(1, 0, 0)

def style_component(obj):
    name=obj.Name
    colors={"FrontCase":(.16,.22,.25),"BackCover":(.24,.29,.31),
            "DockBody":(.20,.29,.33),"DockBase":(.31,.36,.38),
            "CoverGlass":(.17,.22,.25),"AMOLED":(.04,.05,.07),"ActiveDisplay":(.11,.19,.22),
            "HostPCB":(.15,.39,.26),"DockPCB":(.15,.39,.26),
            "HostJ5":(.54,.44,.24),"DockJ2":(.76,.57,.26),
            "Battery":(.59,.61,.63),"ChargeLED":(.95,.59,.16)}
    color=colors.get(name,(.62,.66,.68) if name in ("HostUSB","DockUSB","ModuleWROOM") else (.31,.34,.35))
    obj.ViewObject.ShapeColor=color
    obj.ViewObject.DisplayMode="Flat Lines"
    obj.ViewObject.LineColor=(.12,.15,.16)
    if name=="CoverGlass":
        obj.ViewObject.Transparency=60

args = argparse.ArgumentParser(description=__doc__)
args.add_argument("--parameters", type=Path)
args.add_argument("--output", type=Path, default=HERE)
args.add_argument("--appearance-only", action="store_true", help=argparse.SUPPRESS)
opt = args.parse_args()
OUT = opt.output.resolve()
OUT.mkdir(parents=True, exist_ok=True)
for sub in ("STEP", "STL"):
    (OUT / sub).mkdir(exist_ok=True)

if opt.appearance_only:
    # FreeCADCmd has no view providers. Its bundled Python can open an
    # offscreen view to save the same colors and camera as a GUI build.
    os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
    import FreeCADGui as Gui
    Gui.showMainWindow()
    Gui.getMainWindow().hide()
    styled=App.openDocument(str(OUT/(NAME+".FCStd")))
    parts=[obj for obj in styled.Objects if obj.TypeId=="Part::Feature"]
    for obj in parts:
        style_component(obj)
    Gui.activeDocument().activeView().viewAxonometric()
    Gui.activeDocument().activeView().fitAll()
    prefs=App.ParamGet("User parameter:BaseApp/Preferences/Document")
    backups=prefs.GetInt("CountBackupFiles",1)
    try:
        prefs.SetInt("CountBackupFiles",0)
        styled.recompute()
        styled.save()
        Import.export(parts,str(OUT/"STEP"/"Assembly.step"))
    finally:
        prefs.SetInt("CountBackupFiles",backups)
        App.closeDocument(styled.Name)
    sys.exit(0)

# User-adjustable dimensional master. Distances are mm; Tilt is degrees
# from vertical. Only the male spring working height and travel are provisional.
defaults = dict(GlassWidth=44.09, GlassHeight=45.39, GlassThickness=0.95,
                GlassRadius=7.95, PanelThickness=1.93, Foam=1.50,
                GlassSideFit=0.20, GlassTop=15.4, ActiveWidth=38.39,
                CellWidth=35., CellHeight=30., CellDepth=4.5, CellTilt=30.,
                FemaleHeight=2.80, SpringWorkingHeight=5.4,
                SpringCompression=0.6, MagnetBodyWidth=21.20, MagnetBodyHeight=6.86,
                StepLength=20.20, StepWidth=4.75, FaceStep=1.00, FlangeDepth=2.20,
                MagnetSpacing=14.64, ConnectorFit=.20,
                Tilt=18., ButtonClearance=0.25, CaseWidth=53., BoardSideFit=0.25)
if opt.parameters:
    prev = App.openDocument(str(opt.parameters.resolve()))
    for key in defaults:
        if key in prev.Parameters.PropertiesList:
            defaults[key] = float(getattr(prev.Parameters, key).Value)
    App.closeDocument(prev.Name)
# Offscreen GUI records durable colors and the assembly's initial camera in
# FCStd. Geometry, solid checks and tessellation are all performed by OCC.
if not App.GuiUp and "freecadcmd" not in Path(sys.executable).stem.lower():
    os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
    import FreeCADGui as Gui
    Gui.showMainWindow()
    Gui.getMainWindow().hide()
elif App.GuiUp:
    import FreeCADGui as Gui
doc = App.newDocument("MonitorAssembly")
P = doc.addObject("App::FeaturePython", "Parameters")
for key, val in defaults.items():
    P.addProperty("App::PropertyAngle" if key in ("Tilt","CellTilt") else "App::PropertyLength",
                  key, "Desktop assembly")
    setattr(P, key, val)
def dim(key):
    return getattr(P, key).Value

def box(x0, x1, y0, y1, z0, z1):
    return Part.makeBox(x1-x0, y1-y0, z1-z0, V(x0,y0,z0))
def tube(x,y,r,z0,z1):
    return Part.makeCylinder(r,z1-z0,V(x,y,z0))
def rr(cx,cy,w,h,r,z0,z1):
    """Plan-view rounded rectangle extruded normal to a PCB."""
    a = box(cx-w/2,cx+w/2,cy-h/2,cy+h/2,z0,z1)
    r = min(r,w/2-0.002,h/2-0.002)
    return a.makeFillet(r,[e for e in a.Edges if e.BoundBox.ZLength > z1-z0-0.001])
def cut(s,*tools):
    return s.cut(list(tools)).removeSplitter()
def join(s,*others):
    return s.fuse(list(others)).removeSplitter() if others else s
def prism_x(lo,hi,yz):
    pts=[V(lo,y,z) for y,z in yz]
    return Part.Face(Part.makePolygon(pts+[pts[0]])).extrude(V(hi-lo,0,0))

# Small S-expression reader, used only to read actual board geometry and pads.
def load_board(name):
    src=HERE.parent/name/(name+".kicad_pcb")
    stack=[[]]
    for m in re.finditer(r'"(?:\\.|[^"\\])*"|[()]|[^\s()]+',src.read_text(encoding="utf8")):
        t=m[0]
        if t=="(":
            entry=[]
            stack[-1].append(entry)
            stack.append(entry)
        elif t==")":
            stack.pop()
        else:
            stack[-1].append(t[1:-1] if t.startswith('"') else t)
    return stack[0][0]
def fields(a,key):
    return [i for i in a if isinstance(i,list) and i[0]==key]
def field(a,key):
    return fields(a,key)[0][1:]
def footprint_map(board):
    return {next(p[2] for p in fields(f,"property") if p[1]=="Reference"): f
            for f in fields(board,"footprint")}
def xy(a,kind="at"):
    return tuple(map(float,field(a,kind)[:2]))
def edge_bounds(board):
    pts=[xy(s,k) for s in fields(board,"gr_line") if field(s,"layer")==["Edge.Cuts"]
         for k in ("start","end")]
    xx,yy=zip(*pts)
    return min(xx),max(xx),min(yy),max(yy)
def pad_info(f,p,kind="at"):
    x,y=xy(p,kind); ox,oy=xy(f)
    angle=-radians(float((field(f,"at")+[0])[2]))
    return (ox+x*cos(angle)-y*sin(angle),oy+x*sin(angle)+y*cos(angle))
host=load_board("esp32-monitor-v2")
dock=load_board("esp32-monitor-dock")
H=footprint_map(host)
D=footprint_map(dock)
hx0,hx1,hy0,hy1=edge_bounds(host)
dx0,dx1,dy0,dy1=edge_bounds(dock)
ht=float(field(fields(host,"general")[0],"thickness")[0])
dt=float(field(fields(dock,"general")[0],"thickness")[0])
assert (hx1-hx0,hy1-hy0,ht)==(44,43.5,1.2)
cx=(hx1+hx0)/2
cy=(hy1+hy0)/2
def front(pos):
    return pos[0]-cx,cy-pos[1]
def hpos(ref):
    return front(xy(H[ref]))
jx,jy=hpos("J5")
assert "MagPogo" in H["J5"][1] and field(H["J5"],"layer")==["B.Cu"]
assert field(D["J2"],"layer")==["F.Cu"]
dock_center=xy(D["J2"])
def dp(pos):
    return jx+pos[0]-dock_center[0],jy-(pos[1]-dock_center[1])
def dpos(ref):
    return dp(xy(D[ref]))
pinlog=[]
def contact(f,n):
    p=next(p for p in fields(f,"pad") if p[1]==str(n))
    assert p[2:4]==["thru_hole","circle"] and float(field(p,"drill")[0])==0.85
    assert xy(p,"size")==(1.30,1.30) and xy(p)==((n-2.5)*2.54,0.)
    return pad_info(f,p),field(p,"net")[-1].lstrip("/")
for i in range(1,5):
    hp,hn=contact(H["J5"],5-i); qp,qn=contact(D["J2"],i)
    assert hn.replace("POGO_","")==qn
    assert max(abs(a-b) for a,b in zip(front(hp),dp(qp)))<1e-6
    pinlog.append(f"| {i} | {5-i} | {hp[0]:.2f}, {hp[1]:.2f} | {qn} / {hn} |")
assert all(len(fields(f,"pad"))==4 for f in (H["J5"],D["J2"]))

# Cover glass top edge is moved below the front optical components.
# H0216F002AMT003A V2 drawing p.5: CG 44.09 x 45.39, panel 40.29 x
# 41.09. Panel top offset 1.92; VA top/right inset 2.65; AA is 0.20
# inside VA. The active square consequently sits above the glass centre.
gw,gh=dim("GlassWidth"),dim("GlassHeight")
gt=dim("GlassTop")
gc=gt-gh/2
fit=dim("GlassSideFit")
glass_z=dim("Foam")+dim("PanelThickness")-dim("GlassThickness")
top=glass_z+dim("GlassThickness")+0.05
panel_cy=gt-1.92-41.09/2
active_cy=gt-2.85-dim("ActiveWidth")/2
w=dim("CaseWidth")
bottom=-38.6
upper=26.0
mid=(upper+bottom)/2
height=upper-bottom
seam=-5.15
lower_back=-7.55
lower_inside=lower_back+1.55
back=-12.9
inside=back+1.6
step_y=jy+4.9
female_face=-ht-dim("FemaleHeight")
spring_face=female_face
pcb_z=spring_face-dim("SpringWorkingHeight")
rear_pcb=pcb_z-dt
well_face=female_face-0.25
mw,mh=dim("MagnetBodyWidth"),dim("MagnetBodyHeight")
sw,sh=dim("StepLength"),dim("StepWidth")
gap=dim("ConnectorFit")
shoulder=female_face+dim("FaceStep")
flange_back=female_face+dim("FlangeDepth")
assert female_face < shoulder < flange_back < -ht

def obround(length,width,z0,z1,clearance=0):
    # Offset a stadium by a true radial clearance, including its end caps.
    radius=width/2+clearance
    span=(length-width)/2
    return join(box(jx-span,jx+span,jy-radius,jy+radius,z0,z1),
                tube(jx-span,jy,radius,z0,z1),tube(jx+span,jy,radius,z0,z1))

def key_relief(z0,z1):
    # Centre of the keyed long edge, towards the handset bottom. The drawing
    # does not tolerance the lug. This local recess is an assembly allowance.
    return box(jx-1.5-gap,jx+1.5+gap,jy-mh/2-gap-.6,jy-sh/2,z0,z1)

well_ymax=jy+mh/2+gap+.05
def dock_well(z0,z1):
    cavity=rr(jx,jy,mw+3.4,mh+3.3,2.2,z0,z1)
    return cavity.common(box(-w,w,bottom,well_ymax,z0-.1,z1+.1))
def perimeter(z0,z1):
    return rr(0,mid,w,height,3.4,z0,z1)
def internal(z0,z1):
    return rr(0,mid,w-3.6,height-3.6,2.15,z0,z1)
# Front bezel, underneath relief, cover-glass ledge and FPC throat.
screen=rr(0,gc,gw,gh,dim("GlassRadius"),glass_z,glass_z+dim("GlassThickness"))
panel=rr(0,panel_cy,40.29,41.09,5.5,dim("Foam"),glass_z)
# The emitting surface is a thin inlay in the panel envelope, below glass.
active=rr(0,active_cy,dim("ActiveWidth"),dim("ActiveWidth"),4.8,glass_z-.03,glass_z)
panel=cut(panel,active)
frontcase=cut(perimeter(seam,top),internal(seam-1,glass_z-0.75),
    rr(0,gc,gw+2*fit,gh+2*fit,dim("GlassRadius")+fit,glass_z,top+1),
    rr(0,panel_cy,40.29+2*fit,41.09+2*fit,5.5,0.8,top+1),
    box(-14,15,bottom+2,panel_cy-18,0.5,glass_z))
# This FPC relief stops at the glass rebate, so the visible perimeter remains.
alsx,alsy=hpos("U9")
tofx,tofy=hpos("U10")
frontcase=cut(frontcase,rr(tofx-.2,tofy,3.45,5.9,0.5,0,top+1),
              rr(alsx+.4,alsy,2.0,2.6,0.35,0,top+1))
# Side apertures share the Z-datum of the BACK-mounted USB and switches.
# Flare the outside for a common 12 x 6.0 mm overmould; inner throat fits shell.
ux,uy=hpos("J2")
usb_z=-ht-3.31/2
frontcase=cut(frontcase,box(hx1-cx-0.3,w/2+1,uy-5.0,uy+5.0,usb_z-2.1,usb_z+2.1),
              box(hx1-cx+0.18,w/2+1,uy-6.25,uy+6.25,usb_z-3.15,usb_z+3.15))
buttons=[]
btn_z=-ht-0.85
for i in range(1,4):
    sx,sy=hpos("SW"+str(i))
    button_gap=dim("ButtonClearance")
    frontcase=cut(frontcase,box(-w/2-1,-w/2+3,sy-1.70-button_gap,sy+1.70+button_gap,
                                btn_z-0.92-button_gap,btn_z+0.92+button_gap))
    # Rear-installed captive flange and internal actuator. 0.15 mm lost motion
    # to the real switch face on the left PCB edge; three independent sliders.
    tip=hx0-cx-0.15
    cap=join(box(-w/2-0.95,-w/2+2.05,sy-1.70,sy+1.70,btn_z-.92,btn_z+.92),
             box(-w/2+2.02,-w/2+2.75,sy-2.05,sy+2.05,btn_z-1.18,btn_z+1.18),
             box(-w/2+2.70,tip,sy-.70,sy+.70,btn_z-.62,btn_z+.62))
    buttons.append(cap)
# Independent case bosses outside the PCB and screen. Clamp PCB at bare edge
# strips and locate it with vertical guides. No holes added to the mainboard.
screws=[(a*(w/2-2.45),b) for a in (-1,1) for b in (23.05,-34.6)]
for x,y in screws:
    frontcase=join(frontcase,tube(x,y,2.65,seam,glass_z-0.5))
    frontcase=cut(frontcase,tube(x,y,.82,seam-.1,seam+5.0))
# The left and right PCB lands have opposing back-cover tongues.
lands=[(-1,2.8),(1,3.9),(-1,-14.3),(1,-8.5)]
boardfit=dim("BoardSideFit")
for side,y in lands:
    outer=w/2-.65
    lo,hi=sorted((side*21.35,side*outer))
    a,b=sorted((side*(22+boardfit),side*outer))
    frontcase=join(frontcase,box(lo,hi,y-.65,y+.65,0,1.05),
                   box(a,b,y-.65,y+.65,-1.75,1.05))
for y,sgn in [(21.75,1),(-21.75,-1)]:
    # Y-edge stops away from the antenna, optics, thermal slot and FPC turn.
    x=6.8 if sgn==1 else -12.4
    yi,yo=sorted((y+sgn*boardfit,(upper-1.15 if sgn==1 else bottom+1.15)))
    frontcase=join(frontcase,box(x-.85,x+.85,yi,yo,-1.35,0.65))
# MEMS is bottom-port. Route sound to the *front* NPTH via the unused strip
# of F.Cu to the left edge. The lid's rear hole connects outside the PCB.
mic_abs=next(pad_info(H["U6"],p) for p in fields(H["U6"],"pad") if p[2]=="np_thru_hole")
mx,my=front(mic_abs)
port_x=-23.5
duct=box(port_x-1.25,mx+1.2,my-1.22,my+1.22,0.10,1.45)
chimney=tube(port_x,my,1.46,seam,1.45)
# Extend the upper duct sidewall to the shell, tying both skin and shaft.
frontcase=join(frontcase,duct,chimney,
               box(-w/2+1,port_x+.2,my-1.22,my+1.22,seam,1.45))
frontcase=cut(frontcase,box(port_x-.55,mx+.52,my-.55,my+.55,-.05,.91),
              tube(port_x,my,.60,seam-.1,1.00))

# Back shell: battery lies above the WROOM in Z, not in its mounting plane.
# The lower step keeps the dock PCB clear of the speaker region. The pocket
# at J5 returns the contact opening almost to the female contact face.
lid=cut(perimeter(back,seam),internal(inside,seam+.1),
        box(-w,w,bottom-1,step_y,back-1,lower_back))
lid=join(lid,perimeter(lower_back,lower_inside).common(box(-w,w,bottom-1,step_y+0.05,lower_back-.1,lower_inside+.1)),
         box(-w/2+1.3,w/2-1.3,step_y,step_y+1.55,back,seam-.55))
# Only a thin floor remains in the lower bay. Recess for the DockBody nose.
well=dock_well(lower_back-.1,well_face)
well_riser=rr(jx,jy,mw+5.5,mh+5.2,2.75,lower_back,well_face+1.35)
lid=join(lid,well_riser)
lid=cut(lid,well)
# Wire cutout through stepped partition on the right (speaker lead to J4).
lid=cut(lid,box(12,16,step_y-.3,step_y+1.9,-6.8,seam+0.2))
for x,y in screws:
    face=lower_back if y<step_y else back
    lid=join(lid,tube(x,y,2.65,face,seam))
    lid=cut(lid,tube(x,y,1.12,face-.1,seam+.1),
            tube(x,y,1.98,face-.1,face+1.15))
for side,y in lands:
    lo,hi=sorted((side*21.35,side*(w/2-.65)))
    # Go around the front guide rather than through it.
    lid=join(lid,box(lo,hi,y+.80,y+1.90,inside-.15,-ht-.08))
# Battery cell and speaker have open-ended retaining ribs, tape under the
# cell, and an unobstructed harness gap. Dimensions include fitting clearance.
# Incline the original cell between the enlarged connector and the antenna.
cellx,cell_y0,cell_z0=-.45,-13.25,-8.05
bw,bh,bd=dim("CellWidth"),dim("CellHeight"),dim("CellDepth")
def cellpart(x0,x1,y0,y1,z0,z1):
    local=box(x0,x1,y0,y1,z0,z1)
    return local.rotated(V(),XAX,-dim("CellTilt")).translated(V(cellx,cell_y0,cell_z0))
batt=cellpart(-bw/2,bw/2,0,bh,0,bd)
toe_left,toe_right=cellx-bw/2-1.55,cellx+bw/2+1.55
def cell_well(side,end,depth,top_z):
    slope=App.Rotation(XAX,-dim("CellTilt"))
    def corner(y,z):
        pt=slope.multVec(V(0,y,z))+V(0,cell_y0,cell_z0)
        return pt.y,pt.z
    profile=[corner(-end,-depth),corner(bh+end,-depth),corner(bh+end,bd+.35)]
    profile.extend([(profile[-1][0],top_z),(profile[0][0],top_z)])
    return prism_x(cellx-bw/2-side,cellx+bw/2+side,profile)
tray=cell_well(1.55,1.5,1.85,seam)
floor_end=tray.BoundBox.ZMin
lid=cut(join(lid,tray),cell_well(.35,.30,.30,top+1))
# Harness relief in the right-hand wall of the lowered tray.
lid=cut(lid,cellpart(bw/2+.2,bw/2+2.2,8.8,12.1,.1,12))
spx,spy=6.5,-29.55
speaker=box(spx-7.5,spx+7.5,spy-5.5,spy+5.5,lower_inside+.30,lower_inside+3.80)
ring=cut(rr(spx,spy,17.7,13.7,1.25,lower_inside-.1,lower_inside+1.80),
         box(spx-7.78,spx+7.78,spy-5.78,spy+5.78,lower_inside-.2,lower_inside+2),
         box(spx+4,spx+7.5,spy+5,spy+7.2,lower_inside-.2,lower_inside+2))
lid=join(lid,ring)
for i in range(-2,3):
    lid=cut(lid,rr(spx+2.35*i,spy,1.15,7.40,.56,lower_back-.3,lower_inside+.3))
# SHT40 is front-side. Slots communicate with its milled U-shaped thermal
# break and a path around the lower/left PCB edge. Keep clear of battery.
sx,sy=hpos("U5")
for i in (-1,0,1):
    lid=cut(lid,rr(sx+1.7*i,sy-1.25,0.92,6.4,.44,lower_back-.2,seam+.1))
# Light pipe bores finish over D3/D4. Sleeve mouths stop short of the LEDs.
for ref,rad in [("D3",.90),("D4",1.22)]:
    x,y=hpos(ref)
    lid=join(lid,tube(x,y,rad+.68,inside-.08,-3.5))
    lid=cut(lid,tube(x,y,rad,back-.2,-3.35))
lid=join(lid,tube(port_x,my,1.46,back,seam))
lid=cut(lid,tube(port_x,my,.60,back-.1,seam+.1),
        box(hx1-cx+.18,w/2+1,uy-6.25,uy+6.25,usb_z-3.15,usb_z+3.15))


# A shallow rebate in the rear right shoulder clears the straight USB
# overmould alongside the handset. Reinforce its floor inside the cover.
relief_x=dpos("J1")[0]-6.6
lid=join(lid,box(relief_x-.7,w/2-1.1,step_y-.15,8.5,inside-.25,-7.85))
lid=cut(lid,box(relief_x,w/2+1,step_y-.2,8.0,back-.1,-9.25))
# Remove the lid tongues' slide paths from the front skirt.
for side,y in lands:
    lo,hi=sorted((side*21.2,side*(w/2-.4)))
    frontcase=cut(frontcase,box(lo,hi,y+.67,y+2.05,seam-.05,-ht+.08))

frontcase=frontcase.common(perimeter(seam-.1,top+.1)).removeSplitter()
lid=lid.common(perimeter(min(back,floor_end)-.1,top+.1)).removeSplitter()
# Cut after forming the adjacent battery seat. The lip follows the narrow
# face. From inside, the wider counterbore admits the flange and terminal side.
lid=cut(lid,dock_well(floor_end-1,well_face),
        obround(sw,sh,well_face-.1,shoulder+.1,gap),
        obround(mw,mh,shoulder-gap,top+.1,gap),key_relief(well_face-.1,top+.1))
angle=90-dim("Tilt")
rotation=App.Rotation(XAX,angle)
origin=V(0,0,47.5)
def stand(s):
    t=s.copy()
    t.Placement=App.Placement(origin,rotation).multiply(t.Placement)
    return t
def yz(y,z):
    p=rotation.multVec(V(0,y,z))+origin
    return p.y,p.z
# In handset coordinates the carrier lies immediately behind the contact
# row and extends DOWN. The USB receptacle is on its back at the upper edge.
left,board_top=dp((dx0,dy0)); right,board_bottom=dp((dx1,dy1))
dusb_x,dusb_y=dpos("J1")
base_z=3.6
xlo,xhi=-30.0,right+3.15
front_y,rear_y=-22.5,29.0
plate_front=pcb_z+1.6
high=board_top+.32
low=bottom-1.95
# Main shell is a hollow wedge. Opening the bottom/rear exposes both PCB
# screw heads. Side cheeks form a sloping load path down to the desktop.
fy,fz=yz(low,plate_front)
ty,tz=yz(high,plate_front)
roof_back=19.0
outer_profile=[(fy,base_z),(fy,fz),(ty,tz),(rear_y,roof_back),(rear_y,base_z)]
body=prism_x(xlo,xhi,outer_profile)
fy2,fz2=yz(low,pcb_z-.35)
ty2,tz2=yz(high-.98,pcb_z-.35)
inner_profile=[(fy2,base_z-1),(fy2,fz2),(ty2,tz2),(rear_y+.3,roof_back-1.9),(rear_y+.3,base_z-1)]
body=cut(body,prism_x(xlo+1.95,xhi-1.95,inner_profile))
# Footplate has an open middle for inserting the PCB from the underside.
rim=cut(rr((xlo+xhi)/2,(front_y+rear_y)/2,xhi-xlo,rear_y-front_y,3.0,base_z,base_z+2.3),
        rr((xlo+xhi)/2,(front_y+rear_y)/2,xhi-xlo-4.6,rear_y-front_y-4.6,2,base_z-.1,base_z+2.5))
body=join(body,rim)
# Positive forward stop for carrier; relief around PTH tails and USB stakes.
# The metal spring head emerges through a locating nose. Its plastic nose
# stops 0.20 short of the well floor. Width clearance is 0.40 on each side.
nose=rr(jx,jy,mw+2.60,mh+2.50,2.05,pcb_z+1.3,well_face-.20)
nose=nose.common(box(-w,w,bottom,well_ymax-gap,pcb_z,well_face))
body=join(body,stand(nose))
body=cut(body,stand(obround(mw,mh,pcb_z-.5,well_face+.1,gap)),
         stand(key_relief(pcb_z-.5,well_face+.1)),
         stand(box(left-.25,right+.25,board_bottom-.25,board_top+.25,rear_pcb-.5,pcb_z+.06)),
         stand(box(dusb_x-5.5,dusb_x+5.5,board_top-8.7,board_top+.3,pcb_z-.1,pcb_z+1.15)))
# Access from the REAR, with the straight plug inserted along the inclined
# PCB. The rearward cable has an open sweep; there is no captive extension.
plug_width,plug_depth,plug_length=12.0,6.0,19.0
usb_axis=rear_pcb-3.31/2
body=cut(body,stand(box(dusb_x-6.65,dusb_x+6.65,board_top-.40,board_top+30,
                        usb_axis-22,usb_axis+3.65)))
body=cut(body,stand(box(dusb_x-4.75,dusb_x+4.75,board_top-7.55,board_top+.25,
                        rear_pcb-3.60,rear_pcb+.12)))
# LED observation hole through rear roof, referenced to D2 on back of PCB.
ledx,ledy=dpos("D2")
body=cut(body,stand(tube(ledx,ledy,1.65,-50,rear_pcb)))
for ref in ("H1","H2"):
    x,y=dpos(ref)
    boss=tube(x,y,2.55,pcb_z,pcb_z+2.40)
    body=join(body,stand(boss))
    body=cut(body,stand(tube(x,y,.82,pcb_z-.15,pcb_z+2.15)))
    if abs(x)<w/2-3 and y<step_y:
        lid=join(lid,tube(x,y,3.2,lower_inside-.2,lower_inside+.75))
        lid=cut(lid,tube(x,y,2.8,floor_end-1,pcb_z+2.65))
# Two independent shoes carry the handset's weight. The shelf and
# side cheeks index three axes; the contact springs need not carry weight.
for sgn in (-1,1):
    x=sgn*17.0
    shoe=prism_x(x-4,x+4,[(low-.35,pcb_z+.5),(bottom-.10,pcb_z+.5),
                         (bottom-.10,top+.45),(bottom-.65,top+1.45),(low,top+1.45)])
    body=join(body,stand(shoe))
    lo,hi=sorted((sgn*(w/2+.35),sgn*(w/2+1.90)))
    body=join(body,stand(box(lo,hi,low+.35,jy-.20,pcb_z+.4,-3.5)))
# Side cheeks locate X; two small pads set depth against the stepped lid.
for x in (-15.8,18.2):
    body=join(body,stand(box(x-1.0,x+1.0,-30.5,-28.7,pcb_z+.8,lower_back-.03)))
# Four base screws accessible between the rubber feet. Internal rear wall
# belongs to the base, so it lifts away with the base during servicing.
base=rr((xlo+xhi)/2,(front_y+rear_y)/2,xhi-xlo,rear_y-front_y,3.0,0,base_z)
rear_panel=box(xlo+2.18,xhi-2.18,rear_y-2.15,rear_y-.30,base_z-.15,roof_back-2.35)
base=join(base,rear_panel)
# Smaller clearance notch for the cable in the rear panel.
base=cut(base,box(dusb_x-6.65,dusb_x+6.65,rear_y-2.6,rear_y+.1,roof_back-6.4,roof_back+.1))
# Prevent rear panel interference with the body's low perimeter rim on closure.
body=cut(body,box(xlo+2.05,xhi-2.05,rear_y-2.28,rear_y-.16,base_z-.05,roof_back-2.20))
for x in [xlo+3.8,xhi-3.8]:
    for y in [front_y+3.8,rear_y-3.8]:
        base=cut(base,tube(x,y,2.98,base_z,base_z+5.2))
        body=join(body,tube(x,y,2.8,base_z,base_z+5.0))
        body=cut(body,tube(x,y,.83,base_z-.1,base_z+4.4))
        base=cut(base,tube(x,y,1.13,-.1,base_z+.2),tube(x,y,2.0,-.1,1.35))
for x in (xlo+10,xhi-10):
    for y in (front_y+6,rear_y-6):
        base=cut(base,tube(x,y,3.1,-.2,.8))
base=cut(base,rr(3,3,34.4,19.4,1.3,base_z-1.75,base_z+.2))

# The board installs along its normal from the rear with DockBase off.
# Raise the roof above the swept clearance and brace it at both cheeks.
service=stand(box(left-.37,right+.37,board_bottom-.35,board_top+.38,-85,pcb_z))
roof=box(xlo,xhi,board_top+.52,board_top+2.32,-59,pcb_z-4.0)
for a,b in ((xlo,xlo+1.9),(xhi-1.9,xhi)):
    roof=join(roof,box(a,b,board_top-5.2,board_top+.9,-59,pcb_z-4.0))
roof=stand(roof).common(box(xlo-1,xhi+1,front_y,rear_y,base_z,75))
body=cut(join(body,roof),service,
         stand(box(dusb_x-6.65,dusb_x+6.65,board_top-.40,board_top+30,usb_axis-22,usb_axis+3.65)))
body=cut(body,box(xlo+2.05,xhi-2.05,rear_y-2.28,rear_y-.16,base_z-.05,roof_back-2.20))

# Open the top of the locating collar for the low end of the battery tray.
body=cut(body,stand(box(toe_left-.25,toe_right+.25,well_ymax-.20,step_y+2.3,pcb_z+.015,-2.5)))
# Clearance for the leading edge of the dock PCB under the tray toe, and
# for the faceplate on either side of its nose throughout axial insertion.
lid=cut(lid,box(min(left,toe_left)-.25,right+.25,board_bottom-.25,board_top+.25,
                floor_end-1,pcb_z+.25))
lid=cut(lid,box(toe_left-.25,toe_right+.25,well_ymax-.05,high+.20,
                floor_end-1,pcb_z+.15))
for x0,x1 in ((xlo,jx-(mw+2.60)/2),(jx+(mw+2.60)/2,xhi)):
    lid=cut(lid,box(x0-.15,x1+.15,board_bottom-.25,well_ymax,
                    floor_end-1,plate_front+.20))
for x0,x1 in ((xlo,toe_left),(toe_right,xhi)):
    lid=cut(lid,box(x0-.15,x1+.15,well_ymax-.1,high+.20,floor_end-1,plate_front+.20))

# Read board boundaries including the SHT40 U-slot and the chamfered edges.
def board_blank(source,xy_transform,z,t):
    curves=[]
    for typ in ("gr_line","gr_arc"):
        for edge in fields(source,typ):
            if field(edge,"layer")!=["Edge.Cuts"]:
                continue
            def point(key):
                x,y=xy_transform(xy(edge,key))
                return V(x,y,z)
            a,b=point("start"),point("end")
            curves.append(Part.makeLine(a,b) if typ=="gr_line" else Part.Arc(a,point("mid"),b).toShape())
    wires=[Part.Wire(c) for c in Part.sortEdges(curves)]
    faces=sorted([Part.Face(wire) for wire in wires],key=lambda f:f.Area,reverse=True)
    outline=faces[0].extrude(V(0,0,t))
    for face in faces[1:]:
        outline=outline.cut(face.extrude(V(0,0,t)))
    return outline.removeSplitter()
host_board=board_blank(host,front,-ht,ht)
dock_board=board_blank(dock,dp,rear_pcb,dt)
for ref in ("H1","H2"):
    x,y=dpos(ref)
    r=float(field(fields(D[ref],"pad")[0],"drill")[0])/2
    dock_board=cut(dock_board,tube(x,y,r,rear_pcb-.1,pcb_z+.1))
for n in range(1,5):
    x,y=front(contact(H["J5"],n)[0])
    host_board=cut(host_board,tube(x,y,.425,-ht-.1,.1))
    dock_board=cut(dock_board,tube(x,y,.425,rear_pcb-.1,pcb_z+.1))
host_board=cut(host_board,tube(mx,my,.45,-ht-.1,.1))
female=join(obround(sw,sh,female_face,shoulder),
            obround(mw,mh,shoulder,flange_back),
            obround(sw,mh-.40,flange_back,-ht),
            box(jx-1,jx+1,jy-mh/2,jy-sh/2,flange_back,-ht))
for n in range(1,5):
    x,y=front(contact(H["J5"],n)[0])
    female=join(female,tube(x,y,.35,-ht-.01,0))  # J5 tails trimmed flush per BOM.
# Male housing height leaves 0.85 mm of pin visible at nominal compression.
spring=obround(mw,mh,pcb_z,spring_face-.85)
for n in range(1,5):
    x,y=dp(contact(D["J2"],n)[0])
    spring=join(spring,tube(x,y,.42,spring_face-.90,spring_face))
for x in (jx-dim("MagnetSpacing")/2,jx+dim("MagnetSpacing")/2):
    spring=join(spring,tube(x,jy,1.40,spring_face-.9,spring_face-.06))
wx,wy=hpos("U1")
wroom=box(wx-9,wx+9,wy-12.75,wy+12.75,-ht-3.10,-ht)
antenna_gap=wy+12.75-6.0-batt.BoundBox.YMax
assert antenna_gap>0, 'Cell enters antenna projection'
host_usb=box(ux-3.675,ux+3.675,uy-4.47,uy+4.47,-ht-3.31,-ht)
dock_usb=box(dusb_x-4.47,dusb_x+4.47,board_top-7.35,board_top,rear_pcb-3.31,rear_pcb)
plug=box(dusb_x-plug_width/2,dusb_x+plug_width/2,board_top,board_top+plug_length,
         usb_axis-plug_depth/2,usb_axis+plug_depth/2)
# Foam is an assembly aid. Keep it clear of FPC, optical sensors and the
# mic duct. Adhesive strips are cut to fit after folding the real panel FPC.
foam=Part.makeCompound([box(-20.0,-18.0,-7.,9.,0,dim("Foam")),
                        box(17.0,19.0,-6.,7.,0,dim("Foam"))])
# Guide the lower board edge too: no sensor or connector apertures depend
# on the outer case centre.
printables={"FrontCase":frontcase,"BackCover":lid}
for i,s in enumerate(buttons,1):
    printables["ButtonCap"+str(i)]=s
printables.update(DockBody=body,DockBase=base)
components={"HostPCB":host_board,"ModuleWROOM":wroom,"Battery":batt,
            "Speaker1511":speaker,"CoverGlass":screen,"AMOLED":panel,"ActiveDisplay":active,
            "FoamStrips":foam,"HostUSB":host_usb,"HostJ5":female,
            "DockPCB":dock_board,"DockUSB":dock_usb,"DockJ2":spring}
# Assembly envelopes for the optical and edge devices are placed at actual
# KiCad positions. J1's 10.8 x 3.38 x 1.0 dimensions are from its F.Fab.
for name,ref,wx,hy,zlo,zhi in [
        ("AmbientLight","U9",2.,2.,0,.87),("TimeOfFlight","U10",2.4,4.4,0,1.0),
        ("ScreenFPC","J1",10.8,3.38,0,1.),("Humidity","U5",1.5,1.5,0,.5),
        ("Microphone","U6",2.65,3.50,-ht-.98,-ht),
        ("ChargeLED","D3",1.60,.80,-ht-.8,-ht),("RGBLED","D4",2.,2.,-ht-.9,-ht)]:
    x,y=hpos(ref)
    components[name]=box(x-wx/2,x+wx/2,y-hy/2,y+hy/2,zlo,zhi)
for i in range(1,4):
    _,y=hpos("SW"+str(i))
    components["Switch"+str(i)]=box(hx0-cx,hx0-cx+3.20,y-1.5,y+1.5,-ht-1.60,-ht)
# Follow the actual back-side Fab bodies around J5 after routing changes.
for ref,h in (("SW4",1.60),("SW6",1.60),("SW5",1.60),("J3",3.0),
              ("R6",.55),("R12",.55),("R16",.55),("C5",.90),("C30",.90),("C31",1.45)):
    f=H[ref]
    points=[front(pad_info(f,g,k)) for typ in ("fp_line","fp_rect")
            for g in fields(f,typ) if field(g,"layer")==["B.Fab"] for k in ("start","end")]
    xs,ys=zip(*points)
    components["Host"+ref]=box(min(xs),max(xs),min(ys),max(ys),-ht-h,-ht)
world={key:(s if key in ("DockBody","DockBase") else stand(s)) for key,s in printables.items()}
world.update({key:stand(s) for key,s in components.items()})

def vol_overlap(a,b):
    if not a.BoundBox.intersect(b.BoundBox):
        return 0.
    return a.common(b).Volume
def fitcheck(name,a,b):
    overlap=vol_overlap(a,b)
    if overlap>1e-5:
        raise ValueError(f"Interference: {name}, {overlap:.5f} mm3")
# BRep validity and expensive OCC BOP self-interference check per solid.
for key,s in printables.items():
    assert len(s.Solids)==1 and s.isValid() and s.isClosed() and s.Volume>1,key
    s.check(True)
for ref,shape in components.items():
    assert shape.isValid() and all(s.isClosed() and s.Volume>0 for s in shape.Solids),ref
    for solid in shape.Solids:
        solid.check(True)
for a,b in combinations(world,2):
    fitcheck(f"{a} / {b}",world[a],world[b])
for key,s in world.items():
    fitcheck("plug / "+key,stand(plug),s)
# The connector pocket and carrier relief must leave a continuous battery bed.
bed=cellpart(-bw/2,bw/2,0,bh,-.95,-.31)
bed_void=bed.cut(lid).Volume
assert bed_void<1e-5,("battery bed breakthrough",bed_void)
# Check unobstructed light paths and press travel to the switch face.
for x,y,wx,hy in [(alsx,alsy,1.12,2.0),(tofx,tofy,2.4,4.4)]:
    ray=box(x-wx/2,x+wx/2,y-hy/2,y+hy/2,1.05,top+1)
    for key,s in [("front",frontcase),("glass",screen),("panel",panel)]:
        fitcheck("optical ray / "+key,ray,s)
for cap in buttons:
    fitcheck("button travel",cap.translated(V(.35,0,0)),frontcase)
# Check approach of the loaded carrier with the base off and of the handset
# with the base on. Free tip projection is defined relative to compressed Z.
assert 0 < dim("SpringCompression") < dim("SpringWorkingHeight")
free_tip=pcb_z+dim("SpringWorkingHeight")+dim("SpringCompression")
for delta in (.25,1.,3.,6.,10.,15.,20.,28.,40.):
    for s in (dock_board,dock_usb,spring):
        fitcheck("PCB rear installation",body,stand(s.translated(V(0,0,-delta))))
    for s in (frontcase,lid):
        fitcheck("handset approach",body,stand(s.translated(V(0,0,delta))))
assert abs(free_tip-spring_face-dim("SpringCompression"))<1e-6
def node(name,s,group):
    obj=doc.addObject("Part::Feature",name)
    obj.Label=name
    obj.Shape=s
    group.addObject(obj)
    if obj.ViewObject is None:
        return obj
    style_component(obj)
    return obj
printed=doc.addObject("App::DocumentObjectGroup","PrintableParts")
references=doc.addObject("App::DocumentObjectGroup","ComponentEnvelopes")
caps=doc.addObject("App::DocumentObjectGroup","ButtonCaps")
printed.addObject(caps)
objs=[]
for key,s in world.items():
    group=caps if key.startswith("ButtonCap") else printed if key in printables else references
    objs.append(node(key,s,group))
doc.recompute()
save_prefs=App.ParamGet("User parameter:BaseApp/Preferences/Document")
previous_backups=save_prefs.GetInt("CountBackupFiles",1)
if App.GuiUp and Gui.activeDocument() and Gui.activeDocument().activeView():
    Gui.activeDocument().activeView().viewAxonometric()
    Gui.activeDocument().activeView().fitAll()
try:
    save_prefs.SetInt("CountBackupFiles",0)
    doc.saveAs(str(OUT/(NAME+".FCStd")))
finally:
    save_prefs.SetInt("CountBackupFiles",previous_backups)
Import.export(objs,str(OUT/"STEP"/"Assembly.step"))
rows=[]
for key,s in printables.items():
    # Export individual files at local datum; STL Z=0 is the print bed.
    s.exportStep(str(OUT/"STEP"/(key+".step")))
    orient=s.copy()
    if key=="FrontCase":
        orient.rotate(V(),XAX,180)
    elif key.startswith("ButtonCap"):
        orient.rotate(V(),V(0,1,0),-90)
    bb=orient.BoundBox
    orient.translate(V(-bb.XMin,-bb.YMin,-bb.ZMin))
    mesh=MeshPart.meshFromShape(Shape=orient,LinearDeflection=.045,AngularDeflection=.15,Relative=False)
    target=OUT/"STL"/(key+".stl")
    mesh.write(str(target))
    reread=Mesh.Mesh(str(target))
    assert reread.isSolid() and reread.countComponents()==1,(key,"open STL")
    reread_step=Part.read(str(OUT/"STEP"/(key+".step")))
    assert len(reread_step.Solids)==1 and reread_step.isValid() and abs(reread_step.Volume-s.Volume)<.01,key
    bb=s.BoundBox
    rows.append(f"| {key} | {bb.XLength:.2f} × {bb.YLength:.2f} × {bb.ZLength:.2f} | {s.Volume:.2f} | {mesh.CountFacets} |")
expected={obj.Name:obj.Shape.Volume for obj in objs}
App.closeDocument(doc.Name)
if not App.GuiUp and os.name=="nt":
    python=Path(App.getHomePath())/"bin"/"python.exe"
    subprocess.run([str(python),str(Path(__file__).resolve()),"--appearance-only",
                    "--output",str(OUT)],check=True)
assembly=Part.read(str(OUT/"STEP"/"Assembly.step"))
assert assembly.isValid() and len(assembly.Solids)==sum(len(i.Solids) for i in world.values())
saved=App.openDocument(str(OUT/(NAME+".FCStd")))
for name,volume in expected.items():
    assert abs(saved.getObject(name).Shape.Volume-volume)<.001,name
App.closeDocument(saved.Name)

report=["# 装配尺寸与验证记录","","尺寸单位为 mm。体积为实心 CAD 材料体积，实际打印耗材取决于填充与支撑。","",
"| 打印件 | 本地坐标包围盒 X × Y × Z | 体积 mm³ | STL 三角面 |","|---|---|---:|---:|",*rows,"",
"七个打印件逐件通过 OCC isValid、闭合、单一 Solid、正体积和 BOP 自相交检查。STL 回读均为单个闭合网格，零件 STEP 回读体积误差小于 0.01 mm³。装配 STEP 和 FCStd 均已回读。打印件及所列元件包络两两检查，标称位置无正体积干涉。另在 0.25 至 40 mm 范围抽查九个装入位置，载板及其 USB 座、弹簧头均能从后方装入，主机可从前方沿针轴吸合。","","## 装配基准","",
f"- 主板外形 {hx1-hx0:.2f} × {hy1-hy0:.2f} × {ht:.2f}，中心 ({cx:.2f}, {cy:.2f})。转接板 {dx1-dx0:.2f} × {dy1-dy0:.2f} × {dt:.2f}，两块板的 F.Cu 法线在装配中同向。主机直立方向向后倾斜 {defaults['Tilt']:.1f}°。",
f"- 玻璃 {gw:.2f} × {gh:.2f} × {defaults['GlassThickness']:.2f}，R{defaults['GlassRadius']:.2f}，沉台 {gw+fit*2:.2f} × {gh+fit*2:.2f}，每边 {fit:.2f}。屏总厚 {defaults['PanelThickness']:.2f}，泡棉 {defaults['Foam']:.2f}。屏幕规格书 V2 第 5 页的面板外形为 40.29 × 41.09，有效区 {defaults['ActiveWidth']:.2f} 见方；通孔包含整个背板和有效区。正面顶边为传感器留出独立窗口。有效区中心在主板局部 Y={active_cy:.3f}。",
f"- 电池预留 {bw:.1f} × {bh:.1f} × {bd:.1f}，定位筋每边 0.35，底胶 0.30。电池托盘倾斜 {defaults['CellTilt']:.1f}°，后盖局部深度增加以避开接头，胶床下方连续材料厚度已校核 ≥0.64，电池外缘距 WROOM 天线 XY 投影 {antenna_gap:.2f}，电池与模组的最近三维间隙 {wroom.distToShape(batt)[0]:.2f}。1511 喇叭 15 × 11 × 3.5，每边间隙 0.28，出声面预留 0.30 密封泡棉。两者均可在合盖前放入。",
f"- 主板 B.Cu 的 J5 位于 ({xy(H['J5'])[0]:.2f}, {xy(H['J5'])[1]:.2f})。SAMZO PR5L2820-NP-C-F，图 GA0481-P001 A1。主体 {mw:.2f} × {mh:.2f} × {defaults['FemaleHeight']:.2f}，配合包络 {sw:.2f} × {sh:.2f}；以接触面为零，台阶深度 {defaults['FaceStep']:.2f} / {defaults['FlangeDepth']:.2f}。后盖内腔 {mw+2*gap:.2f} × {mh+2*gap:.2f}，露面窗口 {sw+2*gap:.2f} × {sh+2*gap:.2f}，均为每边 {gap:.2f}。接触面距凹井底 0.25。主板下沿至主体名义净距 {hy1-xy(H['J5'])[1]-mh/2:.2f}。封装庭院在主体轮廓外每边留 0.25。",
f"- 底座公头窗口 {mw+2*gap:.2f} × {mh+2*gap:.2f}，靠电池一侧让开定位唇。工作时针尖高出定位唇 {spring_face-(well_face-.20):.2f}。磁心距 {defaults['MagnetSpacing']:.2f}；主机 J5.1 端 N、J5.4 端 S，对底座 J2.4 端 S、J2.1 端 N。单侧凸台避让朝主机下沿，两窗口均设局部缺口。凸台未标尺寸，局部避让宽 {3+2*gap:.2f}、外扩 0.60 为设计预留。",
f"- 两板接触针轴线逐针对齐（误差 < 0.000001），4 × Ø0.85 孔 / Ø1.30 焊盘，针距 2.54，总跨 7.62，NP 无定位柱。主机金属脚 Ø0.70、原长 2.00，按齐板剪平建模。公头工作高度 {defaults['SpringWorkingHeight']:.2f}、压缩量 {defaults['SpringCompression']:.2f} 为样件待测设计值。主板背面至底座板正面 {(-ht-pcb_z):.2f}，订货公头须复核压缩行程和磁极。",
"- 主机前视局部坐标 X 向右、Y 向上、Z 向屏幕。下表为 KiCad 顶视绝对坐标，面对两件的接触面观看时左右互换。","","| 底座 J2 | 主机 J5 | 主机焊盘 X, Y | 底座 / 主机网络 |","|---:|---:|---|---|",*pinlog,"",
"## 开孔、安装及打样","",
f"- 主板 KiCad 坐标：ALS {xy(H['U9'])}，ToF {xy(H['U10'])}，USB {xy(H['J2'])}；按键位于 {[xy(H['SW'+str(i)]) for i in range(1,4)]}。光窗分别为 2.00 × 2.60、3.45 × 5.90，窗口间最薄隔墙 0.75。验证光轴至壳外的直通包络；终装需测量 ToF 视场及串光。",
f"- SHT40 {xy(H['U5'])} 为正面元件，后盖格栅通过板边和 U 形热隔离槽通气。麦克风声孔 {mic_abs} 朝 PCB，前侧浅槽接板外竖井至后盖；管口与 PCB、分模面处加薄密封垫。D3 {xy(H['D3'])} / D4 {xy(H['D4'])} 分别用 Ø1.8 / Ø2.44 透明导光件。",
"- 在 FCStd 的 Parameters 中修改尺寸后保存，使用脚本的 --parameters 参数读取该文件并重建。屏幕面朝下，先装三颗按键帽，再从背面放入 PCB；侧孔有插头外壳沉槽。将屏排线从下沿避空处回折至 J1，避开麦克风通道，分条粘贴泡棉。主板 J5 的正面针尾按主板 BOM 齐平修剪并贴绝缘片。用软胶固定电池、扬声器，最后合后盖。螺钉用 M2 自攻塑料用牙，主机上两颗 10 mm、下两颗 6 mm；实际咬合深度和 Ø1.64 导孔用同材料试件校正。",
"- 取下底盖和与其一体的背板，将底座 PCB 沿板面法向从后方装入靠背，弹簧头穿出定位口，板背两颗 M2 × 4 锁紧。USB 在右后方从敞开斜槽沿板边插入，线缆向后引出；已校验直头包胶 12 × 6 × 19。底盖钢片槽 34.4 × 19.4 × 1.75，脚垫槽 Ø6.2 × 0.8，四颗 M2 × 6 固定底盖。",
"- STL 已平移到打印平面。前壳显示面贴板，后盖电池仓朝上，按键分件打印。底座斜顶与前壳光学窗口周边可采用局部支撑。量产前应试装实物屏排线、磁吸头、螺丝、USB 插头及电池；模型中的电子件为装配包络。",""]
(OUT/"尺寸核对.md").write_text("\n".join(report),encoding="utf8")
print("PASS",len(printables),"printable solids,",len(assembly.Solids),"assembly solids")

