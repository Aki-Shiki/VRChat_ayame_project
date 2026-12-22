import bpy, math, os
from mathutils import Vector

OUT = os.path.expanduser("~/workspace/vrchat-world/pet-ayame")
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete()
for d in (bpy.data.meshes, bpy.data.curves, bpy.data.cameras, bpy.data.lights):
    pass

def mat(name, rgb, rough=0.7, emission=None, estr=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    if emission:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1)
        bsdf.inputs["Emission Strength"].default_value = estr
    return m

SKIN   = mat("Skin",   (1.0, 0.85, 0.72))
HAIR   = mat("HairLavender", (0.72, 0.62, 0.95))
HAIR_D = mat("HairDeep", (0.45, 0.32, 0.80))
DRESS  = mat("DressNavy", (0.10, 0.08, 0.34))
APRON  = mat("ApronWhite", (0.97, 0.97, 0.99))
PURPLE = mat("IrisPurple", (0.36, 0.14, 0.72))
PURPLE_L = mat("IrisLight", (0.75, 0.58, 1.0))
YELLOW = mat("IrisYellow", (1.0, 0.80, 0.25))
EYE    = mat("EyePurple", (0.35, 0.12, 0.65), rough=0.25)
BLUSH  = mat("Blush", (1.0, 0.62, 0.68))
GOLD   = mat("Brass", (0.85, 0.62, 0.25), rough=0.35)
CORE   = mat("CoreGlow", (0.6, 0.9, 1.0), emission=(0.4, 0.8, 1.0), estr=2.0)
WHITE  = mat("White", (1,1,1))

root = bpy.data.objects.new("AyamePet", None)
bpy.context.collection.objects.link(root)

def finish(o, material=None, parent=root, smooth=True):
    if material: o.data.materials.append(material)
    if smooth:
        for p in o.data.polygons: p.use_smooth = True
    o.parent = parent
    return o

def sphere(name, loc, scale, material, seg=16, rings=12, rot=(0,0,0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, material)

def cone(name, loc, r1, r2, depth, material, verts=16, rot=(0,0,0), scale=(1,1,1)):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r1, radius2=r2, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, material)

def cyl(name, loc, r, depth, material, verts=12, rot=(0,0,0), scale=(1,1,1)):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r, depth=depth, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, material)

def box(name, loc, scale, material, rot=(0,0,0), bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    if bevel:
        mod = o.modifiers.new("bev", 'BEVEL'); mod.width = bevel; mod.segments = 2
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return finish(o, material, smooth=False)

def torus(name, loc, major, minor, material, rot=(0,0,0), scale=(1,1,1)):
    bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8,
        major_radius=major, minor_radius=minor, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name; o.scale = scale
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, material)

# ---- body (facing -Y). Total height ~0.30 m, origin at bottom center ----
# dress: floating cone skirt, hem at z=0.02
cone("Dress", (0, 0, 0.075), 0.052, 0.026, 0.11, DRESS, verts=18)
torus("DressHem", (0, 0, 0.022), 0.050, 0.006, PURPLE_L)
# apron front panel
box("Apron", (0, -0.040, 0.084), (0.026, 0.005, 0.040), APRON, rot=(math.radians(14),0,0), bevel=0.004)
# torso / collar
sphere("Torso", (0, 0, 0.135), (0.030, 0.024, 0.028), DRESS)
torus("Collar", (0, 0, 0.158), 0.020, 0.007, APRON, scale=(1, 0.85, 0.7))
# glowing core on chest (automaton/AI cue)
sphere("Core", (0, -0.026, 0.140), (0.008, 0.005, 0.008), CORE, seg=12, rings=8)
torus("CoreRing", (0, -0.027, 0.140), 0.011, 0.0025, GOLD, rot=(math.radians(90),0,0))
# arms (sleeves + hands), slightly raised
for s, nm in ((1,'R'), (-1,'L')):
    cyl(f"Sleeve{nm}", (s*0.038, -0.004, 0.128), 0.013, 0.045, PURPLE,
        rot=(math.radians(15), s*math.radians(55), 0))
    sphere(f"Hand{nm}", (s*0.058, -0.012, 0.108), (0.010,)*3, SKIN, seg=12, rings=8)
# head
sphere("Head", (0, 0, 0.205), (0.048, 0.044, 0.046), SKIN, seg=20, rings=14)
# hair cap + back hair + side locks
sphere("HairCap", (0, 0.010, 0.222), (0.052, 0.048, 0.048), HAIR, seg=20, rings=14)
sphere("HairBack", (0, 0.030, 0.175), (0.046, 0.028, 0.062), HAIR)
for s, nm in ((1,'R'), (-1,'L')):
    sphere(f"HairLock{nm}", (s*0.046, -0.006, 0.178), (0.014, 0.016, 0.042), HAIR)
    # eyes, blush
    sphere(f"Eye{nm}", (s*0.018, -0.041, 0.205), (0.0075, 0.004, 0.010), EYE, seg=12, rings=8)
    sphere(f"EyeHi{nm}", (s*0.016, -0.045, 0.210), (0.0025,)*3, WHITE, seg=8, rings=6)
    sphere(f"Blush{nm}", (s*0.030, -0.038, 0.192), (0.008, 0.003, 0.005), BLUSH, seg=10, rings=6)
# mouth
torus("Mouth", (0, -0.0435, 0.191), 0.0035, 0.0016, mat("Mouth",(0.75,0.35,0.4)), rot=(math.radians(90),0,0), scale=(1,1,0.7))
# ahoge
torus("Ahoge", (0.008, 0, 0.268), 0.014, 0.0035, HAIR_D, rot=(0, math.radians(25), math.radians(-30)), scale=(1,1,1.3))

# ---- iris flower on head (right side) ----
fx, fy, fz = 0.038, -0.018, 0.252
for i in range(3):  # upright standards
    a = math.radians(-35 + i*35)
    sphere(f"IrisUp{i}", (fx + math.sin(a)*0.016, fy, fz + 0.020),
           (0.010, 0.005, 0.024), PURPLE, seg=10, rings=8, rot=(math.radians(-15), a, 0))
for i in range(3):  # falls drooping outward
    a = math.radians(-70 + i*70)
    sphere(f"IrisFall{i}", (fx + math.sin(a)*0.022, fy - 0.006, fz + 0.002),
           (0.012, 0.005, 0.020), PURPLE_L, seg=10, rings=8, rot=(math.radians(55), a, 0))
sphere("IrisCenter", (fx, fy - 0.004, fz + 0.008), (0.007, 0.006, 0.007), YELLOW, seg=10, rings=8)
# leaf
o = cone("IrisLeaf", (fx - 0.030, fy + 0.010, fz - 0.012), 0.008, 0.001, 0.045,
         mat("Leaf",(0.35,0.7,0.4)), verts=8, rot=(math.radians(30), math.radians(55), 0), scale=(1, 0.35, 1))

# ---- name plate floating above-left, with texture ----
# texture made by make_plate.py beforehand
plate_mat = bpy.data.materials.new("NamePlate"); plate_mat.use_nodes = True
nt = plate_mat.node_tree
tex = nt.nodes.new('ShaderNodeTexImage')
tex.image = bpy.data.images.load(os.path.join(OUT, "nameplate.png"))
nt.links.new(tex.outputs['Color'], nt.nodes["Principled BSDF"].inputs['Base Color'])
nt.nodes["Principled BSDF"].inputs['Roughness'].default_value = 0.5

bpy.ops.mesh.primitive_plane_add(size=1, location=(-0.062, -0.0335, 0.272),
                                 rotation=(math.radians(90), 0, 0))
plate = bpy.context.active_object; plate.name = "NamePlate"
plate.scale = (0.084, 0.032, 1)
bpy.ops.object.transform_apply(scale=True)
plate.data.materials.append(plate_mat); plate.parent = root
# plate frame + little antenna light (AI cue)
box("PlateFrame", (-0.062, -0.028, 0.272), (0.044, 0.002, 0.018), GOLD, bevel=0.002)
cyl("Antenna", (-0.062, -0.028, 0.296), 0.0018, 0.014, GOLD, verts=8)
sphere("AntennaLight", (-0.062, -0.028, 0.306), (0.005,)*3, CORE, seg=10, rings=8)

# floating ring under dress (hover cue)
torus("HoverRing", (0, 0, 0.008), 0.038, 0.004, GOLD)
sphere("HoverGem", (0, -0.038, 0.008), (0.007, 0.005, 0.007), PURPLE, seg=10, rings=8)

# ---- stats ----
tris = 0
for o in bpy.context.scene.objects:
    if o.type == 'MESH':
        tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
zs = [ (o.matrix_world @ Vector(c)).z for o in bpy.context.scene.objects if o.type=='MESH' for c in o.bound_box ]
print(f"TRIS={tris} HEIGHT={max(zs)-min(zs):.3f} ZMIN={min(zs):.3f} ZMAX={max(zs):.3f} OBJECTS={len([o for o in bpy.context.scene.objects if o.type=='MESH'])}")

bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "ayame-pet.blend"))
bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, "AyamePet.fbx"),
    use_selection=False, axis_forward='-Z', axis_up='Y',
    apply_unit_scale=True, bake_space_transform=True,
    object_types={'MESH', 'EMPTY'}, mesh_smooth_type='FACE',
    add_leaf_bones=False, path_mode='COPY', embed_textures=True)
print("EXPORTED")
