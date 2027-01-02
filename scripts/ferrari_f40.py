import bpy, math, os, sys
from mathutils import Vector

# Ferrari F40-inspired detailed road car. Dimensions: ~4.36 x 1.97 x 1.12 m.
OUT = os.environ.get("OUT_DIR", "out")
os.makedirs(OUT, exist_ok=True)
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.materials):
    pass

def mat(name, color, metallic=0.0, rough=0.35):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1)
    m.use_nodes=True; p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1); p.inputs["Metallic"].default_value=metallic
    p.inputs["Roughness"].default_value=rough
    return m
RED=mat("Rosso Corsa | multi-coat",(.52,.008,.012),.68,.22)
BLACK=mat("Satin black",(.012,.014,.018),.15,.32)
RUBBER=mat("Performance tyre rubber",(.018,.02,.022),0,.86)
GLASS=mat("Smoked glazing",(.018,.045,.06),.35,.12)
METAL=mat("Brushed alloy",(.42,.46,.5),.82,.24)
DARK=mat("Intake shadow",(.004,.006,.008),.05,.5)
CREAM=mat("Interior charcoal leather",(.035,.028,.024),0,.65)
LAMP=mat("Headlamp glass",(.72,.82,.92),.15,.12)
AMBER=mat("Indicator amber",(1,.19,.015),.1,.24)

def cube(name, loc, scale, material, bevel=.04, rot=None):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o=bpy.context.object; o.name=name
    o.dimensions=scale; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if rot: o.rotation_euler=rot
    if bevel:
        mod=o.modifiers.new("Soft manufactured edges","BEVEL"); mod.width=bevel; mod.segments=3
        o.modifiers.new("Weighted corner normals","WEIGHTED_NORMAL")
    o.data.materials.append(material); return o

def cyl(name, loc, radius, depth, material, axis="Y", vertices=48):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc)
    o=bpy.context.object; o.name=name
    if axis=="Y": o.rotation_euler[0]=math.pi/2
    elif axis=="X": o.rotation_euler[1]=math.pi/2
    o.data.materials.append(material); return o

def mesh_obj(name, verts, faces, material, smooth=False):
    me=bpy.data.meshes.new(name); me.from_pydata(verts,[],faces); me.materials.append(material); me.update()
    ob=bpy.data.objects.new(name,me); bpy.context.collection.objects.link(ob)
    if smooth:
        for p in me.polygons:p.use_smooth=True
    return ob

def curve(name, pts, radius, material, cyclic=False):
    cu=bpy.data.curves.new(name,"CURVE"); cu.dimensions="3D"; cu.bevel_depth=radius; cu.bevel_resolution=3
    s=cu.splines.new("POLY"); s.points.add(len(pts)-1)
    for p,co in zip(s.points,pts):p.co=(*co,1)
    s.use_cyclic_u=cyclic; ob=bpy.data.objects.new(name,cu); bpy.context.collection.objects.link(ob); ob.data.materials.append(material);return ob

# Main low wedge body: rear at +X, nose at -X.
sections=[
(-2.16,1.55,1.78,.48,.66),(-1.82,1.82,1.93,.48,.78),(-1.15,1.88,1.97,.49,.91),
(-.45,1.78,1.92,.52,1.03),(.35,1.72,1.90,.52,1.08),(1.05,1.84,1.96,.49,1.00),
(1.72,1.90,1.96,.48,.88),(2.12,1.72,1.82,.49,.76)]
verts=[]
for x,w,topw,z0,zt in sections:
    verts += [(x,-w/2,z0),(x,-topw/2,zt),(x,topw/2,zt),(x,w/2,z0)]
faces=[]
for i in range(len(sections)-1):
    for j in range(4): faces.append((i*4+j,i*4+(j+1)%4,(i+1)*4+(j+1)%4,(i+1)*4+j))
faces += [(3,2,1,0),(28,29,30,31)]
body=mesh_obj("F40 | sculpted red monocoque",verts,faces,RED)
bev=body.modifiers.new("Body edge refinement","BEVEL");bev.width=.035;bev.segments=3
body.modifiers.new("Body normals","WEIGHTED_NORMAL")

# Undertray, splitter, sills and front/rear bumpers
cube("Carbon undertray",(0,0,.43),(3.95,1.68,.12),BLACK,.08)
cube("Front carbon splitter",(-2.12,0,.43),(.38,1.98,.09),BLACK,.025)
for y in (-.91,.91):
    cube("Deep side sill",(-.02,y,.49),(2.75,.12,.2),BLACK,.045)
    cube("Red sill accent",(-.02,y*1.01,.57),(2.4,.035,.045),RED,.012)
cube("Rear diffuser",(1.98,0,.43),(.42,1.65,.15),BLACK,.03)
for y in (-.55,-.18,.18,.55):
    cube("Diffuser fin",(2.04,y,.34),(.48,.045,.18),BLACK,.012)

# Wheels with detailed rims, lips, spokes and brake assemblies
for x in (-1.36,1.34):
  for side in (-1,1):
    y=side*.91
    cyl("Tyre",(x,y,.64),.43,.27,RUBBER)
    cyl("Tyre sidewall",(x,y+side*.145,.64),.365,.012,RUBBER)
    cyl("Forged wheel barrel",(x,y+side*.16,.64),.315,.035,METAL)
    cyl("Dark wheel inset",(x,y+side*.183,.64),.275,.012,BLACK)
    cyl("Brake disc",(x,y+side*.195,.64),.235,.012,METAL)
    cyl("Centre hub",(x,y+side*.208,.64),.075,.03,METAL)
    for k in range(5):
      a=2*math.pi*k/5
      # spokes lie in the wheel plane (XZ)
      p1=(x+math.cos(a)*.07,y+side*.22,.64+math.sin(a)*.07)
      p2=(x+math.cos(a+.13)*.27,y+side*.22,.64+math.sin(a+.13)*.27)
      curve("Five-spoke alloy", [p1,p2], .027, METAL)
    for k in range(10):
      a=2*math.pi*k/10
      cyl("Wheel bolt",(x+math.cos(a)*.105,y+side*.23,.64+math.sin(a)*.105),.012,.012,METAL)
    cube("Red brake caliper",(x-.12,y+side*.205,.68),(.11,.045,.22),RED,.025)
    # tyre tread blocks around circumference
    for k in range(24):
      a=2*math.pi*k/24
      cube("Tread segment",(x+math.cos(a)*.425,y,.64+math.sin(a)*.425),(.09,.22,.025),RUBBER,.008,rot=(0,-a,0))

# Cabin glazing and roof, with sloped windshield / rear screen
cube("Roof panel",(.12,0,1.105),(1.03,1.38,.12),RED,.09)
# Windshield as slanted dark pane
mesh_obj("Panoramic windshield",[(-.92,-.69,.99),(-.92,.69,.99),(-.32,.66,1.14),(-.32,-.66,1.14)],[(0,1,2,3)],GLASS)
mesh_obj("Rear engine-window",[ (.55,-.64,1.13),(.55,.64,1.13),(1.18,.68,.98),(1.18,-.68,.98)],[(0,1,2,3)],GLASS)
for side in (-1,1):
    y=side*.705
    mesh_obj("Side window", [(-.75,y,1.0),(-.27,y,1.12),(.48,y,1.12),(.83,y,1.0)],[(0,1,2,3)],GLASS)
    curve("Window rubber seal",[(-.75,y*1.005,1.0),(-.27,y*1.005,1.12),(.48,y*1.005,1.12),(.83,y*1.005,1.0)],.018,BLACK)
    cube("Door mirror stalk",(-.58,side*.82,.96),(.18,.08,.045),BLACK,.025)
    cube("Door mirror",(-.57,side*.91,.99),(.22,.13,.09),RED,.035)

# A-pillars, roof rails and B-pillar
for side in (-1,1):
    curve("A pillar",[(-.95,side*.7,.94),(-.32,side*.68,1.17)],.045,RED)
    curve("Rear pillar",[(.48,side*.68,1.16),(.9,side*.72,.91)],.055,RED)
    curve("Door outline",[(-.78,side*.91,.91),(-.65,side*.93,.62),(.52,side*.93,.61),(.72,side*.88,.91)],.012,BLACK)

# Pop-up headlight pods, clear lenses, front indicators and grille
for side in (-1,1):
    y=side*.58
    cube("Pop-up headlight housing",(-1.82,y,.83),(.43,.42,.10),BLACK,.045,rot=(0,-.08,0))
    cube("Headlight lens",(-1.83,y,.89),(.31,.30,.025),LAMP,.035)
    cube("Front indicator",(-2.00,side*.82,.68),(.12,.18,.07),AMBER,.02)
cube("Front grille shadow",(-2.13,0,.57),(.05,.72,.16),DARK,.025)
for y in (-.28,-.14,0,.14,.28):
    cube("Front grille slat",(-2.16,y,.57),(.025,.018,.12),METAL,.006)
# front hood crease lines
for side in (-1,1):
    curve("Hood crease",[(-1.98,side*.25,.79),(-1.45,side*.32,.91),(-.95,side*.4,.98)],.009,RED)

# Rear clamshell vents: parallel black slots and NACA-style side intakes
for side in (-1,1):
    for i in range(7):
      cube("Rear deck cooling louvre",(1.28+i*.075,side*.42,.91),(.035,.43,.025),BLACK,.008,rot=(0,.03,0))
    cube("Door side intake",(.65,side*.91,.78),(.55,.055,.19),DARK,.035)
    for i in range(4):
      cube("Side intake vane",(.48+i*.105,side*.945,.78),(.025,.02,.15),METAL,.006)
# Rear wing supports and wide wing
for y in (-.64,.64):
    cube("Rear wing pedestal",(1.72,y,.99),(.12,.09,.45),BLACK,.025)
cube("F40 rear wing main plane",(1.77,0,1.22),(.62,2.08,.12),RED,.055)
cube("Rear wing trailing edge",(2.08,0,1.19),(.12,2.1,.06),BLACK,.02)
for side in (-1,1):
    cube("Wing endplate",(1.77,side*1.02,1.22),(.48,.045,.24),RED,.025)

# Rear fascia, tail lamps, exhausts and mesh grille
cube("Rear fascia",(2.12,0,.68),(.12,1.68,.28),BLACK,.04)
for side in (-1,1):
    cyl("Round tail lamp",(2.19,side*.66,.77),.105,.035,RED,axis="X")
    cyl("Tail lamp inner",(2.215,side*.66,.77),.055,.04,AMBER,axis="X")
    cyl("Exhaust tip",(2.23,side*.48,.52),.09,.16,METAL,axis="X")
    cyl("Exhaust dark bore",(2.32,side*.48,.52),.058,.02,DARK,axis="X")
for y in [i*.1 for i in range(-7,8)]:
    cube("Rear grille vertical",(2.19,y,.66),(.025,.018,.19),METAL,.004)

# Interior: bucket seats, dash, console, steering wheel and pedals
cube("Dashboard",(-.62,0,.91),(.34,1.22,.17),CREAM,.05)
cube("Centre console",(-.1,0,.77),(.72,.28,.12),BLACK,.035)
for side in (-1,1):
    cube("Racing bucket seat",(.34,side*.34,.83),(.48,.43,.58),CREAM,.09)
    cube("Seat headrest",(.47,side*.34,1.08),(.2,.35,.18),BLACK,.045)
    cube("Seat red harness",(.28,side*.34,1.02),(.035,.39,.025),RED,.01)
cube("Instrument binnacle",(-.79,0,.98),(.18,.52,.14),BLACK,.035)
for y in (-.14,0,.14):
    cyl("Analog gauge",(-.885,y,1.0),.065,.025,METAL,axis="X")
    cyl("Gauge face",(-.902,y,1.0),.052,.012,BLACK,axis="X")
curve("Steering column",[(-.73,-.42,.91),(-.55,-.42,.96)],.025,METAL)
# steering wheel torus
bpy.ops.mesh.primitive_torus_add(major_radius=.17,minor_radius=.018,major_segments=48,minor_segments=12,location=(-.52,-.42,.98),rotation=(math.pi/2,0,0))
bpy.context.object.name="Three-spoke steering wheel";bpy.context.object.data.materials.append(BLACK)
for y in (-.18,0,.18):
    cube("Pedal",(-.94,y,.69),(.05,.07,.13),METAL,.012)

# Badge-like nose/rear details without brand logos
cube("Front badge plaque",(-2.19,0,.76),(.025,.12,.045),METAL,.01)
cube("Rear badge plaque",(2.19,0,.84),(.025,.14,.04),METAL,.008)

# Studio floor and lighting for preview
FLOOR=mat("Studio floor",(.025,.03,.04),.18,.3)
cube("Ground",(0,0,.06),(200,200,.08),FLOOR,.0)
world=bpy.context.scene.world or bpy.data.worlds.new("Studio World");bpy.context.scene.world=world
world.use_nodes=True;world.node_tree.nodes["Background"].inputs[0].default_value=(.12,.14,.18,1)
world.node_tree.nodes["Background"].inputs[1].default_value=.45
def area(name,loc,power,size,color,target):
    bpy.ops.object.light_add(type="AREA",location=loc);o=bpy.context.object;o.name=name;o.data.energy=power;o.data.shape="DISK";o.data.size=size;o.data.color=color;o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
area("Key softbox",(-3,-4,6),1500,5,(1,.82,.72),(0,0,.5))
area("Cool fill",(1,4,4),1200,4,(.62,.76,1),(0,0,.6))
area("Rear rim",(4,-1,3),1800,3,(1,.25,.16),(0,0,.7))
scene=bpy.context.scene;scene.render.engine="CYCLES";scene.cycles.samples=24
scene.render.resolution_x=1400;scene.render.resolution_y=900;scene.render.resolution_percentage=100
scene.view_settings.view_transform="AgX"
# Three-quarter hero camera
bpy.ops.object.camera_add(location=(-5.6,-6.8,3.4));cam=bpy.context.object;cam.name="F40 hero camera"
cam.rotation_euler=(Vector((0,0,.67))-cam.location).to_track_quat("-Z","Y").to_euler()
cam.data.lens=52;scene.camera=cam
scene.render.image_settings.file_format="PNG";scene.render.filepath=os.path.join(OUT,"ferrari-f40-preview.png")
bpy.ops.render.render(write_still=True)
# Export clean model with materials
bpy.ops.object.select_all(action="DESELECT")
for o in bpy.context.scene.objects:
    if o.type in {"MESH","CURVE"} and o.name!="Ground": o.select_set(True)
bpy.context.view_layer.objects.active=bpy.context.selected_objects[0]
bpy.ops.export_scene.gltf(filepath=os.path.join(OUT,"ferrari-f40.glb"),export_format="GLB",use_selection=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT,"ferrari-f40.blend"))
print("F40 generation complete")
